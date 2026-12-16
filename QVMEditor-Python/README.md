# QVM Editor — Python edition

A **from-scratch Python rewrite** of *Project I.G.I — QVM Editor v0.7*
(the original C#/.NET 4.8 tool by Haseeb Mir) and its QEditor workspace.
The whole program is now one portable Python package: the editor, the
workspace browser, the model database and — the big one — a **native QSC ↔ QVM
compiler/decompiler** that replaces the old `gconv.exe` / `dconv.exe`
toolchain entirely. No .NET, no Windows binaries, no external tools.

```
main.py                    entry point — python main.py
qvmeditor/
  app.py                   main window, menus, compile/decompile flows
  editor.py                code editor: gutter, folding, bookmarks, guides
  highlight.py             QSC syntax highlighting
  search.py                find/replace bar + goto line
  filetree.py              workspace tree (QEditor folder)
  models.py                IGIModels.json database + dialogs
  themes.py                Dark / Light / Classic themes, font sizes
  config.py                settings (config.json) + QVMEditor.log
  qvm/                     THE ENGINE (pure stdlib)
    reader.py              QVM container + bytecode reader
    decompiler.py          stack machine replay -> syntax tree
    pretty.py              syntax tree -> QSC text (toolchain layout)
    qsc_parser.py          QSC source -> syntax tree
    writer.py              syntax tree -> QVM bytes (byte-exact rules)
    engine.py, opcodes.py, __main__.py (CLI)
tests/                     validation suite (run against the shipped QFiles)
QEditor/                   your workspace data (keywords, models, QFiles...)
```

![Dark theme](docs/screenshot_dark.png)

## Run

Requires Python **3.9+** with tkinter (bundled with the standard Windows/macOS
installers; on Debian/Ubuntu: `sudo apt install python3-tk`).

```
python main.py            (or double click "Run QVM Editor (Windows).bat")
```

There are **no third-party dependencies**. Everything uses the standard
library.

## What it does

* **Open** `.qvm` — the script is decompiled in memory and shown as QSC
  source; the status bar shows the QVM version (`v0_85`, or
  `v0_87 (experimental)` for IGI 2 files). Save writes a `.qsc` beside it.
* **Open** `.qsc` / `.txt` / `.json` / `.dat` (text or hex view).
* **Compile to QVM (F7)** — compiles the current source, writes
  `<name>.qvm` beside it, verifies a full decompile→recompile round trip and
  reports the result in the console. When recompiling over a QVM you opened,
  the original is kept as `<name>.qvm.bak` first.
* **Decompile QVM (F8)** — pick any `.qvm`, get a `.qsc` next to it, opened.
* **Compile Folder...** — compiles a whole tree of `.qsc` files into an
  output folder, mirroring the layout (the old `compile.bat` workflow).
* **Workspace tree** — browse the QEditor folder, double-click to open.
* **Model Information** — double-click a model id such as `117_01_1` (or
  right-click → Model Information): the editor resolves it against
  `IGIModels.json`. Unknown ids offer to be named and are appended to the
  database, exactly like the original "improve it" flow.
* **Reveal All Models** — right-click → lists every model id in the file.
* **Editor** — syntax highlighting (`keywords.txt`), line numbers, bookmarks
  (click the left gutter), code folding (`+`/`−` boxes, Collapse/Expand All),
  bracket matching, auto-indent, word wrap, indent guides, whitespace view,
  zoom, find/replace (Ctrl+F / Ctrl+H, Enter = next, Shift+Enter = previous,
  Esc = close), go to line (Ctrl+G).
* **Themes** — Dark (modern), Light, Classic (Win2000 style), plus Automatic
  (follows the clock: dark 18:00–06:00, or the Windows app-mode setting).
  Font sizes small/medium/large like the original.

## Hotkeys (same as v0.7)

Ctrl+O open · Ctrl+S save · Ctrl+Z/Y undo/redo · Ctrl+F find · Ctrl+H replace
· Ctrl+G goto · F7 compile · F8 decompile · F12 console · Ctrl+Plus/Minus/0
zoom · Tab / Shift+Tab indent/outdent

## The native QVM engine

The `LOOP` v8.5 container is read and written in process: header, identifier
pool, string pool, 49-opcode stack machine. Compiling is held to the same
byte-exact rules the game's own compiler uses (first-use pools, `PUSH0/1/M`
for 0/1/−1, narrowest signed literal pushes, unsigned pool indices by width,
negative literals as unary minus, trailing `BRK`), and decompiling reproduces
the toolchain's text layout (tabs, blank lines after `else`/`while` bodies,
300-character argument wrapping, nested calls on their own line, CRLF files).

Validation, against the game files shipped in this workspace
(`tests/validate_corpus.py`):

```
56 QSC/QVM pairs
write  (qsc -> qvm bytes) : 54/56 pass (+2 hand-edited sources, documented)
read   (qvm -> qsc text)  : 52/56 pass (+2 legacy-layout files, documented)
round  (qvm->qsc->qvm)    : 56/56 pass, byte for byte
59/59 .qvm files decompile + recompile byte-exact
```

The two "expected edit" files (`humanplayer`, `mainmenu` .qsc) are out of
sync with their `.qvm` in the workspace itself (strings were blanked /
parameter names substituted after decompilation) — they still compile fine,
just not to those exact old bytes. Two `objects.qsc` files were produced by
an older decompiler with a slightly different indentation style.

**IGI 2 (v0.87):** files are detected and *attempted* with the same
instruction set, marked experimental — the shipped IGI 1 corpus is what is
verified byte-exact. Compiling always produces v0.85.

## Command line (no GUI needed)

```
python -m qvmeditor.qvm info      <file.qvm>
python -m qvmeditor.qvm decompile <file.qvm> [out.qsc]
python -m qvmeditor.qvm compile   <file.qsc> [out.qvm]
python -m qvmeditor.qvm disasm    <file.qvm>
```

## Tests

```
python tests/test_engine.py        engine unit tests (24 checks)
python tests/validate_corpus.py    byte-exact corpus validation
python tests/stress_all_qvm.py     every .qvm round-trips
python tests/test_gui.py           GUI functional test (needs a display)
```

## Notes

* Settings live in `%APPDATA%\QVMEditor-Python\config.json`
  (`~/.config/QVMEditor-Python` elsewhere) together with `QVMEditor.log`.
* The original `QCompiler` folder with `gconv.exe`/`dconv.exe` is not bundled
  — the native engine replaces it. Keep your original `QEditor.zip` if you
  want the old tools for comparison.
* Drag & drop needs the optional `tkinterdnd2` package; opening via the tree
  or Ctrl+O always works.

## Credits

* **Haseeb Mir** — original Project I.G.I QVM Editor (v0.7) and the IGI
  ToolKit; his project-igi-editor work documented the QVM container and
  opcode set that this engine implements.
* **Artiom** — the original gconv/dconv compiler tools.
* The IGI modding and research community for the shared format knowledge.

This rewrite is an independent implementation of a documented file format;
it contains no code from the original tools.
