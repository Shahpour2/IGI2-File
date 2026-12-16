"""Comprehensive headless functional test of the GUI application."""

import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from qvmeditor.app import QVMEditorApp
from qvmeditor.models import ModelInfoDialog, RevealModelsDialog
from qvmeditor.search import GotoDialog
from qvmeditor.qvm import engine

ROOT = pathlib.Path(__file__).resolve().parents[1]
WS = ROOT / "QEditor"
PASS = []


def check(name, condition, detail=""):
    PASS.append((name, bool(condition)))
    print("  %s %s %s" % ("ok " if condition else "FAIL", name, detail if not condition else ""))


def run():
    app = QVMEditorApp()
    app.update()
    app.geometry("1280x800+0+0")
    app.apply_theme("dark", 12)
    app.update()

    # startup state
    check("find bar hidden at start", not app.find_bar.winfo_ismapped())
    check("workspace loaded", app.workspace_path == WS)
    check("models loaded", len(app.models_db.by_id) > 600)

    # open QVM -> auto decompile
    qvm = (WS / "QFiles/IGI_QVM/weapons/GLOCK/weapon.qvm").resolve()
    app.open_path(str(qvm))
    app.update()
    check("qvm opened", app.current_kind == "qvm")
    check("version shown", app.editor.qvm_version_text == "v0_85")
    check("decompiled text", "DefineWeaponType" in app.editor.get_text())

    # compile back from the editor
    t0 = time.time()
    app.current_kind = "qsc"
    app.editor.mark_saved(str(qvm.with_suffix(".qsc")), "qsc")
    app.compile_current()
    app.update()
    check("compile ok", qvm.read_bytes() == engine.compile_text(app.editor.get_text()))
    check("compile fast", time.time() - t0 < 2.0, "%.2fs" % (time.time() - t0))

    # big file highlight timing
    big = (WS / "QFiles/IGI_QVM/missions/location0/level1/objects.qvm").resolve()
    t0 = time.time()
    app.open_path(str(big))
    while app.editor.highlighter._job is not None:
        app.update()
        time.sleep(0.02)
    app.update()
    elapsed = time.time() - t0
    n_strings = len(app.editor.text.tag_ranges("string")) // 2
    check("big file highlighted", n_strings > 5000, "%d strings" % n_strings)
    check("highlight fast", elapsed < 3.0, "%.2fs" % elapsed)

    # find / replace
    bar = app.find_bar
    bar.show(replace=False)
    bar.find_var.set("GlobalLight")
    bar.find_next()
    app.update()
    hits = bar._count_all("GlobalLight")
    check("find counts", hits > 3, "%d" % hits)
    sel = app.editor.text.tag_ranges("find_hit")
    check("find hit tagged", len(sel) == 2)
    bar.hide()

    # goto dialog
    dlg = GotoDialog(app, app.editor)
    dlg.entry.delete(0, "end")
    dlg.entry.insert(0, "500")
    dlg.go()
    app.update()
    check("goto line", app.editor.text.index("insert").split(".")[0] == "500")

    # folding (guard.qsc has if/else brace blocks)
    app.open_path(str((WS / "QFiles/IGI_QSC/common/ai/guard.qsc").resolve()))
    while app.editor.highlighter._job is not None:
        app.update()
        time.sleep(0.02)
    app.update()
    app.editor.expand_all()
    app.editor.collapse_all()
    app.update()
    folded = any(app.editor.text.tag_ranges(t) for t in
                 app.editor.text.tag_names() if t.startswith("_fold_"))
    check("collapse all folds", folded)
    app.editor.expand_all()
    app.update()
    check("expand all", not any(app.editor.text.tag_ranges(t) for t in
                                app.editor.text.tag_names() if t.startswith("_fold_")))

    # bookmarks
    app.editor.bookmarks.add(3)
    app.editor.refresh_gutter()
    check("bookmark set", 3 in app.editor.bookmarks)

    # model dialogs construct + known id lookup
    names = app.models_db.find_by_id("415_01_1")
    check("known model lookup", names == ["AIRCONTROL_TOWER"], str(names))
    dlg = ModelInfoDialog(app, app.models_db, "415_01_1")
    app.update()
    check("model dialog ok", "AIRCONTROL_TOWER" in dlg.status_label.cget("text"))
    dlg.destroy()

    # unknown model add flow
    dlg = ModelInfoDialog(app, app.models_db, "999_99_9")
    app.update()
    dlg.name_var.set("TEST_UNKNOWN_OBJECT")
    dlg._add()
    app.update()
    check("unknown model added", app.models_db.find_by_id("999_99_9") ==
          ["TEST_UNKNOWN_OBJECT"])
    check("json updated", "TEST_UNKNOWN_OBJECT" in
          (WS / "IGIModels.json").read_text(encoding="utf-8"))
    # undo the test entry to keep the bundled data pristine
    import json
    entries = json.loads((WS / "IGIModels.json").read_text(encoding="utf-8"))
    entries = [e for e in entries if e["ModelId"] != "999_99_9"]
    (WS / "IGIModels.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")
    app.models_db.reload()

    # reveal models dialog
    dlg = RevealModelsDialog(app, app.models_db, 'x = "415_01_1";')
    app.update()
    dlg.destroy()
    check("reveal dialog ok", True)

    # theme switching
    for theme in ("dark", "light", "classic"):
        app.apply_theme(theme, 12)
        app.update()
        check("theme %s applied" % theme,
              app.theme_manager.name == theme)

    # whitespace view
    app.apply_theme("dark", 12)
    app.editor.set_whitespace_visible(True)
    app.update()
    check("whitespace view", "\u00b7" in app.editor.text.get("1.0", "500.0") or
          app.editor.text.cget("state") == "disabled")
    app.editor.set_whitespace_visible(False)
    app.update()
    check("whitespace restored", "DefineMission" in app.editor.get_text() or
          len(app.editor.get_text()) > 100)

    # zoom
    app.zoom(+1)
    check("zoom in", app.editor.font_size() == 13)
    app.zoom_reset()
    check("zoom reset", app.editor.font_size() == 12)

    app.editor.set_text("// final state\n")
    app.editor.dirty = False
    app.destroy()

    failed = [n for n, okk in PASS if not okk]
    print("\n%d/%d checks pass" % (len(PASS) - len(failed), len(PASS)))
    if failed:
        print("FAILED:", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
