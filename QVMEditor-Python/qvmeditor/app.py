"""Main application window: menus, workspace tree, editor, console, status bar.

This is the Python twin of the original QVMEditorForm (C# / ScintillaNET):
same menu structure, same hotkeys, same workflow — plus a workspace file tree
and a native compile/decompile engine, replacing gconv.exe and dconv.exe.
"""

import os
import pathlib
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
import tkinter.messagebox as messagebox
import tkinter.filedialog as filedialog
from tkinter import ttk

from . import APP_TITLE, APP_NAME, __version__
from .config import Settings, AppLog, app_data_dir, default_workspace
from .themes import ThemeManager, THEMES, THEME_ORDER, FONT_SIZES, resolve_theme
from .editor import QSCCodeEditor
from .search import FindReplaceBar, GotoDialog
from .filetree import WorkspaceTree
from .models import ModelsDB, ModelInfoDialog, RevealModelsDialog
from .qvm import engine
from .qvm.errors import QVMError, QSCError

QVM_FILETYPES = [("QVM files", "*.qvm"), ("QSC files", "*.qsc"),
                 ("DAT files", "*.dat"), ("Text files", "*.txt"),
                 ("All files", "*.*")]


class QVMEditorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.settings = Settings()
        self.log = AppLog()
        self.log.info(".ctor", "%s started." % APP_NAME)

        self.theme_manager = ThemeManager(self)
        self._build_widgets()
        self._build_menu()
        self._bind_hotkeys()

        self.current_file = None            # path being edited
        self.current_kind = None            # qsc | qvm | text
        self.linked_qvm = None              # .qvm the source was decompiled from

        workspace = self.settings.get("workspace") or default_workspace()
        self.set_workspace(workspace, save=False)

        self.apply_theme(self.settings.get("theme"),
                         self.settings.get("font_size"))
        self.editor.set_word_wrap(self.settings.get("word_wrap"))
        self.editor.set_auto_indent(self.settings.get("auto_indent"))
        self.editor.highlighter.set_indent_guides(self.settings.get("indent_guides"))
        if self.settings.get("console_open"):
            self.show_console()
        else:
            self.hide_console()
        try:
            self.geometry(self.settings.get("geometry"))
        except tk.TclError:
            pass
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._init_dragdrop()
        self.update_title()
        self.log.info("QVMEditorForm_Load", "Editor window ready.")

    # ================================================================ layout
    def _build_widgets(self):
        main = ttk.Frame(self)
        main.pack(fill="both", expand=True)

        self.panes = ttk.PanedWindow(main, orient="horizontal")
        self.panes.pack(fill="both", expand=True)

        self.tree = WorkspaceTree(self.panes, self, self.open_path)
        self.panes.add(self.tree, weight=0)

        editor_area = ttk.Frame(self.panes)
        self.panes.add(editor_area, weight=1)

        editor_area.grid_rowconfigure(1, weight=1)
        editor_area.grid_columnconfigure(0, weight=1)

        self.editor = QSCCodeEditor(
            editor_area, self.theme_manager,
            on_change=self._on_editor_change,
            on_status=self._on_editor_status,
            on_model_dclick=self.show_model_info)
        self.editor.grid(row=1, column=0, sticky="nsew")

        self.find_bar = FindReplaceBar(editor_area, self.editor,
                                       self.theme_manager)
        self.find_bar.grid(row=0, column=0, sticky="ew")
        self.find_bar.grid_remove()      # hidden until Ctrl+F / Ctrl+H

        self.status_label = ttk.Label(main, text="Ready.", anchor="w",
                                      padding=(8, 3))
        self.status_label.pack(fill="x", side="bottom")
        self.console = tk.Text(main, height=7, state="disabled",
                               wrap="word", takefocus=0)

        self.status_var = tk.StringVar(value="Ready.")
        self.status_label.configure(textvariable=self.status_var)

    def _build_menu(self):
        menubar = tk.Menu(self)

        # ------------------------------------------------ file menu
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Open...", accelerator="Ctrl+O",
                              command=self.open_dialog)
        file_menu.add_command(label="Save", accelerator="Ctrl+S",
                              command=self.save_file)
        file_menu.add_command(label="Save As...", command=self.save_file_as)
        self.recent_menu = tk.Menu(file_menu, tearoff=0)
        file_menu.add_cascade(label="Open Recent", menu=self.recent_menu)
        file_menu.add_separator()
        file_menu.add_command(label="Compile to QVM", accelerator="F7",
                              command=self.compile_current)
        file_menu.add_command(label="Decompile QVM...", accelerator="F8",
                              command=self.decompile_dialog)
        file_menu.add_command(label="Compile Folder...",
                              command=self.compile_folder)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        # ------------------------------------------------ edit menu
        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Undo", accelerator="Ctrl+Z",
                              command=lambda: self.editor.text.edit_undo())
        edit_menu.add_command(label="Redo", accelerator="Ctrl+Y",
                              command=lambda: self.editor.text.edit_redo())
        edit_menu.add_separator()
        edit_menu.add_command(label="Cut", accelerator="Ctrl+X",
                              command=self._cut)
        edit_menu.add_command(label="Copy", accelerator="Ctrl+C",
                              command=self._copy)
        edit_menu.add_command(label="Paste", accelerator="Ctrl+V",
                              command=self._paste)
        edit_menu.add_command(label="Delete", accelerator="Del",
                              command=self._delete_selection)
        edit_menu.add_command(label="Select All", accelerator="Ctrl+A",
                              command=lambda: (self.editor.text.tag_add(
                                  "sel", "1.0", "end-1c")))
        edit_menu.add_separator()
        edit_menu.add_command(label="Indent", accelerator="Tab",
                              command=self.editor.indent_selection)
        edit_menu.add_command(label="Outdent", accelerator="Shift+Tab",
                              command=self.editor.outdent_selection)
        edit_menu.add_separator()

        self.theme_var = tk.StringVar(value=self.settings.get("theme"))
        theme_menu = tk.Menu(edit_menu, tearoff=0)
        for choice in ("automatic", "dark", "light", "classic"):
            theme_menu.add_radiobutton(label=choice.capitalize(),
                                       variable=self.theme_var, value=choice,
                                       command=self._on_theme_choice)
        edit_menu.add_cascade(label="Theme", menu=theme_menu)

        self.font_var = tk.StringVar(value="medium")
        font_menu = tk.Menu(edit_menu, tearoff=0)
        for label_name, size in FONT_SIZES.items():
            font_menu.add_radiobutton(label=label_name.capitalize(),
                                      variable=self.font_var, value=label_name,
                                      command=lambda s=size: self.set_font_size(s))
        edit_menu.add_cascade(label="Font", menu=font_menu)
        menubar.add_cascade(label="Edit", menu=edit_menu)

        # ------------------------------------------------ search menu
        search_menu = tk.Menu(menubar, tearoff=0)
        search_menu.add_command(label="Find...", accelerator="Ctrl+F",
                                command=lambda: self.find_bar.show(replace=False))
        search_menu.add_command(label="Replace...", accelerator="Ctrl+H",
                                command=lambda: self.find_bar.show(replace=True))
        search_menu.add_command(label="Go To Line...", accelerator="Ctrl+G",
                                command=lambda: GotoDialog(self, self.editor))
        menubar.add_cascade(label="Search", menu=search_menu)

        # ------------------------------------------------ view menu
        view_menu = tk.Menu(menubar, tearoff=0)
        self.wrap_var = tk.BooleanVar(value=self.settings.get("word_wrap"))
        view_menu.add_checkbutton(label="Word Wrap", variable=self.wrap_var,
                                  command=self._on_toggle_wrap)
        self.guides_var = tk.BooleanVar(value=self.settings.get("indent_guides"))
        view_menu.add_checkbutton(label="Show Indent Guides",
                                  variable=self.guides_var,
                                  command=self._on_toggle_guides)
        self.ws_var = tk.BooleanVar(value=self.settings.get("show_whitespace"))
        view_menu.add_checkbutton(label="Show Whitespace", variable=self.ws_var,
                                  command=self._on_toggle_whitespace)
        self.linenums_var = tk.BooleanVar(value=self.settings.get("line_numbers"))
        view_menu.add_checkbutton(label="Line Numbers", variable=self.linenums_var,
                                  command=self._on_toggle_line_numbers)
        view_menu.add_separator()
        view_menu.add_command(label="Zoom In", accelerator="Ctrl+Plus",
                              command=lambda: self.zoom(+1))
        view_menu.add_command(label="Zoom Out", accelerator="Ctrl+Minus",
                              command=lambda: self.zoom(-1))
        view_menu.add_command(label="Zoom 100%", accelerator="Ctrl+0",
                              command=self.zoom_reset)
        view_menu.add_separator()
        view_menu.add_command(label="Collapse All",
                              command=self.editor.collapse_all)
        view_menu.add_command(label="Expand All", command=self.editor.expand_all)
        view_menu.add_separator()
        view_menu.add_command(label="Toggle Console (F12)",
                              command=self.toggle_console)
        menubar.add_cascade(label="View", menu=view_menu)

        # ------------------------------------------------ context menu
        self.context_menu = tk.Menu(self, tearoff=0)
        self.context_menu.add_command(label="Undo",
                                      command=lambda: self.editor.text.edit_undo())
        self.context_menu.add_command(label="Redo",
                                      command=lambda: self.editor.text.edit_redo())
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Cut", command=self._cut)
        self.context_menu.add_command(label="Copy", command=self._copy)
        self.context_menu.add_command(label="Paste", command=self._paste)
        self.context_menu.add_command(label="Delete",
                                      command=self._delete_selection)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Model Information",
                                      command=self._model_info_from_cursor)
        self.context_menu.add_command(label="Reveal All Models",
                                      command=self.reveal_all_models)

        # ------------------------------------------------ help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.config(menu=menubar)
        self._refresh_recent_menu()

        # right click in the editor opens the context menu
        self.editor.text.bind("<Button-3>", self._show_context_menu)
        self.editor.text.bind("<Button-2>", self._show_context_menu)

    # ================================================================ hotkeys
    def _bind_hotkeys(self):
        def bind(sequence, handler):
            self.bind(sequence, lambda event: (handler(), "break")[1])
        bind("<Control-o>", self.open_dialog)
        bind("<Control-s>", self.save_file)
        bind("<Control-f>", lambda: self.find_bar.show(replace=False))
        bind("<Control-h>", lambda: self.find_bar.show(replace=True))
        bind("<Control-g>", lambda: GotoDialog(self, self.editor))
        bind("<F7>", self.compile_current)
        bind("<F8>", self.decompile_dialog)
        bind("<F12>", self.toggle_console)
        bind("<Control-plus>", lambda: self.zoom(+1))
        bind("<Control-equal>", lambda: self.zoom(+1))
        bind("<Control-minus>", lambda: self.zoom(-1))
        bind("<Control-0>", self.zoom_reset)
        bind("<Escape>", self._escape)
        self.editor.text.bind("<Control-a>", self._select_all_inside)

    # ================================================================ theme / font
    def apply_theme(self, theme_choice, font_size):
        name = resolve_theme(theme_choice)
        self.theme_manager.apply(name, font_size)
        self.editor.apply_theme(self.theme_manager.theme)
        t = self.theme_manager.theme
        self.console.configure(background=t["console_bg"], foreground=t["console_fg"])
        self.editor._highlight_current_line()
        self.editor.refresh_gutter()
        self.editor._update_status()
        # mark the theme menu selection on the resolved choice
        self.theme_var.set(theme_choice)

    def _on_theme_choice(self):
        self.settings.set("theme", self.theme_var.get())
        self.apply_theme(self.theme_var.get(), self.editor.font_size())

    def set_font_size(self, size):
        self.settings.set("font_size", size)
        self.font_var.set(next(k for k, v in FONT_SIZES.items() if v == size))
        self.apply_theme(self.settings.get("theme"), size)

    def zoom(self, delta):
        size = max(8, min(28, self.editor.font_size() + delta))
        self.settings.set("font_size", size)
        self.font_var.set("custom")
        self.apply_theme(self.settings.get("theme"), size)

    def zoom_reset(self):
        self.set_font_size(FONT_SIZES["medium"])

    # ================================================================ view toggles
    def _on_toggle_wrap(self):
        self.editor.set_word_wrap(self.wrap_var.get())
        self.settings.set("word_wrap", self.wrap_var.get())

    def _on_toggle_guides(self):
        self.settings.set("indent_guides", self.guides_var.get())
        self.editor.highlighter.set_indent_guides(self.guides_var.get())
        if self.guides_var.get():
            self.editor.highlighter.schedule(0)

    def _on_toggle_whitespace(self):
        if self.editor.dirty:
            if not messagebox.askyesno(
                    "Show Whitespace",
                    "Whitespace view is read-only and will reset unsaved "
                    "changes. Continue?", parent=self):
                self.ws_var.set(False)
                return
        self.editor.set_whitespace_visible(self.ws_var.get())
        self.settings.set("show_whitespace", self.ws_var.get())

    def _on_toggle_line_numbers(self):
        self.settings.set("line_numbers", self.linenums_var.get())
        if self.linenums_var.get():
            self.editor.gutter.grid()
        else:
            self.editor.gutter.grid_remove()

    def toggle_console(self):
        if self.console.winfo_ismapped():
            self.hide_console()
        else:
            self.show_console()

    def show_console(self):
        if not self.console.winfo_ismapped():
            self.console.pack(fill="x", side="bottom", before=self.status_label)
        self.settings.set("console_open", True)

    def hide_console(self):
        self.console.pack_forget()
        self.settings.set("console_open", False)

    # ================================================================ editing helpers
    def _selected(self):
        try:
            return self.editor.text.get("sel.first", "sel.last")
        except tk.TclError:
            return ""

    def _cut(self):
        text = self.editor.text
        try:
            data = text.get("sel.first", "sel.last")
            text.delete("sel.first", "sel.last")
            self.clipboard_clear()
            self.clipboard_append(data)
        except tk.TclError:
            pass

    def _copy(self):
        data = self._selected()
        if data:
            self.clipboard_clear()
            self.clipboard_append(data)

    def _paste(self):
        try:
            data = self.clipboard_get()
        except tk.TclError:
            return
        text = self.editor.text
        try:
            text.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        text.insert("insert", data)
        text.see("insert")

    def _delete_selection(self):
        text = self.editor.text
        try:
            text.delete("sel.first", "sel.last")
        except tk.TclError:
            text.delete("insert", "insert +1c")

    def _select_all_inside(self, _event):
        self.editor.text.tag_add("sel", "1.0", "end-1c")
        return "break"

    def _show_context_menu(self, event):
        self.context_menu.tk_popup(event.x_root, event.y_root)

    def _escape(self):
        if self.find_bar.winfo_ismapped():
            self.find_bar.hide()

    def _model_info_from_cursor(self):
        from .editor import MODEL_ID_RE
        token = self.editor._token_at(self.editor.text.index("insert"))
        if token and MODEL_ID_RE.fullmatch(token):
            self.show_model_info(token)
        else:
            self.show_model_info(token or "")

    def _on_editor_change(self):
        self.update_title()

    def _on_editor_status(self, line, col):
        name = os.path.basename(self.current_file) if self.current_file else "New File"
        version = "  QVM: %s" % self.editor.qvm_version_text \
            if self.editor.qvm_version_text else ""
        dirty = " *" if self.editor.dirty else ""
        self.status_var.set("%s%s%s  |  Ln %d, Col %d  |  %s" % (
            name, version, dirty, line, col,
            self.theme_manager.theme["name"]))

    def update_title(self):
        name = os.path.basename(self.current_file) if self.current_file else "New File"
        dirty = "*" if self.editor.dirty else ""
        self.title("%s%s - %s" % (dirty, name, APP_TITLE))

    # ================================================================ workspace
    def set_workspace(self, path, save=True):
        if not path:
            return
        self.workspace_path = pathlib.Path(path)
        self.tree.set_root(path)
        self.models_db = ModelsDB(path, self.log)
        keywords = self._load_keywords()
        self.editor.highlighter.set_keywords(keywords)
        self.editor.highlighter.schedule()
        if save:
            self.settings.set("workspace", path)
        self.log.info("InitEditorAppData", "Workspace: %s" % path)
        self.status_var.set("Workspace: %s" % path)

    def _load_keywords(self):
        path = self.workspace_path / "keywords.txt" if hasattr(
            self, "workspace_path") else None
        if path and path.is_file():
            try:
                return [line.strip() for line in
                        path.read_text(encoding="latin-1").splitlines()
                        if line.strip()]
            except OSError:
                pass
        return []

    # ================================================================ file flows
    def open_dialog(self):
        path = filedialog.askopenfilename(
            title="Select QVM file", filetypes=QVM_FILETYPES, parent=self)
        if path:
            self.open_path(path)

    def open_path(self, path):
        path = str(path)
        if self.editor.dirty and not self._confirm_discard():
            return
        suffix = pathlib.Path(path).suffix.lower()
        try:
            if suffix == ".qvm":
                self._open_qvm(path)
            elif suffix == ".qsc":
                text = pathlib.Path(path).read_text(encoding="latin-1")
                self.editor.set_text(text)
                self.editor.qvm_version_text = ""
                self.current_file = path
                self.current_kind = "qsc"
                self.linked_qvm = None
                self.editor.mark_saved(path, "qsc")
            elif suffix in (".txt", ".json", ".dat", ".mtp", ".spr", ".res"):
                # Some shipped QVM scripts use the .dat extension. Detect the
                # container signature before treating a .dat as plain text.
                if suffix == ".dat" and pathlib.Path(path).read_bytes()[:4] == b"LOOP":
                    self._open_qvm(path)
                else:
                    try:
                        text = pathlib.Path(path).read_text(encoding="latin-1")
                        self.current_kind = "text"
                    except (OSError, UnicodeDecodeError):
                        text = self._hex_dump(path)
                        self.current_kind = "text"
                    self.editor.set_text(text)
                    self.editor.qvm_version_text = ""
                    self.current_file = path
                    self.linked_qvm = None
                    self.editor.mark_saved(path, "text")
            else:
                messagebox.showwarning(APP_TITLE,
                                       "File type is not a valid QVM(v5) type.",
                                       parent=self)
                return
        except QVMError as exc:
            messagebox.showerror(APP_TITLE, str(exc), parent=self)
            self.log.error("LoadDataFromFile", str(exc))
            return
        except OSError as exc:
            messagebox.showerror(APP_TITLE, "Cannot open file: %s" % exc,
                                 parent=self)
            return
        self.settings.remember_recent(path)
        self._refresh_recent_menu()
        self.update_title()
        self.editor._update_status()
        self.log.info("LoadDataFromFile", "Opened %s" % path)

    def _open_qvm(self, path):
        from .qvm.reader import parse
        from .qvm.decompiler import decompile_to_ast
        from .qvm.pretty import ast_to_qsc
        qvm = parse(path)
        text = ast_to_qsc(decompile_to_ast(qvm))
        self.editor.set_text(text)
        self.editor.qvm_version_text = "v0_%d%d" % (qvm.header["ver_major"],
                                                    qvm.header["ver_minor"])
        if qvm.experimental:
            self.editor.qvm_version_text += " (experimental)"
        self.current_file = path
        self.current_kind = "qvm"
        self.linked_qvm = path
        self.editor.mark_saved(path, "qvm")
        self.editor.dirty = False
        self.log.info("DecompileQVM", "Decompiling QVM File: %s" % path)

    @staticmethod
    def _hex_dump(path, limit=65536):
        data = pathlib.Path(path).read_bytes()[:limit]
        lines = []
        for offset in range(0, len(data), 16):
            chunk = data[offset:offset + 16]
            hexpart = " ".join("%02X" % b for b in chunk)
            asciipart = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append("%08X  %-47s  |%s|" % (offset, hexpart, asciipart))
        return "\n".join(lines)

    def save_file(self):
        if self.editor.file_path and not self.editor.dirty and \
                self.current_kind != "qvm":
            return
        if not self.current_file:
            self.save_file_as()
            return
        if self.current_kind == "qvm":
            # editing decompiled QVM source: save as .qsc beside the QVM
            qsc_path = pathlib.Path(self.current_file).with_suffix(".qsc")
            if not messagebox.askyesno(
                    "Save",
                    "This is decompiled QVM source.\nSave it as %s?" % qsc_path.name,
                    parent=self):
                self.save_file_as()
                return
            self._write_qsc(qsc_path)
            return
        self._write_qsc(self.current_file)

    def save_file_as(self):
        path = filedialog.asksaveasfilename(
            title="Save script", defaultextension=".qsc",
            filetypes=[("QSC script", "*.qsc"), ("Text", "*.txt"),
                       ("All files", "*.*")], parent=self)
        if not path:
            return
        self._write_qsc(path)

    def _write_qsc(self, path):
        content = self.editor.get_text()
        if not content.strip() and not messagebox.askyesno(
                "Save", "Script data is empty, save anyway?", parent=self):
            return
        try:
            with open(path, "w", encoding="latin-1", newline="\r\n") as handle:
                handle.write(content)
        except (OSError, UnicodeEncodeError) as exc:
            messagebox.showerror(APP_TITLE, "Cannot save: %s" % exc, parent=self)
            return
        self.current_file = str(path)
        self.current_kind = "qsc"
        self.editor.mark_saved(str(path), "qsc")
        self.update_title()
        self.editor._update_status()
        self.console_write("File saved successfully: %s" % path)
        self.log.info("saveToolStripMenuItem", "File saved successfully: %s" % path)

    def _confirm_discard(self):
        answer = messagebox.askyesnocancel(
            "Unsaved changes", "The current script has unsaved changes.\n"
            "Save before continuing?", parent=self)
        if answer is None:
            return False
        if answer:
            self.save_file()
            return not self.editor.dirty
        return True

    # ================================================================ compile / decompile
    def compile_current(self):
        """Compile the editor source to .qvm (same folder, same stem)."""
        if not self.editor.get_text().strip():
            messagebox.showwarning("Compile", "Cannot compile: script is empty.",
                                   parent=self)
            return
        source_path = self.current_file
        if not source_path:
            messagebox.showwarning("Compile",
                                   "Open or save the script first.", parent=self)
            return
        source = pathlib.Path(source_path)
        is_experimental_igi2 = (
            self.current_kind == "qvm"
            and "(experimental)" in (self.editor.qvm_version_text or "")
        )
        if is_experimental_igi2:
            # The compiler currently emits verified IGI 1 / v0.85 bytecode.
            # Never overwrite an IGI 2 / v0.87 source file with that output.
            out_path = source.with_name(source.stem + "_compiled_v085.qvm")
            if out_path.exists() and not messagebox.askyesno(
                    "Compile IGI 2 script",
                    "The compiler currently writes v0.85 (IGI 1) files.\\n"
                    "The original v0.87 file will be kept unchanged.\\n\\n"
                    "Overwrite the separate output file %s?" % out_path.name,
                    parent=self):
                return
            self.console_write(
                "WARNING: IGI 2 v0.87 compilation is experimental; "
                "writing v0.85 to a separate file. Original preserved.")
        else:
            out_path = source.with_suffix(".qvm")
            if self.current_kind == "qvm" and out_path == pathlib.Path(source_path):
                # Editing a v0.85 QVM: preserve the original before replacing it.
                backup = out_path.with_suffix(".qvm.bak")
                if out_path.exists() and not backup.exists():
                    try:
                        backup.write_bytes(out_path.read_bytes())
                        self.console_write("Backup created: %s" % backup)
                    except OSError:
                        pass
        try:
            data = engine.compile_text(self.editor.get_text())
        except (QSCError, QVMError) as exc:
            self.console_write("Compile failed: %s" % exc)
            messagebox.showerror("Compile", "Compile failed:\n%s" % exc, parent=self)
            return
        try:
            out_path.write_bytes(data)
        except OSError as exc:
            messagebox.showerror("Compile", "Cannot write %s:\n%s" % (out_path, exc),
                                 parent=self)
            return
        # verification: decompile the fresh qvm and recompile
        check = "OK"
        try:
            round_text = engine.decompile_bytes(data)
            if engine.compile_text(round_text) != data:
                check = "round-trip mismatch"
        except QVMError as exc:
            check = "round-trip error: %s" % exc
        self.console_write("Compiled %s -> %s (%d bytes), verification: %s"
                           % (source.name, out_path.name, len(data), check))
        self.log.info("Compile", "%s -> %s (%d bytes), %s"
                      % (source.name, out_path.name, len(data), check))
        self.status_var.set("Compiled %s (%d bytes)" % (out_path.name, len(data)))

    def decompile_dialog(self):
        path = filedialog.askopenfilename(
            title="Select QVM file to decompile",
            filetypes=[("QVM files", "*.qvm"), ("All files", "*.*")], parent=self)
        if not path:
            return
        source = pathlib.Path(path)
        out_path = source.with_suffix(".qsc")
        try:
            engine.decompile_file(source, out_path)
        except (QVMError, OSError) as exc:
            self.console_write("Decompile failed: %s" % exc)
            messagebox.showerror("Decompile", str(exc), parent=self)
            return
        self.console_write("Decompiling done: %s -> %s"
                           % (source.name, out_path.name))
        self.log.info("DecompileQVM", "%s -> %s" % (source, out_path))
        self.open_path(str(out_path))

    def compile_folder(self):
        folder = filedialog.askdirectory(title="Folder of .qsc scripts to compile",
                                         parent=self)
        if not folder:
            return
        src = pathlib.Path(folder)
        out = filedialog.askdirectory(
            title="Output folder for compiled .qvm files", parent=self)
        if not out:
            return
        count, failed = 0, 0
        for qsc_path in sorted(src.rglob("*.qsc")):
            rel = qsc_path.relative_to(src)
            target = pathlib.Path(out) / rel.with_suffix(".qvm")
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                engine.compile_file(qsc_path, target)
                count += 1
            except (QSCError, QVMError, OSError) as exc:
                failed += 1
                self.console_write("  failed: %s (%s)" % (rel, exc))
        self.console_write("Compiled %d scripts into %s (%d failed)"
                           % (count, out, failed))

    # ================================================================ models
    def show_model_info(self, model_id):
        if not model_id:
            return
        ModelInfoDialog(self, self.models_db, model_id,
                        on_added=self._on_model_added)

    def _on_model_added(self, model_id, name):
        self.console_write("Model saved: %s = %s" % (name, model_id))
        self.log.info("scriptViewerText_MouseDoubleClick",
                      "Model saved %s : %s" % (model_id, name))

    def reveal_all_models(self):
        RevealModelsDialog(self, self.models_db, self.editor.get_text())

    # ================================================================ console
    def console_write(self, message):
        self.console.configure(state="normal")
        self.console.insert("end", message + "\n")
        self.console.see("end")
        self.console.configure(state="disabled")
        if not self.console.winfo_ismapped():
            self.show_console()

    # ================================================================ recent
    def _refresh_recent_menu(self):
        self.recent_menu.delete(0, "end")
        recent = self.settings.get("recent_files") or []
        if not recent:
            self.recent_menu.add_command(label="(empty)", state="disabled")
        for path in recent[:8]:
            self.recent_menu.add_command(
                label=path, command=lambda p=path: self.open_path(p))

    # ================================================================ drag & drop
    def _init_dragdrop(self):
        """Native drag & drop when the optional tkinterdnd2 wrapper exists."""
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD  # noqa: F401
        except ImportError:
            return
        # registering on a plain tk.Tk is not possible; tkinterdnd2 must own
        # the root. Documented in the README instead of half-working here.
        self.log.info("InitDragDropFile",
                      "tkinterdnd2 present but root is tk.Tk; drop needs "
                      "python main.py --dnd")

    # ================================================================ about / close
    def show_about(self):
        messagebox.showinfo(
            "About",
            "%s (Python)\n\n"
            "A from-scratch Python rewrite of Project I.G.I QVM Editor v0.7\n"
            "(original by Haseeb Mir, C#/.NET 4.8).\n\n"
            "Native QSC/QVM engine: compiles and decompiles .qvm scripts\n"
            "in process, byte compatible with the game's own files -\n"
            "gconv.exe / dconv.exe are no longer needed.\n\n"
            "Version: %s\n"
            "GUI: tkinter\n\n"
            "Credits: Haseeb Mir (original editor), Artiom (original\n"
            "QCompiler tools), the IGI research community (QVM format)." % (
                APP_TITLE, __version__),
            parent=self)

    def on_close(self):
        if self.editor.dirty and not self._confirm_discard():
            return
        self.settings.set("geometry", self.geometry())
        self.settings.save()
        self.log.info("exitToolStripMenuItem", "Editor closed.")
        self.destroy()


def main():
    app = QVMEditorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
