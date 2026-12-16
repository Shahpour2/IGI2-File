"""The IGI model database (IGIModels.json) and its dialogs.

Model ids look like ``117_01_1``. Double clicking one in the editor opens the
Model Information dialog; unknown ids offer to be added, which appends to the
JSON (and regenerates the plain text list) exactly like the original editor's
"improve it" flow.
"""

import json
import pathlib
import tkinter as tk
import tkinter.messagebox
from tkinter import ttk

import re

MODEL_ID_RE = re.compile(r"\b\d{3}_\d{2}_\d\b")


class ModelsDB:
    def __init__(self, workspace, log=None):
        self.workspace = pathlib.Path(workspace) if workspace else None
        self.log = log
        self.by_id = {}
        self.by_name = {}
        self.path = None
        self.reload()

    def json_path(self):
        return self.workspace / "IGIModels.json" if self.workspace else None

    def reload(self):
        self.by_id.clear()
        self.by_name.clear()
        self.path = self.json_path()
        if not self.path or not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if self.log:
                self.log.error("ReadModels", "cannot parse %s" % self.path)
            return
        for entry in data if isinstance(data, list) else []:
            name = str(entry.get("ModelName", "")).strip()
            model_id = str(entry.get("ModelId", "")).strip()
            if not name or not model_id:
                continue
            self.by_id.setdefault(model_id, []).append(name)
            self.by_name.setdefault(name, set()).add(model_id)

    def find_by_id(self, model_id):
        """Sorted model names for an id, or None when unknown."""
        names = self.by_id.get(model_id)
        return sorted(set(names)) if names else None

    def find_by_name(self, name):
        return sorted(self.by_name.get(name, ()))

    def add(self, model_id, model_name):
        """Append a model to IGIModels.json and rebuild the .txt mirror."""
        if not self.path:
            raise RuntimeError("no workspace: the model database path is unknown")
        entries = []
        if self.path.is_file():
            try:
                entries = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                entries = []
        entries.append({"ModelName": model_name, "ModelId": model_id})
        self.path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        txt = self.path.with_suffix(".txt")
        try:
            with open(txt, "w", encoding="utf-8") as handle:
                for entry in entries:
                    handle.write("%s = %s\n" % (entry["ModelName"], entry["ModelId"]))
        except OSError:
            pass
        self.reload()


class ModelInfoDialog(tk.Toplevel):
    """Model Information dialog: id, resolved names, optional add flow."""

    def __init__(self, app, db, model_id, on_added=None):
        super().__init__(app)
        self.db = db
        self.model_id = model_id
        self.on_added = on_added
        self.title("Model Information")
        self.resizable(False, False)
        self.transient(app)

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Model Id:").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Label(frame, text=model_id).grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(frame, text="Model Name:").grid(row=1, column=0, sticky="w", pady=2)

        names = db.find_by_id(model_id)
        self.status_label = ttk.Label(frame,
                                      text=", ".join(names) if names else
                                      "UNKNOWN_OBJECT", foreground=None)
        self.status_label.grid(row=1, column=1, sticky="w", pady=2)

        button_row = ttk.Frame(frame)
        button_row.grid(row=2, column=0, columnspan=2, pady=(10, 0))
        if names:
            ttk.Label(frame, text="%d known model(s) use this id"
                      % len(names)).grid(row=3, column=0, columnspan=2)
            ttk.Button(button_row, text="Close", command=self.destroy).pack()
        else:
            ttk.Label(frame, text="An unknown object was encountered."
                      ).grid(row=3, column=0, columnspan=2, sticky="w")
            ttk.Label(frame, text="Do you want to improve it? Give it a name:"
                      ).grid(row=4, column=0, columnspan=2, sticky="w")
            self.name_var = tk.StringVar()
            entry_row = ttk.Frame(frame)
            entry_row.grid(row=5, column=0, columnspan=2, sticky="ew")
            ttk.Label(entry_row, text="Model Name:").pack(side="left")
            self.name_entry = ttk.Entry(entry_row, textvariable=self.name_var,
                                        width=28)
            self.name_entry.pack(side="left", padx=6)
            ttk.Button(button_row, text="OK", command=self._add).pack(side="left",
                                                                     padx=4)
            ttk.Button(button_row, text="Cancel",
                       command=self.destroy).pack(side="left")
            self.name_entry.focus_set()
        self.bind("<Return>", lambda e: self._add() if not names else self.destroy())
        self.bind("<Escape>", lambda e: self.destroy())

    def _add(self):
        name = self.name_var.get().strip() if hasattr(self, "name_var") else ""
        if not name:
            return
        try:
            self.db.add(self.model_id, name)
        except (OSError, RuntimeError) as exc:
            tk.messagebox.showerror("Model Input Dialog",
                                    "Could not save the model: %s" % exc,
                                    parent=self)
            return
        if self.on_added:
            self.on_added(self.model_id, name)
        self.destroy()


class RevealModelsDialog(tk.Toplevel):
    """Reveal All Models: every model id in the document with its names."""

    def __init__(self, app, db, document_text):
        super().__init__(app)
        self.title("Reveal All Models")
        self.geometry("560x420")
        self.transient(app)

        found = {}
        for match in MODEL_ID_RE.finditer(document_text):
            model_id = match.group()
            if model_id not in found:
                found[model_id] = db.find_by_id(model_id)

        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        columns = ("id", "names")
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        tree.heading("id", text="Model Id")
        tree.heading("names", text="Model Name(s)")
        tree.column("id", width=140, anchor="center")
        tree.column("names", stretch=True)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        for model_id in sorted(found):
            names = found[model_id]
            tree.insert("", "end", values=(model_id,
                                           ", ".join(names) if names else
                                           "UNKNOWN_OBJECT"))
        footer = ttk.Frame(self, padding=(10, 4))
        footer.pack(fill="x")
        unknown = sum(1 for names in found.values() if not names)
        ttk.Label(footer, text="%d model ids found, %d unknown"
                  % (len(found), unknown)).pack(side="left")
        ttk.Button(footer, text="Close", command=self.destroy).pack(side="right")
