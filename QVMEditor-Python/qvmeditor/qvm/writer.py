"""Compiler: QSC source -> QVM bytecode, byte for byte as the game's tools.

Layout the writer produces (all sections back to back, no padding):

    header   60 bytes: "LOOP", 8, 5, offsets and sizes of everything below
    itable   one uint32 per identifier: offset of its name in ``ivalue``
    ivalue   identifier names, null terminated, first use order
    stable   one uint32 per string literal: offset of its text in ``svalue``
    svalue   string literals, null terminated, first use order
    code     the instructions

Byte-for-byte choices (what the game's own compiler does):
    * both pools are in first use order;
    * 0, 1 and -1 use PUSH0 / PUSH1 / PUSHM, floats included;
    * narrow literal pushes pick their width by signed value
      (PUSHB covers -128..127, PUSHW -32768..32767);
    * pool indices pick their width by unsigned index;
    * a negative literal is a unary minus, never a negative push;
    * the code ends with a BRK.
"""

import struct

from .ast_nodes import Node
from .errors import QVMError
from .opcodes import OP, MAGIC, pack_u32
from .pretty import _format_float

BINARY_OPCODE = {
    "+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV",
    "<<": "SHL", ">>": "SHR", "&": "AND", "|": "OR", "^": "XOR",
    "&&": "LAND", "||": "LOR",
    "==": "EQ", "!=": "NE", "<": "LT", "<=": "LE", ">": "GT", ">=": "GE",
    "=": "ASSIGN",
}
UNARY_OPCODE = {"-": "MINUS", "+": "PLUS", "~": "INV", "!": "NOT"}


class CodeWriter:
    def __init__(self):
        self.code = bytearray()
        self.idents = []
        self.ident_at = {}
        self.strings = []
        self.string_at = {}

    # ---------------------------------------------------------- raw bytes
    def emit(self, name):
        self.code.append(OP[name])

    def u8(self, value):
        self.code.append(value & 0xFF)

    def u16(self, value):
        self.code += struct.pack("<H", value & 0xFFFF)

    def u32(self, value):
        self.code += pack_u32(value)

    def patch_u32(self, where, value):
        self.code[where:where + 4] = pack_u32(value)

    def here(self):
        return len(self.code)

    # ---------------------------------------------------------- pools
    def _intern(self, pool, index_map, value):
        i = index_map.get(value)
        if i is None:
            i = index_map[value] = len(pool)
            pool.append(value)
        return i

    def _push_indexed(self, index, byte_op, word_op, long_op):
        """Pool indices are unsigned and pick their width by index."""
        if index < 0x100:
            self.emit(byte_op)
            self.u8(index)
        elif index < 0x10000:
            self.emit(word_op)
            self.u16(index)
        else:
            self.emit(long_op)
            self.u32(index)

    def push_ident(self, name):
        index = self._intern(self.idents, self.ident_at, name)
        self._push_indexed(index, "PUSHIIB", "PUSHIIW", "PUSHII")

    def push_string(self, text):
        index = self._intern(self.strings, self.string_at, text)
        self._push_indexed(index, "PUSHSIB", "PUSHSIW", "PUSHSI")

    def push_int(self, value):
        if value == 0:
            return self.emit("PUSH0")
        if value == 1:
            return self.emit("PUSH1")
        if value in (-1, 0xFFFFFFFF):
            return self.emit("PUSHM")
        # narrow literal pushes hold a signed value: 242 needs PUSHW, not PUSHB
        if -128 <= value <= 127:
            self.emit("PUSHB")
            self.u8(value)
        elif -32768 <= value <= 32767:
            self.emit("PUSHW")
            self.u16(value)
        else:
            self.emit("PUSH")
            self.u32(value)

    def push_float(self, value):
        # 0.0, 1.0 and -1.0 have their own opcodes even when written as floats
        if value == 0.0:
            return self.emit("PUSH0")
        if value == 1.0:
            return self.emit("PUSH1")
        if value == -1.0:
            return self.emit("PUSHM")
        self.emit("PUSHF")
        self.code += struct.pack("<f", value)

    # ---------------------------------------------------------- expressions
    def expression(self, node):
        kind = node.kind
        if kind == "int":
            self.push_int(node.value)
        elif kind == "float":
            self.push_float(node.value)
        elif kind == "string":
            self.push_string(node.value)
        elif kind == "ident":
            self.push_ident(node.value)
        elif kind == "unary":
            self.expression(node.kids[0])
            self.emit(UNARY_OPCODE[node.value])
        elif kind == "binary":
            self.expression(node.kids[0])
            self.expression(node.kids[1])
            self.emit(BINARY_OPCODE[node.value])
        elif kind == "call":
            self.call(node)
        else:
            raise QVMError("cannot compile expression node %s" % kind)

    def call(self, node):
        # push the callee, CALL with one code address per argument, then a BRA
        # over the argument blocks; each argument block ends with BRK
        self.push_ident(node.value)
        self.emit("CALL")
        self.u32(len(node.kids))
        slots = self.here()
        for _ in node.kids:
            self.u32(0)                               # argument addresses, patched later
        bra = self.here()
        self.emit("BRA")
        bra_slot = self.here()
        self.u32(0)
        for i, arg in enumerate(node.kids):
            self.patch_u32(slots + i * 4, self.here())
            self.expression(arg)
            self.emit("BRK")
        self.patch_u32(bra_slot, self.here() - (bra + 5))

    # ---------------------------------------------------------- statements
    def statement(self, node):
        kind = node.kind
        if kind == "block":
            for child in node.kids:
                self.statement(child)
        elif kind == "expr":
            self.expression(node.kids[0])
            self.emit("POP")
        elif kind == "if":
            self.if_statement(node)
        elif kind == "while":
            self.while_statement(node)
        else:
            raise QVMError("cannot compile statement node %s" % kind)

    def if_statement(self, node):
        self.expression(node.kids[0])
        self.emit("BF")
        bf_slot = self.here()
        self.u32(0)
        self.statement(node.kids[1])
        # A BRA always follows the true half: with an else it jumps over it,
        # without one it jumps nowhere — the reader needs it either way.
        self.emit("BRA")
        bra_slot = self.here()
        self.u32(0)
        bra_end = self.here()
        self.patch_u32(bf_slot, bra_end - (bf_slot + 4))
        if len(node.kids) > 2:
            self.statement(node.kids[2])
        self.patch_u32(bra_slot, self.here() - bra_end)

    def while_statement(self, node):
        top = self.here()
        self.expression(node.kids[0])
        self.emit("BF")
        bf_slot = self.here()
        self.u32(0)
        self.statement(node.kids[1])
        self.emit("BRA")
        bra_slot = self.here()
        self.u32(0)
        end = self.here()
        self.patch_u32(bra_slot, top - end)             # back to the test
        self.patch_u32(bf_slot, end - (bf_slot + 4))    # out of the loop

    # ---------------------------------------------------------- file
    def to_bytes(self):
        def pool(values):
            table, blob = bytearray(), bytearray()
            for value in values:
                table += pack_u32(len(blob))
                blob += value.encode("latin-1") + b"\x00"
            return bytes(table), bytes(blob)

        itable, ivalue = pool(self.idents)
        stable, svalue = pool(self.strings)
        of_itable = 60
        of_ivalue = of_itable + len(itable)
        of_stable = of_ivalue + len(ivalue)
        of_svalue = of_stable + len(stable)
        of_ctable = of_svalue + len(svalue)
        header = struct.pack(
            "<4s14I", MAGIC, 8, 5,
            of_itable, of_ivalue, len(itable), len(ivalue),
            of_stable, of_svalue, len(stable), len(svalue),
            of_ctable, len(self.code), 0, 0)
        return header + itable + ivalue + stable + svalue + bytes(self.code)


def compile_ast(tree):
    """A syntax tree (top level block) -> QVM bytes."""
    writer = CodeWriter()
    writer.statement(tree)
    writer.emit("BRK")          # the code ends with a terminator, as the game's does
    return writer.to_bytes()
