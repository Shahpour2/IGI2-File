"""Inline find / replace bar and the Go To Line dialog.

Behaviour mirrors the original editor: Enter finds next, Shift+Enter finds
previous, Escape closes the bar, and the match count updates while typing.
"""

import tkinter as tk
from tkinter import ttk


class FindReplaceBar(ttk.Frame):
    def __init__(self, master, editor, theme_manager):
        super().__init__(master)
        self.editor = editor
        self.theme_manager = theme_manager
        self.replace_visible = False
        self.last_hit = None

        self.columnconfigure(1, weight=1)
        # row 0: find
        ttk.Label(self, text="Find:").grid(row=0, column=0, padx=(6, 4), pady=4)
        self.find_var = tk.StringVar()
        self.find_var.trace_add("write", lambda *_: self.find_first())
        self.find_entry = ttk.Entry(self, textvariable=self.find_var)
        self.find_entry.grid(row=0, column=1, sticky="ew", padx=2, pady=4)
        self.count_label = ttk.Label(self, text="")
        self.count_label.grid(row=0, column=2, padx=6)
        self.prev_btn = ttk.Button(self, text="Prev", width=6,
                                   command=self.find_prev)
        self.prev_btn.grid(row=0, column=3, padx=2)
        self.next_btn = ttk.Button(self, text="Next", width=6,
                                   command=self.find_next)
        self.next_btn.grid(row=0, column=4, padx=2)
        self.close_btn = ttk.Button(self, text="x", width=3,
                                    command=self.hide)
        self.close_btn.grid(row=0, column=5, padx=(2, 6))
        # row 1: replace
        self.replace_row = ttk.Frame(self)
        self.replace_row.grid(row=1, column=0, columnspan=6, sticky="ew")
        self.replace_row.columnconfigure(1, weight=1)
        ttk.Label(self.replace_row, text="Replace:").grid(row=0, column=0,
                                                          padx=(6, 4), pady=4)
        self.replace_var = tk.StringVar()
        self.replace_entry = ttk.Entry(self.replace_row,
                                       textvariable=self.replace_var)
        self.replace_entry.grid(row=0, column=1, sticky="ew", padx=2, pady=4)
        ttk.Button(self.replace_row, text="Replace", width=9,
                   command=self.replace_one).grid(row=0, column=2, padx=2)
        ttk.Button(self.replace_row, text="Replace All", width=11,
                   command=self.replace_all).grid(row=0, column=3, padx=(2, 6))
        self.replace_row.grid_remove()

        self.find_entry.bind("<Return>", self._on_find_return)
        self.find_entry.bind("<Shift-Return>", self._on_find_shift_return)
        self.find_entry.bind("<Escape>", lambda e: self.hide())
        self.replace_entry.bind("<Return>", lambda e: self.replace_one())
        self.replace_entry.bind("<Escape>", lambda e: self.hide())
        self.grid_remove()          # hidden until Ctrl+F / Ctrl+H

    # ------------------------------------------------------------ visibility
    def show(self, replace=False):
        self.replace_visible = replace
        if replace:
            self.replace_row.grid()
        else:
            self.replace_row.grid_remove()
        self.grid()
        self.find_entry.focus_set()
        self.find_entry.select_range(0, "end")

    def hide(self):
        self.grid_remove()
        self.editor.text.focus_set()
        self.editor.text.tag_remove("find_hit", "1.0", "end")

    # ------------------------------------------------------------ searching
    def _apply_find_tag(self, index, length):
        text = self.editor.text
        text.tag_remove("find_hit", "1.0", "end")
        text.tag_add("find_hit", index, "%s+%dc" % (index, length))
        text.tag_raise("find_hit")
        text.mark_set("insert", "%s+%dc" % (index, length))
        text.see(index)

    def count_matches(self):
        needle = self.find_var.get()
        if not needle:
            return 0
        return len(self.editor.text.search(
            needle, "1.0", "end", count=None, nocase=True,
            overlaps=False).splitlines()) if False else self._count_all(needle)

    def _count_all(self, needle):
        text = self.editor.text
        count = 0
        pos = "1.0"
        while True:
            pos = text.search(needle, pos, "end", nocase=True)
            if not pos:
                break
            count += 1
            pos = "%s+%dc" % (pos, len(needle))
        return count

    def find_first(self):
        self.last_hit = None
        self.update_count()
        self.find_next()

    def find_next(self):
        needle = self.find_var.get()
        if not needle:
            return
        text = self.editor.text
        start = text.index("insert")
        pos = text.search(needle, "%s+1c" % start, "end", nocase=True)
        if not pos:
            pos = text.search(needle, "1.0", "end", nocase=True)
        if pos:
            self._apply_find_tag(pos, len(needle))
        self.update_count()

    def find_prev(self):
        needle = self.find_var.get()
        if not needle:
            return
        text = self.editor.text
        start = text.index("insert")
        # search backwards by scanning all matches
        matches = []
        pos = "1.0"
        while True:
            pos = text.search(needle, pos, "end", nocase=True)
            if not pos:
                break
            matches.append(pos)
            pos = "%s+%dc" % (pos, len(needle))
        before = [m for m in matches
                  if text.compare(m, "<", "insert")]
        if before:
            self._apply_find_tag(before[-1], len(needle))
        elif matches:
            self._apply_find_tag(matches[-1], len(needle))

    def _on_find_return(self, event):
        self.find_next()
        return "break"

    def _on_find_shift_return(self, event):
        self.find_prev()
        return "break"

    def update_count(self):
        needle = self.find_var.get()
        if not needle:
            self.count_label.configure(text="")
            return
        self.count_label.configure(text="%d matches" % self._count_all(needle))

    # ------------------------------------------------------------ replacing
    def replace_one(self):
        needle = self.find_var.get()
        if not needle:
            return
        text = self.editor.text
        pos = text.search(needle, "insert", "end", nocase=True)
        if not pos:
            pos = text.search(needle, "1.0", "end", nocase=True)
        if not pos:
            return
        text.replace(pos, "%s+%dc" % (pos, len(needle)), self.replace_var.get())
        text.mark_set("insert", pos)
        self.find_next()

    def replace_all(self):
        needle = self.find_var.get()
        if not needle:
            return
        text = self.editor.text
        replaced = 0
        pos = "1.0"
        while True:
            pos = text.search(needle, pos, "end", nocase=True)
            if not pos:
                break
            text.replace(pos, "%s+%dc" % (pos, len(needle)),
                         self.replace_var.get())
            pos = "%s+%dc" % (pos, len(self.replace_var.get()))
            replaced += 1
        return replaced


class GotoDialog(tk.Toplevel):
    def __init__(self, app, editor):
        super().__init__(app)
        self.editor = editor
        self.title("Go To Line")
        self.resizable(False, False)
        self.transient(app)
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Line number:").grid(row=0, column=0, padx=4)
        self.entry = ttk.Entry(frame, width=10)
        self.entry.grid(row=0, column=1, padx=4)
        self.entry.insert(0, editor.text.index("insert").split(".")[0])
        self.entry.select_range(0, "end")
        ttk.Button(frame, text="Go", command=self.go).grid(row=0, column=2, padx=4)
        self.entry.bind("<Return>", lambda e: self.go())
        self.entry.bind("<Escape>", lambda e: self.destroy())
        self.entry.focus_set()

    def go(self):
        try:
            line = int(self.entry.get())
        except ValueError:
            self.destroy()
            return
        end_line = int(self.editor.text.index("end-1c").split(".")[0])
        line = max(1, min(line, end_line))
        self.editor.text.mark_set("insert", "%d.0" % line)
        self.editor.text.see("insert")
        self.editor.text.focus_set()
        self.editor._highlight_current_line()
        self.destroy()
