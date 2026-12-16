"""Headless test suite for PyQEditor core modules.

Run: python test_headless.py <qeditor_folder>
"""
import os
import sys
import io

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pqe import qsc
from pqe.qvm import read_qvm, disassemble, QvmError, CompileError, compile_statements
from pqe.qsc import parse_source

QEDITOR = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("QEDITOR_ROOT")


def test_parser_on_corpus():
    root = os.path.join(QEDITOR, "QFiles", "IGI_QSC")
    total = 0
    with_errors = 0
    with_warnings = 0
    err_samples = []
    kw = qsc.load_keywords(os.path.join(QEDITOR, "keywords.txt"))
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            if not n.lower().endswith(".qsc"):
                continue
            total += 1
            path = os.path.join(dirpath, n)
            try:
                text = open(path, "r", encoding="utf-8", errors="replace").read()
            except OSError as e:
                print("read fail:", path, e)
                continue
            issues, _stats = qsc.validate(text, kw)
            errs = [i for i in issues if i.severity == "error"]
            warns = [i for i in issues if i.severity == "warning"]
            if errs:
                with_errors += 1
                if len(err_samples) < 8:
                    err_samples.append((path.replace(root, ""), errs[0].render()))
            if warns:
                with_warnings += 1
    print("parsed %d QSC files" % total)
    print("files with parse errors: %d (%.1f%%)" % (with_errors, 100.0 * with_errors / max(total, 1)))
    print("files with warnings: %d" % with_warnings)
    for s in err_samples:
        print("  ", s[0], "->", s[1])
    return total, with_errors


def test_qvm_files():
    samples = ["aiIdle.qvm", "weaponconfig.qvm"]
    ok = True
    for name in samples:
        path = os.path.join(QEDITOR, name)
        try:
            q = read_qvm(path)
            lines = disassemble(q)
            print("OK %s: %d strings, %d code bytes, %d disasm lines"
                  % (name, len(q.strings), q.code_size, len(lines)))
        except QvmError as e:
            print("FAIL", name, e)
            ok = False
    return ok


def test_roundtrip():
    src = open(os.path.join(QEDITOR, "QFiles", "IGI_QSC", "common", "ai", "guard.qsc"),
               encoding="utf-8", errors="replace").read()
    res = parse_source(src)
    # guard.qsc is a big else-if chain -> compiler subset refuses, but parser must survive
    print("guard.qsc: %d stmts parsed, %d issues" % (len(res.stmts), len(res.issues)))
    for i in res.issues[:5]:
        print("   ", i.render())

    ai_idle_src = """
if(AIFunction_GetCurrentEventType() == AIEVENT_CREATE)
{
    AIFunction_SetEventPriority(AIEVENT_DEAD);
    AIFunction_SetEventPriority(AIEVENT_IDLE);
    AIFunction_SetEventPriority(AIEVENT_CREATE);
    AIFunction_SetViewLength(30);
    AIFunction_SetViewAlpha(50);
    AIFunction_SetViewGamma(45);
}
"""
    orig = open(os.path.join(QEDITOR, "aiIdle.qvm"), "rb").read()
    res2 = parse_source(ai_idle_src)
    img = compile_statements(res2.stmts)
    match = (len(img) == len(orig)) and all(a == b for a, b in zip(img, orig))
    print("aiIdle roundtrip: compiled=%d orig=%d -> %s" % (len(img), len(orig),
          "BYTE-IDENTICAL" if match else "MISMATCH"))
    return match


def test_compiler_rejects_unsupported_if_forms():
    # The single-if fast path must enforce the same restrictions as emit_if().
    cases = [
        'if(A == B) { Call(); } else { OtherCall(); }',
        'if(A + B == C) { Call(); }',
    ]
    for source in cases:
        parsed = parse_source(source)
        if parsed.fatal or len(parsed.stmts) != 1:
            raise AssertionError("invalid regression-test fixture: %s" % source)
        try:
            compile_statements(parsed.stmts)
        except CompileError:
            continue
        raise AssertionError("compiler accepted unsupported if form: %s" % source)
    print("unsupported if forms: correctly rejected")


def test_bad_input():
    # unterminated string
    r = qsc.parse_source('Task_New("abc);')
    assert r.fatal or r.issues, "unterminated string must be reported"
    # unbalanced braces
    issues, _ = qsc.validate("if(A == B) { Call(1);")
    assert any("}" in i.msg or "expected" in i.msg.lower() or i.severity == "error" for i in issues)
    # missing semicolon
    issues, _ = qsc.validate("Call(1)")
    assert any(";" in i.msg for i in issues)
    # empty
    issues, stats = qsc.validate("")
    assert not issues and stats["functions"] == 0
    # QvmError on garbage
    try:
        read_qvm(b"NOTQVM" + b"\x00" * 100)
        raise AssertionError("should raise QvmError")
    except QvmError:
        pass
    print("bad-input handling: OK")


if __name__ == "__main__":
    if not QEDITOR or not os.path.isdir(QEDITOR):
        print("Usage: python test_headless.py <QEditor_folder>")
        print("Or set the QEDITOR_ROOT environment variable.")
        sys.exit(2)
    print("=== parser corpus test ===")
    total, errs = test_parser_on_corpus()
    print()
    print("=== qvm reader test ===")
    qok = test_qvm_files()
    print()
    print("=== roundtrip test ===")
    rtok = test_roundtrip()
    print()
    print("=== compiler regression test ===")
    test_compiler_rejects_unsupported_if_forms()
    print()
    print("=== bad input test ===")
    test_bad_input()
    print()
    ok = qok and rtok and errs <= max(1, int(total * 0.03))
    print("OVERALL:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
