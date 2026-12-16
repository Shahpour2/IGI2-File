"""The IGI virtual machine instruction set.

One byte of opcode followed by a little endian operand of a fixed width.
49 opcodes exist; a handful of them never appear in scripts the game ships
and are rejected when met, because nothing verifies what they do.

Operands:
    * literal pushes (``PUSH``, ``PUSHB``, ``PUSHW``, ``PUSHF``) hold a value;
    * pool pushes (``PUSHSI*`` / ``PUSHII*``) hold an index into the string /
      identifier pools, written with the narrowest unsigned width available;
    * jumps (``BRA``, ``BF``, ``BT``, ``JSR``) hold a signed offset relative
      to the end of the instruction;
    * ``CALL`` holds a uint32 argument count followed by that many uint32
      code addresses, one per argument block.
"""

import struct

OPCODES = [
    "BRK", "NOP",                                       # 0  1
    "PUSH", "PUSHB", "PUSHW", "PUSHF",                  # 2  3  4  5   literal int8/16/32, float32
    "PUSHA", "PUSHS",                                   # 6  7   (never shipped)
    "PUSHSI", "PUSHSIB", "PUSHSIW",                     # 8  9  10  string pool index
    "PUSHI",                                            # 11      (never shipped)
    "PUSHII", "PUSHIIB", "PUSHIIW",                     # 12 13 14  identifier pool index
    "PUSH0", "PUSH1", "PUSHM",                          # 15 16 17  constants 0, 1, -1
    "POP", "RET",                                       # 18 19
    "BRA", "BF", "BT",                                  # 20 21 22  jumps (signed, relative)
    "JSR",                                              # 23      (never shipped)
    "CALL",                                             # 24      count + addresses
    "ADD", "SUB", "MUL", "DIV",                         # 25 26 27 28
    "SHL", "SHR", "AND", "OR", "XOR",                   # 29 30 31 32 33
    "LAND", "LOR", "EQ", "NE", "LT", "LE", "GT", "GE",  # 34 .. 41
    "ASSIGN",                                           # 42
    "PLUS", "MINUS", "INV", "NOT",                      # 43 44 45 46  unary
    "BLK", "ILLEGAL",                                   # 47 48   (never shipped)
]

OP = {name: code for code, name in enumerate(OPCODES)}
NAME = {code: name for code, name in enumerate(OPCODES)}

# Operand byte width after the opcode byte; -1 marks the CALL layout.
OPERAND_WIDTH = {
    "PUSH": 4, "PUSHB": 1, "PUSHW": 2, "PUSHF": 4,
    "PUSHA": 4, "PUSHS": 4,
    "PUSHSI": 4, "PUSHSIB": 1, "PUSHSIW": 2,
    "PUSHI": 4, "PUSHII": 4, "PUSHIIB": 1, "PUSHIIW": 2,
    "BRA": 4, "BF": 4, "BT": 4, "JSR": 4,
    "CALL": -1,
}

# Opcodes that no script the game ships ever uses.
UNVERIFIED = {"PUSHA", "PUSHS", "PUSHI", "BT", "JSR", "BLK", "ILLEGAL"}

MAGIC = b"LOOP"
VERSION_IGI1 = (8, 5)     # Project I.G.I. 1 (v0.85) — fully supported
VERSION_IGI2 = (8, 7)     # IGI 2 (v0.87) — read attempted, experimental

HEADER_SIZE = 60          # "LOOP" + fourteen uint32
HEADER_FIELDS = (
    "ver_major", "ver_minor",
    "of_itable", "of_ivalue", "sz_itable", "sz_ivalue",
    "of_stable", "of_svalue", "sz_stable", "sz_svalue",
    "of_ctable", "sz_ctable", "unknown_1", "unknown_2",
)


def pack_u32(value):
    return struct.pack("<I", value & 0xFFFFFFFF)


def unpack_u32(buf, offset=0):
    return struct.unpack_from("<I", buf, offset)[0]


def unpack_f32(buf, offset=0):
    return struct.unpack_from("<f", buf, offset)[0]
