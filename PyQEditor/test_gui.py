"""GUI smoke test under Xvfb: drive the app through all tabs and capture
screenshots to /tmp/pyq_shots/.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ.setdefault("DISPLAY", ":99")

import tkinter as tk  # noqa: E402

from pqe.app import App  # noqa: E402

SHOTS = "/tmp/pyq_shots"
os.makedirs(SHOTS, exist_ok=True)
QEDITOR_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("QEDITOR_ROOT")
if not QEDITOR_ROOT or not os.path.isdir(QEDITOR_ROOT):
    raise SystemExit("Usage: python test_gui.py <QEditor_folder> (or set QEDITOR_ROOT)")


def snap(app, name):
    import time
    time.sleep(0.45)            # let the 160ms highlight debounce fire
    app.update_idletasks()
    app.update()
    from PIL import ImageGrab
    x = app.winfo_rootx()
    y = app.winfo_rooty()
    w = app.winfo_width()
    h = app.winfo_height()
    img = ImageGrab.grab(xdisplay=os.environ["DISPLAY"])
    img.crop((x, y, x + w, y + h)).save(os.path.join(SHOTS, name))
    print("shot:", name)


def main():
    app = App()
    app.geometry("1280x800+0+0")
    app.update()
    app.load_qeditor_root(QEDITOR_ROOT, quiet=True)
    app.update()

    # --- editor tab: open a file with content
    guard = os.path.join(QEDITOR_ROOT, "QFiles", "IGI_QSC", "common", "ai", "guard.qsc")
    app.editor_tab.open_file(guard)
    mission = os.path.join(QEDITOR_ROOT, "QFiles", "IGI_QSC", "missions", "location0",
                           "level2", "mission.qsc")
    app.editor_tab.open_file(mission)
    # bring the guard editor back to front (keyword-rich view)
    app.editor_tab.nb.select(app.editor_tab.tab_by_editor[app.editor_tab.editors[os.path.abspath(guard)]])
    app.update()
    snap(app, "01_editor.png")

    # --- AI tab
    app.nb.select(app.ai_tab)
    # select first enemy json if present
    for item in app.ai_tab._walk_tree():
        vals = app.ai_tab.tree.item(item, "values")
        if vals and vals[0].lower().endswith(".json"):
            app.ai_tab.tree.selection_set(item)
            app.ai_tab.tree.see(item)
            break
    app.update()
    snap(app, "02_ai.png")

    # --- models tab
    app.nb.select(app.models_tab)
    app.models_tab.var_search.set("GUARD")
    app.update()
    snap(app, "03_models.png")

    # --- weapons tab
    app.nb.select(app.weapons_tab)
    for item in app.weapons_tab.tree.get_children():
        kids = app.weapons_tab.tree.get_children(item)
        if kids:
            app.weapons_tab.tree.selection_set(kids[0])
            break
    app.update()
    snap(app, "04_weapons.png")

    # --- compiler tab: syntax check current file + inspect qvm (log output)
    app.nb.select(app.compiler_tab)
    app.compiler_tab.check_text(
        open(guard, encoding="utf-8", errors="replace").read(), "guard.qsc")
    from pqe.qvm import read_qvm, disassemble
    q = read_qvm(os.path.join(QEDITOR_ROOT, "aiIdle.qvm"))
    app.compiler_tab._log_header("=== QVM INSPECTOR: aiIdle.qvm ===")
    app.compiler_tab._log("size=%d  version=%d  flag=%d  strings=%d  code=%d bytes"
                          % (q.size, q.version, q.flag1, len(q.strings), q.code_size))
    for i, s in enumerate(q.strings):
        app.compiler_tab._log("  [%3d] %s" % (i, s))
    app.compiler_tab._log("DISASSEMBLY:")
    for line in disassemble(q):
        app.compiler_tab._log("  " + line)
    app.update()
    snap(app, "05_compiler.png")

    app.destroy()
    print("ALL TABS OK")


if __name__ == "__main__":
    main()
