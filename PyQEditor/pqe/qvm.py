"""QVM binary format support for IGI 2 script files.

The .qvm files start with magic b'LOOP' and contain:
  header (12 dwords after magic) -> string offset table -> string data
  -> bytecode

Verified layout (from aiIdle.qvm and weaponconfig.qvm):
  0x00 magic 'LOOP'
  0x04 version (=8)
  0x08 flag (=5 in both samples)
  0x0c offset of the string-offset table
  0x10 start of string data
  0x14 unknown (0x20 in aiIdle, 0x8c in weaponconfig)
  0x18 size of string data in bytes
  0x1c start of code (repeated at 0x20)
  0x24 / 0x28 unknown (0 in aiIdle, non-zero in weaponconfig)
  0x2c unknown (code start in aiIdle, non-zero in weaponconfig)
  0x30 code size in bytes (file ends at code_start + code_size)

Bytecode knowledge reverse engineered from aiIdle.qvm plus its matching
decompiled guard.qsc source, and confirmed against weaponconfig.qvm:
  0d XX          push string reference XX (index into string table)
  0d XX 00       same, 16-bit operand (argument code blocks)
  03 XX 00       push integer constant (16-bit LE)
  18 N 00 00 00  call function with N arguments
  [AAAA 00 00]   address of the argument code block (n-arg calls)
  14 F 00 00 00  marker: F=0 plain call/return, F=3 has argument block
  24             compare ==
  15 TTTT 00 00  conditional jump; operand appears relative to its own field
  12             end of statement with argument block
Function names, string literals and ALL constant names (including
TRUE/FALSE) live in the string table.

The emitter below reproduces the verified subset only and is marked
EXPERIMENTAL. Always keep backups of original .qvm files.
"""

import struct
from dataclasses import dataclass, field

from .qsc import (Literal, Call, If, ExprStmt, Binary, While, FuncDef,
                  Assign, Unary)

MAGIC = b"LOOP"


class QvmError(Exception):
    pass


class CompileError(Exception):
    pass


@dataclass
class QvmFile:
    data: bytes
    version: int = 0
    flag1: int = 0
    table_off: int = 0
    str_off: int = 0
    unknown1: int = 0
    str_size: int = 0
    code_off: int = 0
    code_off2: int = 0
    unknown2: int = 0
    unknown3: int = 0
    unknown4: int = 0
    code_size: int = 0
    strings: list = field(default_factory=list)
    str_offsets: list = field(default_factory=list)
    code: bytes = b""

    @property
    def size(self):
        return len(self.data)


def read_qvm(path_or_bytes):
    """Parse a .qvm file. Raises QvmError on bad input."""
    data = (path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray))
            else open(path_or_bytes, "rb").read())
    if len(data) < 64 or data[:4] != MAGIC:
        raise QvmError("not a QVM file (missing LOOP magic)")
    (version, flag1, table_off, str_off, unknown1, str_size,
     code_off, code_off2, unknown2, unknown3, unknown4,
     code_size) = struct.unpack_from("<12I", data, 4)

    if table_off + 4 > len(data) or str_off > len(data):
        raise QvmError("corrupt header (bad offsets)")
    n_entries = (str_off - table_off) // 4
    if n_entries <= 0 or table_off + n_entries * 4 > len(data):
        raise QvmError("corrupt string table")
    str_offsets = list(struct.unpack_from("<%dI" % n_entries, data, table_off))

    strings = []
    for off in str_offsets:
        pos = str_off + off
        if pos >= len(data):
            strings.append("<out of range>")
            continue
        end = data.find(b"\x00", pos)
        if end == -1:
            end = min(pos + 256, len(data))
        strings.append(data[pos:end].decode("ascii", errors="replace"))

    if code_off + code_size > len(data):
        code_size = max(0, len(data) - code_off)
    code = data[code_off:code_off + code_size]

    return QvmFile(data=data, version=version, flag1=flag1,
                   table_off=table_off, str_off=str_off, unknown1=unknown1,
                   str_size=str_size, code_off=code_off, code_off2=code_off2,
                   unknown2=unknown2, unknown3=unknown3, unknown4=unknown4,
                   code_size=code_size, strings=strings,
                   str_offsets=str_offsets, code=code)


# --------------------------------------------------------- disassembler
def disassemble(qvm):
    """Best-effort symbolic dump of the bytecode."""
    out = []
    code = qvm.code
    i, n = 0, len(code)
    while i < n:
        rel = i
        b = code[i]
        if b == 0x0D and i + 1 < n:
            if i + 2 < n and code[i + 2] == 0x00 and code[i + 1] != 0x00:
                # arg-pool style 16-bit push (0d XX 00)
                idx = struct.unpack_from("<H", code, i + 1)[0]
                name = qvm.strings[idx] if idx < len(qvm.strings) else "?"
                out.append("%04x: %s      PUSH_STR  [%d] %s   (arg)" % (rel, code[i:i + 3].hex(" "), idx, name))
                i += 3
            else:
                idx = code[i + 1]
                name = qvm.strings[idx] if idx < len(qvm.strings) else "?"
                out.append("%04x: %s          PUSH_STR  [%d] %s" % (rel, code[i:i + 2].hex(" "), idx, name))
                i += 2
        elif b == 0x03 and i + 2 < n:
            val = struct.unpack_from("<H", code, i + 1)[0]
            out.append("%04x: %s        PUSH_INT  %d" % (rel, code[i:i + 3].hex(" "), val))
            i += 3
        elif b == 0x18 and i + 8 < n:
            nargs = struct.unpack_from("<I", code, i + 1)[0]
            addr = struct.unpack_from("<I", code, i + 5)[0]
            if nargs > 0 and 0 <= addr < n:
                out.append("%04x: %s   CALL      nargs=%d  argcode @%04x" % (rel, code[i:i + 9].hex(" "), nargs, addr))
                i += 9
            else:
                out.append("%04x: %s   CALL      nargs=%d" % (rel, code[i:i + 5].hex(" "), nargs))
                i += 5
        elif b == 0x14 and i + 4 < n:
            flag = struct.unpack_from("<I", code, i + 1)[0]
            tag = {0: "return", 3: "call-with-args"}.get(flag, "flag=%d" % flag)
            out.append("%04x: %s   MARKER    %s" % (rel, code[i:i + 5].hex(" "), tag))
            i += 5
        elif b == 0x15 and i + 4 < n:
            addr = struct.unpack_from("<I", code, i + 1)[0]
            out.append("%04x: %s   JUMP_IF_FALSE  rel=%d (base+rel)" % (rel, code[i:i + 5].hex(" "), addr))
            i += 5
        elif b == 0x24:
            out.append("%04x: 24             CMP_EQ" % rel)
            i += 1
        elif b == 0x12:
            out.append("%04x: 12             END_STMT" % rel)
            i += 1
        elif b == 0x00:
            out.append("%04x: 00             NOP" % rel)
            i += 1
        else:
            out.append("%04x: %s             ???  unknown" % (rel, bytes([b]).hex(" ")))
            i += 1
    return out


# ------------------------------------------------- experimental compiler
#
# Emitted statement layout (matches aiIdle.qvm byte-for-byte pattern):
#
#   plain call:   0d FUNC | 18 00000000 | 14 00000000
#   call 1 arg:   0d FUNC | 18 01000000 | <addr32> | 14 03000000
#                            [argcode:] 0d VAL00 / 03 VAL00 | 12
#   if (a==b):    <a-code> | 14 00000000 | <b-code> | 24
#                 | 15 <rel32>  <body...>  14 00000000 (target)
#   epilogue:     14 00000000 | 00

def collect_strings(statements):
    """String table entries in order of first appearance."""
    seen = []

    def add(s):
        if s not in seen:
            seen.append(s)

    def expr(e):
        if isinstance(e, Call):
            add(e.name)
            for a in e.args:
                expr(a)
        elif isinstance(e, Binary):
            expr(e.left)
            expr(e.right)
        elif isinstance(e, Unary):
            expr(e.operand)
        elif isinstance(e, Literal):
            if e.kind in ("const", "bool", "string"):
                add(str(e.value))

    def walk(stmts):
        for st in stmts:
            if isinstance(st, (ExprStmt, Assign)):
                expr(getattr(st, "expr", None) or getattr(st, "value", None))
            elif isinstance(st, If):
                expr(st.cond)
                walk(st.body)
                walk(st.elsebody)
            elif isinstance(st, While):
                expr(st.cond)
                walk(st.body)
            elif isinstance(st, FuncDef):
                add(st.name)
                walk(st.body)

    walk(statements)
    return seen


class _Emitter:
    def __init__(self, strings):
        self.strings = []
        self.index = {}
        for s in strings:
            self.intern(s)
        self.code = bytearray()
        self.pending_jz = None

    def intern(self, s):
        if s not in self.index:
            if len(self.strings) > 60000:
                raise CompileError("too many strings")
            self.index[s] = len(self.strings)
            self.strings.append(s)
        return self.index[s]

    def push_str_main(self, name):
        i = self.intern(name)
        if i > 255:
            raise CompileError("more than 256 strings are not supported by the experimental compiler")
        self.code.extend(b"\x0d")
        self.code.append(i)

    def call_instr(self, nargs):
        self.code.extend(b"\x18")
        self.code.extend(struct.pack("<I", nargs))

    def marker(self, flag):
        self.code.extend(b"\x14")
        self.code.extend(struct.pack("<I", flag))

    def emit_argcode(self, arg):
        buf = bytearray()
        if isinstance(arg, Literal) and arg.kind in ("const", "bool", "string"):
            i = self.intern(str(arg.value))
            buf.extend(b"\x0d")
            buf.extend(struct.pack("<H", i))
        elif isinstance(arg, Literal) and arg.kind == "int":
            v = int(arg.value)
            if not (0 <= v <= 65535):
                raise CompileError("integer constant out of supported range 0..65535: %r" % v)
            buf.extend(b"\x03")
            buf.extend(struct.pack("<H", v))
        elif isinstance(arg, Literal) and arg.kind == "float":
            if float(arg.value).is_integer() and 0 <= arg.value <= 65535:
                buf.extend(b"\x03")
                buf.extend(struct.pack("<H", int(arg.value)))
            else:
                raise CompileError(
                    "float argument %r not supported by the experimental compiler" % (arg.value,))
        elif isinstance(arg, Call):
            raise CompileError("nested call arguments are not supported: %s()" % arg.name)
        elif isinstance(arg, Unary):
            raise CompileError("unary expressions as arguments are not supported")
        elif isinstance(arg, Binary):
            raise CompileError("binary expressions as arguments are not supported")
        else:
            raise CompileError("unsupported argument: %r" % (arg,))
        buf.append(0x12)
        return bytes(buf)

    def emit_call_stmt(self, call):
        if not isinstance(call, Call):
            raise CompileError("statement is not a function call: %r" % (call,))
        nargs = len(call.args)
        self.push_str_main(call.name)
        if nargs == 0:
            self.call_instr(0)
            self.marker(0)
            return
        argcodes = b"".join(self.emit_argcode(a) for a in call.args)
        self.call_instr(nargs)
        addr_pos = len(self.code)
        self.code.extend(struct.pack("<I", 0))
        self.marker(3)
        arg_pos = len(self.code)
        self.code.extend(argcodes)
        struct.pack_into("<I", self.code, addr_pos, arg_pos)

    def emit_literal_inline(self, lit):
        """right side of an == comparison (pushed before CMP_EQ)"""
        if isinstance(lit, Literal) and lit.kind in ("const", "bool", "string"):
            self.push_str_main(str(lit.value))
        elif isinstance(lit, Literal) and lit.kind == "int":
            v = int(lit.value)
            if not (0 <= v <= 65535):
                raise CompileError("integer constant out of supported range: %r" % v)
            self.code.extend(b"\x03")
            self.code.extend(struct.pack("<H", v))
        else:
            raise CompileError("unsupported right side of '==': %r" % (lit,))

    def emit_if(self, stmt):
        cond = stmt.cond
        if not (isinstance(cond, Binary) and cond.op == "=="):
            raise CompileError("only 'x == y' conditions are supported in if()")
        left, right = cond.left, cond.right
        if not (isinstance(left, Call) and not left.args):
            raise CompileError("left side of '==' must be a no-argument call")
        if stmt.elsebody:
            raise CompileError("'else' branches are not supported by the experimental compiler")
        self.push_str_main(left.name)
        self.call_instr(0)
        self.marker(0)
        self.emit_literal_inline(right)
        self.code.append(0x24)
        jz_pos = len(self.code)
        self.code.extend(b"\x15")
        self.code.extend(struct.pack("<I", 0))
        for st in stmt.body:
            self.emit_statement(st)
        if self.pending_jz is not None:
            # single-if script: jump target = shared final epilogue,
            # emitted by compile_statements (matches aiIdle.qvm layout)
            jz_pos = self.pending_jz
            self.pending_jz = None
            target = len(self.code)
            struct.pack_into("<I", self.code, jz_pos + 1, target - jz_pos)
        else:
            target = len(self.code)
            self.marker(0)
            struct.pack_into("<I", self.code, jz_pos + 1, target - jz_pos)

    def emit_statement(self, st):
        if isinstance(st, ExprStmt):
            self.emit_call_stmt(st.expr)
        elif isinstance(st, If):
            self.emit_if(st)
        else:
            raise CompileError("unsupported statement type: %s "
                               "(only plain calls and if-chains are supported)"
                               % type(st).__name__)


def compile_statements(statements):
    """QSC AST -> .qvm bytes. Raises CompileError on unsupported code."""
    strings = collect_strings(statements)
    em = _Emitter(strings)
    stmts = list(statements)
    if len(stmts) == 1 and isinstance(stmts[0], If):
        em.pending_jz = None
        # detect the JZ position first by emitting into a scratch emitter
        # is complex; instead emit directly and patch afterwards using
        # the reserved pending_jz slot mechanism below.
        # -> emit body without target marker:
        em.pending_jz = None
        # we need the JZ offset; capture it via a marker trick:
        em2 = em
        # emit manually
        stmt = stmts[0]
        cond = stmt.cond
        if not (isinstance(cond, Binary) and cond.op == "=="):
            raise CompileError("only 'x == y' conditions are supported in if()")
        left, right = cond.left, cond.right
        if not (isinstance(left, Call) and not left.args):
            raise CompileError("left side of '==' must be a no-argument call")
        if stmt.elsebody:
            raise CompileError("'else' branches are not supported by the experimental compiler")
        em2.push_str_main(left.name)
        em2.call_instr(0)
        em2.marker(0)
        em2.emit_literal_inline(right)
        em2.code.append(0x24)
        jz_pos = len(em2.code)
        em2.code.extend(b"\x15")
        em2.code.extend(struct.pack("<I", 0))
        em2.pending_jz = jz_pos
        for st in stmt.body:
            em2.emit_statement(st)
        target = len(em2.code)
        struct.pack_into("<I", em2.code, jz_pos + 1, target - jz_pos)
    else:
        for st in stmts:
            em.emit_statement(st)
    em.marker(0)
    em.code.append(0x00)

    strdata = bytearray()
    offsets = []
    for s in em.strings:
        try:
            raw = s.encode("ascii")
        except UnicodeEncodeError:
            raise CompileError("non-ASCII string cannot be stored in QVM: %r" % s)
        offsets.append(len(strdata))
        strdata.extend(raw + b"\x00")

    table_off = 0x3C
    str_off = table_off + 4 * len(offsets)
    code_start = str_off + len(strdata)
    header = bytearray(0x3C)
    header[0:4] = MAGIC
    struct.pack_into("<12I", header, 4,
                     8,                     # version
                     5,                     # flag
                     table_off,
                     str_off,
                     0x20,                  # unknown1 (aiIdle sample)
                     len(strdata),
                     code_start,
                     code_start,
                     0, 0,
                     code_start,
                     len(em.code))
    image = (bytes(header)
             + struct.pack("<%dI" % len(offsets), *offsets)
             + bytes(strdata)
             + bytes(em.code))
    return image
