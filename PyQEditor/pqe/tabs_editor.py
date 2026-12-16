"""Script Editor tab: QSC file tree + multi-tab editor + save/save all."""

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from . import theme
from .widgets import QscText, FindBar

TEXT_EXTS = (".qsc", ".txt", ".json", ".ini", ".log", ".qsc.bak")


def is_text_file(name):
    low = name.lower()
    return any(low.endswith(e) for e in TEXT_EXTS)


class EditorTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.editors = {}            # path -> QscText
        self.tab_by_editor = {}      # QscText -> ttk.Frame
        self.current = None

        # top toolbar
        bar = tk.Frame(self, bg=theme.BG_PANEL)
        bar.pack(fill="x")
        ttk.Button(bar, text="Open Folder", command=self.open_folder).pack(side="left", padx=4, pady=4)
        ttk.Button(bar, text="Save", command=self.save_current).pack(side="left", padx=2)
        ttk.Button(bar, text="Save All", command=self.save_all).pack(side="left", padx=2)
        ttk.Button(bar, text="Find", command=self.show_find).pack(side="left", padx=2)
        self.path_var = tk.StringVar(value="No folder opened - use 'Open Folder' and pick your QEditor folder")
        ttk.Label(bar, textvariable=self.path_var, style="Dim.TLabel").pack(side="left", padx=12)

        self.findbar = None

        # main split: tree | editor stack
        pan = ttk.PanedWindow(self, orient="horizontal")
        pan.pack(fill="both", expand=True)

        # --- file tree
        treeframe = tk.Frame(pan, bg=theme.BG_PANEL)
        self.tree = ttk.Treeview(treeframe, show="tree", selectmode="browse")
        tvsb = ttk.Scrollbar(treeframe, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tvsb.set)
        tvsb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewOpen>>", self._on_open_node)
        self.tree.bind("<Double-1>", self._on_select)
        pan.add(treeframe, weight=1)

        # --- editor notebook
        self.nb = ttk.Notebook(pan)
        pan.add(self.nb, weight=4)
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        # status
        status = tk.Frame(self, bg=theme.BG)
        status.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar(value="Ln 1, Col 1")
        ttk.Label(status, textvariable=self.status_var, style="Dim.TLabel").pack(side="right", padx=8)

    # ---------------------------------------------------------- folder
    def open_folder(self, path=None):
        if not path:
            path = filedialog.askdirectory(title="Select QEditor folder (contains QFiles) or any script folder")
            if not path:
                return
        self.folder = path
        self.path_var.set(path)
        self.tree.delete(*self.tree.get_children())
        node = self.tree.insert("", "end", text=os.path.basename(path) or path,
                                open=True, values=[path], tags="dir")
        self._fill_node(node, path)
        self.app.settings["editor_folder"] = path
        self.app.save_settings()

    def _fill_node(self, node, path):
        try:
            entries = sorted(os.listdir(path), key=str.lower)
        except OSError as e:
            self.tree.insert(node, "end", text="(error: %s)" % e)
            return
        for name in entries:
            if name.startswith("."):
                continue
            full = os.path.join(path, name)
            if os.path.isdir(full):
                child = self.tree.insert(node, "end", text=name, open=False,
                                         values=[full], tags="dir")
                if self._has_children(full):
                    self.tree.insert(child, "end", text="...", values=[""])
            elif is_text_file(name):
                self.tree.insert(node, "end", text=name, values=[full], tags="file")

    def _has_children(self, path):
        try:
            for name in os.listdir(path):
                if name.startswith("."):
                    continue
                full = os.path.join(path, name)
                if os.path.isdir(full) or is_text_file(name):
                    return True
        except OSError:
            pass
        return False

    def _on_open_node(self, event=None):
        item = self.tree.focus()
        if not item:
            return
        path = self.tree.item(item, "values")[0] if self.tree.item(item, "values") else ""
        # clear the placeholder child
        for c in self.tree.get_children(item):
            if not self.tree.item(c, "values")[0]:
                self.tree.delete(c)
        if path and os.path.isdir(path):
            have = [self.tree.item(c, "text") for c in self.tree.get_children(item)]
            if not have:
                self._fill_node(item, path)

    def _on_select(self, event=None):
        item = self.tree.focus()
        if not item:
            return
        vals = self.tree.item(item, "values")
        if not vals or not vals[0]:
            return
        path = vals[0]
        if os.path.isfile(path):
            self.open_file(path)

    # ---------------------------------------------------------- editors
    def open_file(self, path):
        path = os.path.abspath(path)
        if path in self.editors:
            self.nb.select(self.tab_by_editor[self.editors[path]])
            return
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            messagebox.showerror("Open", "Cannot open file:\n%s" % e)
            return
        # remember the file's original line ending so Save preserves it
        eol = "\r\n" if b"\r\n" in raw[:65536] else "\n"
        content = raw.decode("utf-8", errors="replace")
        content = content.replace("\r\n", "\n").replace("\r", "\n")
        tab = tk.Frame(self.nb, bg=theme.BG_EDITOR)
        ed = QscText(tab, highlight=True, on_change=lambda p=path: self._on_editor_change(p))
        ed.set_keywords(self.app.keywords)
        ed.pack(fill="both", expand=True)
        label = os.path.basename(path)
        self.nb.add(tab, text=label)
        self.editors[path] = ed
        self.tab_by_editor[ed] = tab
        tab.path = path
        tab.eol = eol
        ed.set_text(content)   # after packing; triggers highlight
        self.nb.select(tab)

    def _on_editor_change(self, path):
        ed = self.editors.get(path)
        if not ed:
            return
        tab = self.tab_by_editor[ed]
        name = os.path.basename(path)
        current_label = self.nb.tab(tab, "text")
        if ed.is_dirty() and not current_label.endswith(" *"):
            self.nb.tab(tab, text=name + " *")

    def _on_tab_changed(self, event=None):
        tab = self.nb.nametowidget(self.nb.select()) if self.nb.tabs() else None
        self.current = getattr(tab, "path", None) if tab else None
        self._update_status()

    def current_editor(self):
        if self.current and self.current in self.editors:
            return self.editors[self.current]
        return None

    def _on_cursor_move(self, event=None):
        self._update_status()

    def _update_status(self):
        ed = self.current_editor()
        if ed:
            pos = ed.cursor_pos()
            ln, col = pos.split(".")
            self.status_var.set("Ln %s, Col %d   |   %s" % (ln, int(col) + 1, self.current))
        else:
            self.status_var.set("No file open")

    # ---------------------------------------------------------- actions
    def save_current(self):
        ed = self.current_editor()
        if ed:
            self.save_editor(ed)

    def save_all(self):
        for ed in self.editors.values():
            if ed.is_dirty():
                self.save_editor(ed)

    def save_editor(self, ed):
        path = self.current if ed is self.current_editor() else None
        if not path:
            for p, e in self.editors.items():
                if e is ed:
                    path = p
                    break
        if not path:
            return
        text = ed.get("1.0", "end-1c")
        eol = getattr(self.tab_by_editor.get(ed), "eol", "\n")
        if eol == "\r\n":
            text = text.replace("\n", "\r\n")
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        except OSError as e:
            messagebox.showerror("Save", "Cannot save:\n%s" % e)
            return
        ed.set_dirty(False)
        tab = self.tab_by_editor[ed]
        self.nb.tab(tab, text=os.path.basename(path))

    def show_find(self):
        if self.findbar is None:
            self.findbar = FindBar(self, self.current_editor)
        if not self.findbar.visible:
            toolbar = self.winfo_children()[0]
            self.findbar.pack(fill="x", after=toolbar)
        for w in self.findbar.winfo_children():
            if isinstance(w, ttk.Entry):
                w.focus_set()

    def check_syntax(self):
        """Syntax-check the current file and report to compiler tab."""
        ed = self.current_editor()
        if not ed:
            messagebox.showinfo("Syntax Check", "Open a QSC file first.")
            return
        self.app.show_compiler_tab(check_path=self.current)
