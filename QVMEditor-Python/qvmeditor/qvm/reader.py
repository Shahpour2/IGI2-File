"""Reader for compiled IGI scripts (``.qvm``).

Container layout, six sections back to back:

    header   60 bytes: "LOOP", version 8.5, then offset/size of every section
    itable   one uint32 per identifier: its offset into ``ivalue``
    ivalue   identifier names, null terminated, first use order
    stable   one uint32 per string literal: its offset into ``svalue``
    svalue   string literals, null terminated, first use order
    code     the instructions

Anything after the code section is kept as an opaque tail (no shipped script
has one).
"""

import struct

from .errors import QVMError
from .opcodes import (MAGIC, VERSION_IGI1, VERSION_IGI2, HEADER_SIZE,
                      HEADER_FIELDS, OPCODES, OPERAND_WIDTH, UNVERIFIED)


class Instr:
    """One decoded instruction."""

    __slots__ = ("op", "operand", "fvalue", "targets", "address", "size")

    def __init__(self, op, address):
        self.op = op
        self.address = address
        self.operand = 0          # literal value or pool index or jump offset
        self.fvalue = 0.0         # decoded float for PUSHF
        self.targets = None       # argument code addresses for CALL
        self.size = 1             # total bytes including opcode and operand

    def __repr__(self):
        if self.op == "CALL":
            return "CALL(%d args -> %s)" % (self.operand, self.targets)
        if self.op == "PUSHF":
            return "PUSHF(%r)" % self.fvalue
        if self.op in OPERAND_WIDTH:
            return "%s(%d)" % (self.op, self.operand)
        return self.op


class QVMFile:
    """A parsed script: header, both pools, the instruction list and any tail."""

    def __init__(self):
        self.header = {}
        self.identifiers = []
        self.strings = []
        self.code = []
        self.tail = b""
        self.path = None
        self.experimental = False   # True for versions outside the verified set

    # -- pool lookups -------------------------------------------------
    def ident(self, index):
        if 0 <= index < len(self.identifiers):
            return self.identifiers[index]
        return "id_%d" % index

    def string(self, index):
        if 0 <= index < len(self.strings):
            return self.strings[index]
        return ""

    @property
    def version_text(self):
        return "v0_%d%d" % (self.header.get("ver_major", 0),
                            self.header.get("ver_minor", 0))

    def summary(self):
        return ("version %d.%d, %d identifiers, %d strings, %d instructions"
                % (self.header.get("ver_major", 0), self.header.get("ver_minor", 0),
                   len(self.identifiers), len(self.strings), len(self.code)))


def split_pool(blob):
    """Split a null terminated string pool, keeping first-use order."""
    out = []
    start = 0
    for i, byte in enumerate(blob):
        if byte == 0:
            out.append(blob[start:i].decode("latin-1"))
            start = i + 1
    if start < len(blob):
        out.append(blob[start:].decode("latin-1"))
    return out


def decode_code(code):
    """Decode a code section into a list of Instr."""
    out = []
    pos, end = 0, len(code)
    while pos < end:
        byte = code[pos]
        if byte >= len(OPCODES):
            raise QVMError("unknown opcode 0x%02X at code offset %d" % (byte, pos))
        name = OPCODES[byte]
        ins = Instr(name, pos)
        pos += 1
        width = OPERAND_WIDTH.get(name, 0)
        if width == -1:                                   # CALL
            if pos + 4 > end:
                raise QVMError("CALL at %d is missing its argument count" % ins.address)
            count = struct.unpack_from("<I", code, pos)[0]
            pos += 4
            if pos + count * 4 > end:
                raise QVMError("CALL at %d lists %d arguments, code runs past the end"
                               % (ins.address, count))
            ins.operand = count
            ins.targets = list(struct.unpack_from("<%dI" % count, code, pos)) if count else []
            pos += count * 4
            ins.size = 5 + count * 4
        elif width:
            if pos + width > end:
                raise QVMError("%s at %d has a truncated operand" % (name, ins.address))
            if width == 4:
                ins.operand = struct.unpack_from("<I", code, pos)[0]
                if name == "PUSHF":
                    ins.fvalue = struct.unpack_from("<f", code, pos)[0]
            elif width == 2:
                ins.operand = struct.unpack_from("<H", code, pos)[0]
            else:
                ins.operand = code[pos]
            pos += width
            ins.size = 1 + width
        out.append(ins)
    return out


def read_version(data):
    """Return (major, minor, error_message). Cheap header peek."""
    if len(data) < HEADER_SIZE or data[:4] != MAGIC:
        return 0, 0, "not a QVM file (magic %r)" % (data[:4] if data else b"")
    major, minor = struct.unpack_from("<II", data, 4)
    if (major, minor) not in (VERSION_IGI1, VERSION_IGI2):
        return major, minor, "unsupported QVM version %d.%d" % (major, minor)
    return major, minor, ""


def parse(src, allow_igi2=True):
    """Parse bytes or a file path into a :class:`QVMFile`.

    Raises :class:`QVMError` on anything unexpected. Version 8.7 (IGI 2) is
    accepted with ``experimental`` set when ``allow_igi2`` is true; its
    bytecode is decoded with the IGI 1 instruction set, which may fail.
    """
    if isinstance(src, (bytes, bytearray)):
        data = bytes(src)
        path = None
    else:
        path = str(src)
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError as exc:
            raise QVMError("cannot read %s: %s" % (path, exc))

    if len(data) < HEADER_SIZE:
        raise QVMError("file is %d bytes, too small for the %d byte header"
                       % (len(data), HEADER_SIZE))
    if data[:4] != MAGIC:
        raise QVMError("not a QVM file: magic is %r, expected %r" % (data[:4], MAGIC))

    words = struct.unpack_from("<14I", data, 4)
    header = dict(zip(HEADER_FIELDS, words))
    qvm = QVMFile()
    qvm.header = header
    qvm.path = path
    if (header["ver_major"], header["ver_minor"]) == VERSION_IGI1:
        qvm.experimental = False
    elif (header["ver_major"], header["ver_minor"]) == VERSION_IGI2 and allow_igi2:
        qvm.experimental = True
    else:
        raise QVMError("unsupported QVM version %d.%d (this editor supports 8.5, "
                       "and 8.7 experimentally)" % (header["ver_major"], header["ver_minor"]))

    # identifier pool and string literal pool
    for off_name, size_name, attr in (("of_ivalue", "sz_ivalue", "identifiers"),
                                      ("of_svalue", "sz_svalue", "strings")):
        offset, size = header[off_name], header[size_name]
        if size:
            if offset + size > len(data):
                raise QVMError("%s section runs past the end of the file" % attr)
            setattr(qvm, attr, split_pool(data[offset:offset + size]))

    # code
    offset, size = header["of_ctable"], header["sz_ctable"]
    if size:
        if offset + size > len(data):
            raise QVMError("code section runs past the end of the file")
        qvm.code = decode_code(data[offset:offset + size])
        qvm.tail = data[offset + size:]
    return qvm


def disassemble(qvm):
    """The code as readable text, one instruction per line, pools resolved."""
    lines = []
    for ins in qvm.code:
        col = "%6d  %-8s" % (ins.address, ins.op)
        if ins.op == "CALL":
            col += "%d args" % ins.operand
        elif ins.op == "PUSHF":
            col += "%g" % ins.fvalue
        elif ins.op in ("PUSHI", "PUSHII", "PUSHIIB", "PUSHIIW"):
            col += "%d  ; %s" % (ins.operand, qvm.ident(ins.operand))
        elif ins.op in ("PUSHS", "PUSHSI", "PUSHSIB", "PUSHSIW"):
            col += '%d  ; "%s"' % (ins.operand, qvm.string(ins.operand))
        elif ins.op in OPERAND_WIDTH:
            col += "%d" % ins.operand
        lines.append(col.rstrip())
    return "\n".join(lines)
