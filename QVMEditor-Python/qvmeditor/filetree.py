"""Workspace file tree (the QEditor folder) with QSC/QVM aware opening."""

import os
import pathlib
import tkinter as tk
from tkinter import ttk

QVM_EXTS = {".qvm", ".qsc", ".txt", ".json", ".dat", ".mtp", ".spr", ".res"}
INTERESTING_FIRST = ("QFiles", "AIFiles", "QGraphs", "QMissions", "QWeapons",
                     "Void", "QCompiler")


class WorkspaceTree(ttk.Frame):
    def __init__(self, master, app, on_open_file):
        super().__init__(master)
        self.app = app
        self.on_open_file = on_open_file
        self.root_path = None

        self.columns = ("type",)
        self.tree = ttk.Treeview(self, columns=self.columns, show="tree headings",
                                 selectmode="browse")
        self.tree.heading("#0", text="Workspace")
        self.tree.heading("type", text="Kind")
        self.tree.column("#0", stretch=True)
        self.tree.column("type", width=64, stretch=False, anchor="center")
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")

        self.tree.bind("<Double-Button-1>", self._on_double_click)
        self.tree.bind("<Return>", self._on_double_click)
        self.tree.bind("<<TreeviewOpen>>", self._on_open)
        self.tree.bind("<Button-3>", self._on_context_menu)     # Windows
        self.tree.bind("<Button-2>", self._on_context_menu)     # macOS
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Open", command=self._open_selected)
        self.menu.add_command(label="Show in Explorer",
                              command=self._open_in_explorer)

    # ------------------------------------------------------------- population
    def set_root(self, path):
        self.tree.delete(*self.tree.get_children())
        self.root_path = pathlib.Path(path) if path else None
        if not self.root_path or not self.root_path.is_dir():
            return
        root_id = self.tree.insert("", "end",
                                   text=self.root_path.name, open=True,
                                   values=("folder", str(self.root_path)))
        self._insert_children(root_id, self.root_path, depth=0)

    def _insert_children(self, parent_id, path, depth):
        try:
            entries = sorted(path.iterdir(),
                             key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return
        folders = [p for p in entries if p.is_dir() and not p.name.startswith(".")]
        files = [p for p in entries if p.is_file() and not p.name.startswith(".")
                 and p.suffix.lower() in QVM_EXTS]
        # interesting folders first, as the original tool's workspace does
        folders.sort(key=lambda p: next(
            (i for i, name in enumerate(INTERESTING_FIRST) if name in str(p)), 99))
        for folder in folders:
            folder_id = self.tree.insert(parent_id, "end", text=folder.name,
                                         open=depth < 1,
                                         values=("folder", str(folder)))
            if depth < 2:                       # lazy-ish: two levels preloaded
                self._insert_children(folder_id, folder, depth + 1)
        for file_path in files:
            kind = file_path.suffix.lower().lstrip(".")
            self.tree.insert(parent_id, "end", text=file_path.name,
                             values=(kind, str(file_path)))

    # ------------------------------------------------------------- events
    def _on_open(self, _event):
        """Populate children of freshly expanded folders."""
        item = self.tree.focus()
        if not item:
            return
        values = self.tree.item(item, "values")
        if not values or values[0] != "folder":
            return
        path = pathlib.Path(values[1])
        if not self.tree.get_children(item):
            self._insert_children(item, path, depth=9)

    def _selected_path(self):
        selected = self.tree.selection()
        if not selected:
            return None
        values = self.tree.item(selected[0], "values")
        return values[1] if values else None

    def _on_double_click(self, event):
        self._open_selected()
        return "break"

    def _open_selected(self):
        path = self._selected_path()
        if path and os.path.isfile(path):
            self.on_open_file(path)

    def _on_context_menu(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.menu.tk_popup(event.x_root, event.y_root)

    def _open_in_explorer(self):
        path = self._selected_path()
        if not path:
            return
        target = pathlib.Path(path)
        if sys_open_folder(target):
            return
        if target.is_file():
            target = target.parent
        try:
            import subprocess
            if os.name == "nt":
                os.startfile(str(target))            # noqa: S606
            elif sys_open_folder(target):
                pass
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except Exception:
            pass


def sys_open_folder(path):
    if path.is_file():
        path = path.parent
    if os.name == "nt":
        try:
            os.startfile(str(path))                  # noqa: S606
            return True
        except OSError:
            return False
    return False
