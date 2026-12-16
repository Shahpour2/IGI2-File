"""Weapons tab: weapon group JSON editor + weaponconfig.qvm string viewer."""

import json
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from . import theme
from .qvm import read_qvm, QvmError


class WeaponsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.folder = None
        self.current_path = None
        self.loading = False

        bar = tk.Frame(self, bg=theme.BG_PANEL)
        bar.pack(fill="x")
        ttk.Button(bar, text="Open QWeapons/Group Folder", command=self.open_folder).pack(side="left", padx=4, pady=4)
        ttk.Button(bar, text="Add Row", command=self.add_row).pack(side="left", padx=2)
        ttk.Button(bar, text="Remove Row", command=self.remove_row).pack(side="left", padx=2)
        ttk.Button(bar, text="Save", style="Accent.TButton", command=self.save).pack(side="left", padx=2)
        ttk.Button(bar, text="Open weaponconfig.qvm", command=self.open_qvm).pack(side="left", padx=(16, 2))
        self.info_var = tk.StringVar(value="Weapon groups are JSON lists: [{Weapon, Ammo}, ...]")
        ttk.Label(bar, textvariable=self.info_var, style="Dim.TLabel").pack(side="left", padx=12)

        pan = ttk.PanedWindow(self, orient="horizontal")
        pan.pack(fill="both", expand=True)

        # left: group files
        left = tk.Frame(pan, bg=theme.BG_PANEL)
        ttk.Label(left, text="Weapon group files", style="Dim.TLabel").pack(anchor="w", padx=6, pady=(6, 0))
        self.tree = ttk.Treeview(left, show="tree", height=16)
        self.tree.pack(fill="both", expand=True, padx=(6, 0), pady=4)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        pan.add(left, weight=1)

        # right: table editor + qvm strings
        right = tk.Frame(pan, bg=theme.BG_PANEL)
        cols = ("weapon", "ammo")
        self.tv = ttk.Treeview(right, columns=cols, show="headings", height=10)
        self.tv.heading("weapon", text="Weapon")
        self.tv.heading("ammo", text="Ammo")
        self.tv.column("weapon", width=220)
        self.tv.column("ammo", width=110, anchor="center")
        self.tv.pack(fill="both", expand=True, padx=8, pady=(8, 2))
        self.tv.bind("<Double-1>", self._edit_cell)
        ttk.Label(right, text="Double-click a cell to edit (Weapon = weapon id, Ammo = rounds).",
                  style="Dim.TLabel").pack(anchor="w", padx=8)
        ttk.Label(right, text="weaponconfig.qvm strings (read-only)", style="Dim.TLabel").pack(anchor="w", padx=8, pady=(10, 0))
        self.qvm_text = tk.Text(right, height=10, bg=theme.BG, fg=theme.FG, relief="flat",
                                insertbackground=theme.FG, font=("Consolas", 9))
        qsb = ttk.Scrollbar(right, orient="vertical", command=self.qvm_text.yview)
        self.qvm_text.configure(yscrollcommand=qsb.set)
        qsb.pack(side="right", fill="y", padx=(0, 8), pady=(2, 8))
        self.qvm_text.pack(fill="both", expand=True, padx=(8, 0), pady=(2, 8))
        pan.add(right, weight=3)

    def open_folder(self, path=None):
        if not path:
            path = filedialog.askdirectory(title="Select QWeapons/Group folder")
            if not path:
                return
        self.folder = path
        self.tree.delete(*self.tree.get_children())
        root = self.tree.insert("", "end", text=os.path.basename(path), open=True, values=[path])
        try:
            for name in sorted(os.listdir(path)):
                if name.lower().endswith(".json"):
                    self.tree.insert(root, "end", text=name[:-5], values=[os.path.join(path, name)])
        except OSError:
            pass
        self.app.settings["weapons_folder"] = path
        self.app.save_settings()

    def _on_select(self, event=None):
        item = self.tree.focus()
        if not item:
            return
        vals = self.tree.item(item, "values")
        if not vals or not vals[0] or not os.path.isfile(vals[0]):
            return
        self.load_file(vals[0])

    def load_file(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            messagebox.showerror("Weapons", "Cannot read JSON:\n%s" % e)
            return
        self.current_path = path
        self.loading = True
        self.tv.delete(*self.tv.get_children())
        for entry in data:
            w = str(entry.get("Weapon", ""))
            a = str(entry.get("Ammo", 0))
            self.tv.insert("", "end", values=(w, a))
            self.app.remember_weapon(w)
        self.loading = False

    def _edit_cell(self, event):
        if self.loading:
            return
        item = self.tv.identify_row(event.y)
        col = self.tv.identify_column(event.x)
        if not item or col not in ("#1", "#2"):
            return
        x, y, w, h = self.tv.bbox(item, col)
        cur = self.tv.set(item, col)
        ent = tk.Entry(self.tv, bg=theme.BG, fg=theme.FG, insertbackground=theme.FG,
                       relief="flat", font=("Segoe UI", 9))
        ent.place(x=x, y=y, width=w, height=h)
        ent.insert(0, cur)
        ent.focus_set()

        def commit(e=None):
            val = ent.get().strip()
            if col == "#1":
                self.tv.set(item, "weapon", val)
                self.app.remember_weapon(val)
            else:
                try:
                    val = str(max(0, int(val)))
                except ValueError:
                    val = "0"
                self.tv.set(item, "ammo", val)
            ent.destroy()

        ent.bind("<Return>", commit)
        ent.bind("<FocusOut>", commit)

    def add_row(self):
        self.tv.insert("", "end", values=("NEW_WEAPON", 100))

    def remove_row(self):
        sel = self.tv.selection()
        for s in sel:
            self.tv.delete(s)

    def save(self):
        if self.loading or not self.current_path:
            messagebox.showinfo("Save", "No weapon group loaded.")
            return
        data = []
        for item in self.tv.get_children():
            w, a = self.tv.item(item, "values")
            try:
                a = int(a)
            except (TypeError, ValueError):
                a = 0
            data.append({"Weapon": str(w), "Ammo": a})
        try:
            with open(self.current_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except OSError as e:
            messagebox.showerror("Save", e)
            return
        self.app.set_status("Saved %s" % os.path.basename(self.current_path))

    def open_qvm(self):
        path = filedialog.askopenfilename(title="Open weaponconfig.qvm",
                                          filetypes=[("QVM files", "*.qvm"), ("All files", "*.*")])
        if not path:
            return
        try:
            qvm = read_qvm(path)
        except QvmError as e:
            messagebox.showerror("QVM", str(e))
            return
        self.qvm_text.delete("1.0", "end")
        self.qvm_text.insert("1.0", "header: version=%d flag=%d strings=%d code=%d bytes\n\n"
                             % (qvm.version, qvm.flag1, len(qvm.strings), qvm.code_size))
        for i, s in enumerate(qvm.strings):
            self.qvm_text.insert("end", "[%3d] %s\n" % (i, s))
        self.app.set_status("Loaded %s (%d strings)" % (os.path.basename(path), len(qvm.strings)))
