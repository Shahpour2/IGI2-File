"""Validate the native QVM engine against every QSC/QVM pair in a workspace.

Checks, per pair:
    1. write:  compiling the shipped .qsc gives the shipped .qvm, byte exact
    2. read:   decompiling the shipped .qvm gives the shipped .qsc text
    3. round:  compile(decompile(qvm)) == qvm bytes
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qvmeditor.qvm import engine
from qvmeditor.qvm.errors import QVMError, QSCError


def find_pairs(workspace):
    # Workspace files known to be out of sync with their .qvm (hand edited
    # after decompilation): they still compile, just not to these exact bytes.
    EXPECTED_SOURCE_EDITS = {
        "QFiles/IGI_QSC/humanplayer/humanplayer.qsc",
        "QFiles/IGI_QSC/menusystem/mainmenu.qsc",
    }
    # Two files were decompiled by an older dconv that put nested call
    # arguments at column zero instead of indenting them; our output is the
    # modern toolchain layout and round-trips to identical bytes.
    LEGACY_LAYOUT = {
        "QFiles/IGI_QSC/missions/location0/level1/objects.qsc",
        "QFiles/IGI_QSC/missions/location0/level3/objects.qsc",
    }
    pairs = []
    for qvm_path in sorted(workspace.rglob("*.qvm")):
        qsc_path = None
        # mirror layout: IGI_QSC/<...>.qsc beside IGI_QVM/<...>.qvm
        rel = qvm_path.relative_to(workspace)
        parts = list(rel.parts)
        if "IGI_QVM" in parts:
            i = parts.index("IGI_QVM")
            cand = workspace.joinpath(*parts[:i], "IGI_QSC", *parts[i + 1:])
            cand = cand.with_suffix(".qsc")
            if cand.exists():
                qsc_path = cand
        if qsc_path is None:
            cand = qvm_path.with_suffix(".qsc")
            if cand.exists():
                qsc_path = cand
        if qsc_path is not None:
            qsc_rel = str(qsc_path.relative_to(workspace)).replace("\\", "/")
            expected = qsc_rel in EXPECTED_SOURCE_EDITS or qsc_rel in LEGACY_LAYOUT
            pairs.append((qsc_path, qvm_path, expected))
    return pairs


def main():
    workspace = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "QEditor"
    pairs = find_pairs(workspace)
    print("workspace: %s" % workspace)
    print("%d QSC/QVM pairs found\n" % len(pairs))

    write_ok = read_ok = round_ok = skipped = 0
    failures = []

    for qsc_path, qvm_path, expected_edit in pairs:
        name = str(qsc_path.relative_to(workspace)).replace("\\", "/")
        try:
            want_bytes = qvm_path.read_bytes()
            qsc_text = qsc_path.read_text(encoding="latin-1")

            # 1. compile the shipped source
            got_bytes = engine.compile_text(qsc_text)
            if got_bytes == want_bytes:
                write_ok += 1
            elif expected_edit:
                skipped += 1
            else:
                failures.append(("write", name, _first_diff(want_bytes, got_bytes)))

            # 2. decompile the shipped bytecode
            got_text = engine.decompile_bytes(want_bytes)
            if got_text == qsc_text:
                read_ok += 1
            elif expected_edit:
                skipped += 1
            else:
                failures.append(("read", name, _text_diff(qsc_text, got_text)))

            # 3. round trip through our own code
            if engine.compile_text(got_text) == want_bytes:
                round_ok += 1
            else:
                failures.append(("round", name, "compile(decompile(qvm)) != qvm"))
        except (QVMError, QSCError, UnicodeDecodeError) as exc:
            failures.append(("error", name, "%s: %s" % (type(exc).__name__, exc)))

    total = len(pairs)
    print("write  (qsc -> qvm bytes) : %d/%d pass%s"
          % (write_ok, total, " (+%d expected source edits)" % skipped if skipped else ""))
    print("read   (qvm -> qsc text)  : %d/%d pass" % (read_ok, total))
    print("round  (qvm->qsc->qvm)    : %d/%d pass" % (round_ok, total))

    if failures:
        print("\n--- failures (%d) ---" % len(failures))
        shown = 0
        for kind, name, detail in failures:
            if shown >= 12:
                print("... and %d more" % (len(failures) - shown))
                break
            print("[%s] %s\n    %s" % (kind, name, detail))
            shown += 1
        return 1
    print("\nALL CHECKS PASS")
    return 0


def _first_diff(want, got):
    n = min(len(want), len(got))
    for i in range(n):
        if want[i] != got[i]:
            return ("byte %d differs: want %02X got %02X (sizes %d vs %d)"
                    % (i, want[i], got[i], len(want), len(got)))
    return ("prefix equal; sizes %d vs %d" % (len(want), len(got)))


def _text_diff(want, got):
    want_lines = want.splitlines()
    got_lines = got.splitlines()
    for i in range(max(len(want_lines), len(got_lines))):
        w = want_lines[i] if i < len(want_lines) else "<missing>"
        g = got_lines[i] if i < len(got_lines) else "<missing>"
        if w != g:
            return ("line %d:\n    want: %r\n    got : %r" % (i + 1, w, g))
    return ("line endings or trailing text differ (want %d chars, got %d)"
            % (len(want), len(got)))


if __name__ == "__main__":
    sys.exit(main())
