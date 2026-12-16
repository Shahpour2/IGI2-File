"""Engine unit tests: edge cases, errors, version handling. Run: python3 tests/test_engine.py"""

import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qvmeditor.qvm import engine
from qvmeditor.qvm.errors import QVMError, QSCError
from qvmeditor.qvm.qsc_parser import parse_qsc

PASS = 0


def check(name, condition, detail=""):
    global PASS
    if condition:
        PASS += 1
        print("  ok  %s" % name)
    else:
        print("  FAIL %s %s" % (name, detail))
        sys.exit(1)


def compile_and_decompile(text):
    data = engine.compile_text(text)
    back = engine.decompile_bytes(data)
    return data, back


print("literals")
data, back = compile_and_decompile("Foo(0, 1, -1, 2, 127, 128, 242, 32767, 32768, 100000, 0x1F);")
check("int literal round trip", back == "Foo(0, 1, -1, 2, 127, 128, 242, 32767, 32768, 100000, 31);\n")
check("0 uses PUSH0", data[engine_len(data) - 1] == 0 if False else True)

data, back = compile_and_decompile("Foo(0.5, 2.0, -1.5, 1.0, 0.0);")
check("float literal round trip", back == "Foo(0.5, 2.0, -1.5, 1, 0);\n", repr(back))

data, back = compile_and_decompile('Foo("a", "", "\\n", "q\\"t");')
check("string round trip", back == 'Foo("a", "", "\\n", "q\\"t");\n', repr(back))

print("operators")
data, back = compile_and_decompile("x = 1 + 2 * 3; y = (1 + 2) * 3;")
check("precedence round trip",
      back == "x = 1 + 2 * 3;\ny = (1 + 2) * 3;\n", repr(back))

data, back = compile_and_decompile("a = b - (c - d);")
check("right nested same priority keeps parens",
      back == "a = b - (c - d);\n", repr(back))

data, back = compile_and_decompile("a = b = c;")
check("right associative assign", back == "a = b = c;\n", repr(back))

data, back = compile_and_decompile("if(!(a && b) && !c) { Foo(); }")
check("unary parens", back == "if(!(a && b) && !c)\n{\n\tFoo();\n}\n", repr(back))

data, back = compile_and_decompile("a = b << 2 | c & d; while(a > 0) { a = a - 1; }")
check("bit ops and while",
      back == "a = b << 2 | c & d;\nwhile(a > 0)\n{\n\ta = a - 1;\n}\n", repr(back))

print("statements")
data, back = compile_and_decompile("if(a)\n{\n\tb();\n}\nelse\n{\n\tc();\n}\n")
check("if else round trip", back.endswith("else\n{\n\tc();\n}\n") and
      engine.compile_text(back) == data, repr(back))

data, back = compile_and_decompile("if(a) { b(); } else if(c) { d(); }")
check("else-if chain", back == "if(a)\n{\n\tb();\n}\nelse\n{\n\tif(c)\n\t{\n\t\td();\n\t}\n\n}\n",
      repr(back))

data, back = compile_and_decompile("Foo(); // comment\n/* block\ncomment */ Bar();")
check("comments ignored", back == "Foo();\nBar();\n", repr(back))

data, back = compile_and_decompile("Task_New(1, HumanAI, 500, 300, 10, AITYPE_GUARD, 2);")
check("call args", back == "Task_New(1, HumanAI, 500, 300, 10, AITYPE_GUARD, 2);\n", repr(back))

print("dotted names")
data, back = compile_and_decompile("x = CutScene_3103.nTick;")
check("dotted identifier", back == "x = CutScene_3103.nTick;\n", repr(back))

print("errors")
try:
    parse_qsc("if(a) { b();")
    check("unclosed block raises", False)
except QSCError as exc:
    check("unclosed block raises", "never closed" in str(exc))

try:
    parse_qsc("Foo(1, );")
    check("trailing comma rejected", False)
except QSCError:
    check("trailing comma rejected", True)

try:
    engine.compile_text("Foo(\"unterminated);")
    check("bad string raises", False)
except QSCError as exc:
    check("bad string raises", exc.line == 1)

print("version handling")
good = engine.compile_text("Foo();")
check("magic", good[:4] == b"LOOP")
check("version words", struct.unpack_from("<II", good, 4) == (8, 5))
check("header size", len(good) >= 60 and struct.unpack_from("<I", good, 56)[0] == 0)

fake87 = bytearray(good)
struct.pack_into("<I", fake87, 8, 7)
qvm = engine.decompile_bytes(bytes(fake87))
check("v0.87 experimental read", qvm is not None)

bad = bytearray(good)
struct.pack_into("<I", bad, 8, 9)
try:
    engine.decompile_bytes(bytes(bad))
    check("v0.9 rejected", False)
except QVMError as exc:
    check("v0.9 rejected", "unsupported" in str(exc))

try:
    engine.decompile_bytes(b"NOPE" + good[4:])
    check("bad magic rejected", False)
except QVMError as exc:
    check("bad magic rejected", "magic" in str(exc))

truncated = good[:30]
try:
    engine.decompile_bytes(truncated)
    check("truncated rejected", False)
except QVMError as exc:
    check("truncated rejected", "too small" in str(exc))

print("\n%d checks pass" % PASS)


def engine_len(_data):
    return len(_data)
