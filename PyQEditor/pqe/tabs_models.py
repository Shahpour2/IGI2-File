"""Models Browser tab: searchable list of IGI 2 models (IGIModels.json)."""

import json
import os
import tkinter as tk
from tkinter import ttk

from . import theme


class ModelsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.rows = []

        bar = tk.Frame(self, bg=theme.BG_PANEL)
        bar.pack(fill="x")
        ttk.Label(bar, text="Search:", style="Dim.TLabel").pack(side="left", padx=(6, 2), pady=6)
        self.var_search = tk.StringVar()
        ent = ttk.Entry(bar, textvariable=self.var_search, width=40)
        ent.pack(side="left", padx=2, pady=6)
        self.var_search.trace_add("write", lambda *a: self.refresh())
        ttk.Button(bar, text="Copy Model ID", command=self.copy_id).pack(side="left", padx=6)
        self.count_var = tk.StringVar(value="0 models")
        ttk.Label(bar, textvariable=self.count_var, style="Dim.TLabel").pack(side="left", padx=12)

        cols = ("name", "id")
        frame = tk.Frame(self, bg=theme.BG_PANEL)
        frame.pack(fill="both", expand=True)
        self.tv = ttk.Treeview(frame, columns=cols, show="headings")
        self.tv.heading("name", text="Model Name")
        self.tv.heading("id", text="Model ID")
        self.tv.column("name", width=380)
        self.tv.column("id", width=140, anchor="center")
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.tv.bind("<Double-1>", lambda e: self.copy_id())

        hint = ttk.Label(self, text="Double-click a row (or press the button) to copy the Model ID to the clipboard.",
                         style="Dim.TLabel")
        hint.pack(anchor="w", padx=8, pady=(0, 6))

    def load_models(self, path):
        """path = IGIModels.json"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            self.app.set_status("Cannot load IGIModels.json: %s" % e)
            return
        self.rows = [(m.get("ModelName", "?"), m.get("ModelId", "?")) for m in data]
        self.refresh()

    def refresh(self):
        q = self.var_search.get().lower().strip()
        self.tv.delete(*self.tv.get_children())
        n = 0
        for name, mid in self.rows:
            if q and q not in name.lower() and q not in mid.lower():
                continue
            tag = "even" if n % 2 else ""
            self.tv.insert("", "end", values=(name, mid), tags=(tag,))
            n += 1
            if n > 5000:
                break
        self.tv.tag_configure("even", background=theme.BG_EVEN)
        self.count_var.set("%d models%s" % (n, " (limited to 5000 shown)" if n > 5000 else ""))

    def copy_id(self):
        sel = self.tv.selection()
        if not sel:
            return
        mid = self.tv.item(sel[0], "values")[1]
        self.clipboard_clear()
        self.clipboard_append(mid)
        self.app.set_status("Copied Model ID: %s" % mid)
