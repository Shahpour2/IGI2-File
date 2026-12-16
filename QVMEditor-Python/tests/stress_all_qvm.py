"""Stress test: decompile + recompile EVERY .qvm in the workspace."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qvmeditor.qvm import engine
from qvmeditor.qvm.errors import QVMError, QSCError
from qvmeditor.qvm.reader import parse

workspace = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "QEditor"
qvm_files = sorted(workspace.rglob("*.qvm"))
print("%d .qvm files" % len(qvm_files))

ok = fail = empty = 0
for path in qvm_files:
    try:
        data = path.read_bytes()
        text = engine.decompile_bytes(data)
        if not text.strip():
            empty += 1
            print("  EMPTY  %s" % path.relative_to(workspace))
            continue
        rebuilt = engine.compile_text(text)
        if rebuilt == data:
            ok += 1
        else:
            fail += 1
            print("  DIFF   %s (round-trip bytes differ)" % path.relative_to(workspace))
    except (QVMError, QSCError) as exc:
        fail += 1
        print("  ERROR  %s: %s" % (path.relative_to(workspace), exc))

print("\ndecompiled+recompiled byte-exact: %d, empty: %d, failed: %d" % (ok, empty, fail))

# also probe .dat files for QVM magic (the game ships some scripts as .dat)
dats = sorted(workspace.rglob("*.dat"))
magic_ok = 0
for path in dats:
    try:
        head = path.open("rb").read(4)
        if head == b"LOOP":
            qvm = parse(path)
            text = engine.decompile_bytes(path.read_bytes())
            rebuilt = engine.compile_text(text)
            state = "OK" if rebuilt == path.read_bytes() else "DIFF"
            magic_ok += 1
            print("  .dat QVM %-40s %d instructions %s" % (path.relative_to(workspace), len(qvm.code), state))
    except Exception as exc:
        print("  .dat %-40s %s" % (path.relative_to(workspace), type(exc).__name__))
print("%d .dat files scanned, %d are QVM scripts" % (len(dats), magic_ok))
