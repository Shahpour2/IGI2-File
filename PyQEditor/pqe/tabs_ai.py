"""AI Editor tab: form editor for AIFiles/AI-Json enemy definitions."""

import json
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

from . import theme


class AiTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.folder = None
        self.current_path = None
        self.loading = False

        bar = tk.Frame(self, bg=theme.BG_PANEL)
        bar.pack(fill="x")
        ttk.Button(bar, text="Open AIFiles Folder", command=self.open_folder).pack(side="left", padx=4, pady=4)
        ttk.Button(bar, text="New Enemy", command=self.new_enemy).pack(side="left", padx=2)
        ttk.Button(bar, text="Delete", command=self.delete_enemy).pack(side="left", padx=2)
        ttk.Button(bar, text="Save", style="Accent.TButton", command=self.save).pack(side="left", padx=2)
        self.info_var = tk.StringVar(value="Select the AIFiles folder inside your QEditor folder")
        ttk.Label(bar, textvariable=self.info_var, style="Dim.TLabel").pack(side="left", padx=12)

        pan = ttk.PanedWindow(self, orient="horizontal")
        pan.pack(fill="both", expand=True)

        # left: level folders -> enemy list
        left = tk.Frame(pan, bg=theme.BG_PANEL)
        ttk.Label(left, text="Enemy files", style="Dim.TLabel").pack(anchor="w", padx=6, pady=(6, 0))
        self.tree = ttk.Treeview(left, show="tree", height=18)
        tvsb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tvsb.set)
        self.tree.pack(fill="both", expand=True, padx=(6, 0), pady=4)
        tvsb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        pan.add(left, weight=1)

        # right: form
        right = tk.Frame(pan, bg=theme.BG_PANEL)
        form = tk.Frame(right, bg=theme.BG_PANEL)
        form.pack(anchor="n", fill="x", padx=16, pady=12)

        def row(r, label):
            ttk.Label(form, text=label, style="Dim.TLabel").grid(row=r, column=0, sticky="w", pady=5, padx=(0, 12))
            return r

        row(0, "AI Count")
        self.var_count = tk.StringVar(value="1")
        ttk.Spinbox(form, from_=1, to=99, textvariable=self.var_count, width=12).grid(row=0, column=1, sticky="w")

        row(1, "AI Type")
        self.var_type = tk.StringVar()
        self.cmb_type = ttk.Combobox(form, textvariable=self.var_type, width=34, values=[])
        self.cmb_type.grid(row=1, column=1, sticky="w")

        row(2, "Model ID")
        self.var_model = tk.StringVar()
        self.cmb_model = ttk.Combobox(form, textvariable=self.var_model, width=34, values=[])
        self.cmb_model.grid(row=2, column=1, sticky="w")

        row(3, "Weapon")
        self.var_weapon = tk.StringVar()
        self.cmb_weapon = ttk.Combobox(form, textvariable=self.var_weapon, width=34, values=[])
        self.cmb_weapon.grid(row=3, column=1, sticky="w")

        row(4, "Graph ID")
        self.var_graph = tk.StringVar(value="1")
        ttk.Spinbox(form, from_=0, to=99999, textvariable=self.var_graph, width=12).grid(row=4, column=1, sticky="w")

        self.var_friendly = tk.BooleanVar(value=False)
        ttk.Checkbutton(form, text="Friendly", variable=self.var_friendly).grid(row=5, column=1, sticky="w", pady=4)
        self.var_guard = tk.BooleanVar(value=False)
        ttk.Checkbutton(form, text="Guard Generator", variable=self.var_guard).grid(row=6, column=1, sticky="w", pady=4)

        # raw JSON preview
        ttk.Label(right, text="Raw JSON", style="Dim.TLabel").pack(anchor="w", padx=16)
        self.preview = tk.Text(right, height=9, bg=theme.BG, fg=theme.FG, relief="flat",
                               insertbackground=theme.FG, font=("Consolas", 9))
        self.preview.pack(fill="both", expand=True, padx=16, pady=(2, 12))
        pan.add(right, weight=2)

        # Keep the JSON preview synchronized with every form control.
        for var in (self.var_count, self.var_type, self.var_model, self.var_weapon,
                    self.var_graph, self.var_friendly, self.var_guard):
            var.trace_add("write", self._on_form_change)

    # ------------------------------------------------------------- data
    def open_folder(self, path=None):
        if not path:
            path = filedialog.askdirectory(title="Select AIFiles folder (contains AI-Json)")
            if not path:
                return
        self.folder = path
        self.info_var.set(path)
        self.tree.delete(*self.tree.get_children())
        root = self.tree.insert("", "end", text=os.path.basename(path), open=True, values=[path])
        self._fill(root, path)
        self.app.settings["ai_folder"] = path
        self.app.save_settings()
        # populate combos
        self.cmb_type["values"] = sorted(self.app.aitypes)
        self.cmb_model["values"] = sorted(self.app.model_ids)

    def _fill(self, node, path):
        try:
            entries = sorted(os.listdir(path))
        except OSError:
            return
        for name in entries:
            full = os.path.join(path, name)
            if os.path.isdir(full):
                child = self.tree.insert(node, "end", text=name, open=name.endswith("enemies"), values=[full])
                self._fill(child, full)
            elif name.lower().endswith(".json"):
                self.tree.insert(node, "end", text=name[:-5], values=[full])

    def refresh_weapons(self):
        self.cmb_weapon["values"] = sorted(self.app.weapon_ids)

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
            messagebox.showerror("AI Editor", "Cannot read JSON:\n%s" % e)
            return
        self.current_path = path
        self.loading = True
        self.var_count.set(str(data.get("aiCount", 1)))
        self.var_type.set(str(data.get("aiType", "")))
        self.var_model.set(str(data.get("model", "")))
        self.var_weapon.set(str(data.get("weapon", "")))
        self.var_graph.set(str(data.get("graphId", 0)))
        self.var_friendly.set(bool(data.get("friendly", False)))
        self.var_guard.set(bool(data.get("guardGenerator", False)))
        self.loading = False
        self._sync_preview()
        # remember weapons seen for the combobox list
        w = str(data.get("weapon", ""))
        if w:
            self.app.remember_weapon(w)

    def _on_form_change(self, *_args):
        if not self.loading:
            self._sync_preview()

    def _sync_preview(self):
        try:
            preview_text = self.build_json()
        except ValueError as e:
            preview_text = "Invalid input: %s" % e
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", preview_text)

    def build_json(self):
        try:
            count = int(self.var_count.get())
        except ValueError:
            raise ValueError("AI Count must be a whole number.")
        if not 1 <= count <= 99:
            raise ValueError("AI Count must be between 1 and 99.")
        try:
            graph = int(self.var_graph.get())
        except ValueError:
            raise ValueError("Graph ID must be a whole number.")
        if not 0 <= graph <= 99999:
            raise ValueError("Graph ID must be between 0 and 99999.")
        obj = {
            "aiCount": count,
            "aiType": self.var_type.get(),
            "model": self.var_model.get(),
            "graphId": graph,
            "weapon": self.var_weapon.get(),
            "friendly": bool(self.var_friendly.get()),
            "guardGenerator": bool(self.var_guard.get()),
        }
        return json.dumps(obj, indent="\t")

    def new_enemy(self):
        if not self.folder:
            messagebox.showinfo("New Enemy", "Open the AIFiles folder first.")
            return
        name = simpledialog.askstring("New Enemy", "Enemy file name (without .json):", parent=self)
        if not name:
            return
        name = "".join(c for c in name if c.isalnum() or c in "_- ").strip()
        if not name:
            return
        target_dir = self._guess_target_dir()
        path = os.path.join(target_dir, name + ".json")
        if os.path.exists(path):
            messagebox.showerror("New Enemy", "File already exists:\n%s" % path)
            return
        obj = {"aiCount": 1, "aiType": "", "model": "", "graphId": 1,
               "weapon": "", "friendly": False, "guardGenerator": False}
        try:
            os.makedirs(target_dir, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(obj, f, indent="\t")
        except OSError as e:
            messagebox.showerror("New Enemy", "Cannot create file:\n%s" % e)
            return
        self.open_folder(self.folder)
        # select it
        for item in self._walk_tree():
            if self.tree.item(item, "values") and self.tree.item(item, "values")[0] == path:
                self.tree.selection_set(item)
                break

    def _guess_target_dir(self):
        # prefer an 'enemies' subfolder of the first level folder
        for item in self._walk_tree():
            vals = self.tree.item(item, "values")
            if vals and vals[0].endswith("enemies"):
                return vals[0]
        return self.folder

    def _walk_tree(self, node=""):
        for c in self.tree.get_children(node):
            yield c
            yield from self._walk_tree(c)

    def delete_enemy(self):
        if not self.current_path:
            return
        if not messagebox.askyesno("Delete", "Delete file?\n%s" % self.current_path):
            return
        try:
            os.remove(self.current_path)
        except OSError as e:
            messagebox.showerror("Delete", e)
            return
        self.current_path = None
        self.open_folder(self.folder)

    def save(self):
        if self.loading:
            return
        if not self.current_path:
            messagebox.showinfo("Save", "No enemy file selected.")
            return
        try:
            payload = self.build_json()
        except ValueError as e:
            messagebox.showerror("Invalid AI data", str(e))
            return
        try:
            with open(self.current_path, "w", encoding="utf-8") as f:
                f.write(payload)
        except OSError as e:
            messagebox.showerror("Save", e)
            return
        self._sync_preview()
        self.app.set_status("Saved %s" % os.path.basename(self.current_path))
