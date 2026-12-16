"""Editor widgets: syntax-highlighted QSC text editor with line numbers."""

import tkinter as tk
from tkinter import ttk

from . import theme
from .qsc import tokenize, QscError

HIGHLIGHT_CHUNK = 120000          # max chars fully highlighted per pass


class FindBar(tk.Frame):
    """Small find row placed above the editor."""

    def __init__(self, master, get_editor, **kw):
        super().__init__(master, bg=theme.BG_PANEL, **kw)
        self.get_editor = get_editor
        ttk.Label(self, text="Find:").pack(side="left", padx=(4, 2))
        self.var = tk.StringVar()
        ent = ttk.Entry(self, textvariable=self.var, width=32)
        ent.pack(side="left", padx=2, pady=3)
        ent.bind("<Return>", lambda e: self.find_next())
        ent.bind("<Escape>", lambda e: self.hide())
        ttk.Button(self, text="Next", width=6, command=self.find_next).pack(side="left", padx=2)
        ttk.Button(self, text="All", width=6, command=self.find_all).pack(side="left", padx=2)
        ttk.Button(self, text="X", width=4, command=self.hide).pack(side="left", padx=(2, 4))
        self.count_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.count_var, style="Dim.TLabel").pack(side="left")
        self.visible = False

    def show(self):
        self.visible = True
        self.pack(fill="x", before=self.master.winfo_children()[0])
        for w in self.winfo_children():
            if isinstance(w, ttk.Entry):
                w.focus_set()
                w.select_range(0, "end")

    def hide(self):
        self.visible = False
        self.pack_forget()
        ed = self.get_editor()
        if ed:
            ed.tag_remove("find", "1.0", "end")
            ed.tag_remove("find_cur", "1.0", "end")

    def find_all(self):
        ed = self.get_editor()
        if not ed:
            return
        needle = self.var.get()
        ed.tag_remove("find", "1.0", "end")
        ed.tag_remove("find_cur", "1.0", "end")
        if not needle:
            self.count_var.set("")
            return
        count = 0
        start = "1.0"
        while True:
            pos = ed.search(needle, start, stopindex="end", nocase=True)
            if not pos:
                break
            end = "%s+%dc" % (pos, len(needle))
            ed.tag_add("find", pos, end)
            start = end
            count += 1
        self.count_var.set("%d match(es)" % count)

    def find_next(self):
        ed = self.get_editor()
        if not ed:
            return
        needle = self.var.get()
        if not needle:
            return
        ed.tag_remove("find_cur", "1.0", "end")
        start = ed.index("insert")
        pos = ed.search(needle, start, stopindex="end", nocase=True) or \
            ed.search(needle, "1.0", stopindex="end", nocase=True)
        if pos:
            end = "%s+%dc" % (pos, len(needle))
            ed.tag_remove("find", "1.0", "end")
            ed.tag_add("find", "1.0", "end")
            ed.tag_add("find_cur", pos, end)
            ed.mark_set("insert", pos)
            ed.see(pos)
            self.count_var.set("")


class QscText(tk.Frame):
    """Text editor with line numbers, current-line highlight and QSC
    syntax highlighting. Works for plain text files too (highlight=False).
    """

    def __init__(self, master, highlight=True, on_change=None, **kw):
        super().__init__(master, bg=theme.BG_EDITOR, bd=0, highlightthickness=0)
        self.highlight_enabled = highlight
        self.on_change = on_change
        self._highlight_job = None

        self.text = tk.Text(
            self, wrap="none", bd=0, padx=6, pady=4,
            bg=theme.BG_EDITOR, fg=theme.FG, insertbackground=theme.FG,
            selectbackground=theme.SEL_BG, selectforeground=theme.FG_BRIGHT,
            relief="flat", undo=True, font=("Consolas", 10) if self._has_consolas() else ("Courier New", 10),
            tabs="16", blockcursor=False)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=self.vsb.set, xscrollcommand=self.hsb.set)

        self.linenum = tk.Canvas(self, width=46, bg=theme.BG_PANEL,
                                 highlightthickness=0, bd=0)
        self.linenum.bind("<MouseWheel>", lambda e: self.text.yview_scroll(-e.delta // 120, "units"))

        self.linenum.pack(side="left", fill="y")
        self.vsb.pack(side="right", fill="y")
        self.hsb.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)

        # tags
        self.text.tag_configure("kw", foreground=theme.C_KEYWORD)
        self.text.tag_configure("ctrl", foreground=theme.C_CONTROL)
        self.text.tag_configure("str", foreground=theme.C_STRING)
        self.text.tag_configure("num", foreground=theme.C_NUMBER)
        self.text.tag_configure("com", foreground=theme.C_COMMENT)
        self.text.tag_configure("fn", foreground=theme.C_FUNC)
        self.text.tag_configure("curl", background="#2a2d2e")
        self.text.tag_configure("find", background="#5a3d2e")
        self.text.tag_configure("find_cur", background="#8a5a3e")
        self.text.tag_configure("errline", background="#4b2f2f")

        self.text.bind("<KeyRelease>", self._on_key)
        self.text.bind("<MouseWheel>", lambda e: self.after(1, self._redraw_linenums))
        self.text.bind("<Button-1>", lambda e: self.after(1, self._redraw_linenums))
        self.text.bind("<Configure>", lambda e: self.after(1, self._redraw_linenums))
        self.vsb.configure(command=lambda *a: (self.text.yview(*a), self._redraw_linenums()))

        self.keywords = set()
        self._dirty = False

    def _has_consolas(self):
        try:
            import tkinter.font as tkfont
            return "Consolas" in tkfont.families(self)
        except Exception:
            return False

    # ---- public API mirroring tk.Text essentials
    def get(self, start="1.0", end="end-1c"):
        return self.text.get(start, end)

    def set_text(self, content):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.edit_reset()
        self._dirty = False
        self.schedule_highlight()
        self._redraw_linenums()

    def is_dirty(self):
        return self._dirty

    def set_dirty(self, v):
        self._dirty = v
        if self.on_change:
            self.on_change()

    def index(self, i):
        return self.text.index(i)

    def see(self, i):
        self.text.see(i)

    def mark_set(self, *a):
        self.text.mark_set(*a)

    def cursor_pos(self):
        return self.text.index("insert")

    def goto_line(self, line):
        self.text.mark_set("insert", "%d.0" % line)
        self.text.see("insert")
        self.text.focus_set()

    def mark_error_line(self, line):
        self.text.tag_remove("errline", "1.0", "end")
        if line and line > 0:
            self.text.tag_add("errline", "%d.0" % line, "%d.end" % line)
            self.text.see("%d.0" % line)

    # ---- events
    def _on_key(self, event):
        self._dirty = True
        if self.on_change:
            self.on_change()
        self.schedule_highlight()
        self.after(1, self._redraw_linenums)

    # ---- highlighting
    def set_keywords(self, kw):
        self.keywords = set(kw)
        self.schedule_highlight()

    def schedule_highlight(self):
        if self._highlight_job:
            self.after_cancel(self._highlight_job)
        self._highlight_job = self.after(160, self._do_highlight)

    def _do_highlight(self):
        self._highlight_job = None
        if not self.highlight_enabled:
            return
        t = self.text
        t.tag_remove("kw", "1.0", "end")
        t.tag_remove("ctrl", "1.0", "end")
        t.tag_remove("str", "1.0", "end")
        t.tag_remove("num", "1.0", "end")
        t.tag_remove("com", "1.0", "end")
        t.tag_remove("fn", "1.0", "end")

        content = t.get("1.0", "end-1c")
        if len(content) > HIGHLIGHT_CHUNK:
            content = content[:HIGHLIGHT_CHUNK]
        try:
            toks = tokenize(content)
        except QscError:
            toks = []
        kw, ctrl = self.keywords, {"if", "else", "while", "for", "return",
                                   "break", "continue"}
        last_line = None
        for tok in toks:
            start = "%d.%d" % (tok.line, tok.col - 1)
            end = "%d.%d" % (tok.line, tok.col - 1 + len(str(tok.value)))
            if tok.type == "STRING":
                t.tag_add("str", start, end)
            elif tok.type == "INT" or tok.type == "FLOAT":
                t.tag_add("num", start, end)
            elif tok.type == "ID":
                v = tok.value
                if v in ctrl:
                    t.tag_add("ctrl", start, end)
                elif v in kw:
                    t.tag_add("kw", start, end)
                else:
                    # look ahead for '(' -> function name color
                    nxt = content.find("(", tok.col - 1 + len(v))
                    if nxt != -1 and content[tok.col - 1 + len(v):nxt].strip() == "":
                        t.tag_add("fn", start, end)
            last_line = tok.line
        # comments: line-based fallback (tokenize drops them)
        self._color_comments(len(content))
        self._redraw_linenums()

    def _color_comments(self, limit):
        t = self.text
        i = "1.0"
        while True:
            i = t.search("//", i, stopindex="end")
            if not i:
                break
            line_end = t.index("%s lineend" % i)
            t.tag_add("com", i, line_end)
            i = "%s+1c" % line_end

    # ---- line numbers
    def _redraw_linenums(self):
        t = self.text
        self.linenum.delete("all")
        first = int(t.index("@0,0").split(".")[0])
        dline = int(t.dlineinfo("@0,0")[1]) if t.dlineinfo("@0,0") else 0
        h = int(t.dlineinfo("@0,0")[3]) if t.dlineinfo("@0,0") else 16
        last = int(t.index("@0,%d" % self.winfo_height()).split(".")[0]) + 1
        cur = int(t.index("insert").split(".")[0])
        n = int(t.index("end-1c").split(".")[0])
        width = max(3, len(str(n)) + 1)
        self.linenum.configure(width=max(46, width * 9))
        y = dline
        for ln in range(first, last + 1):
            frac = t.index("%d.0" % ln)
            info = t.dlineinfo("%d.0" % ln)
            if not info:
                break
            y = info[1]
            color = theme.FG_BRIGHT if ln == cur else theme.FG_DIM
            self.linenum.create_text(
                self.linenum.winfo_width() - 8, y + h // 2,
                text=str(ln), anchor="e", fill=color,
                font=("Consolas", 9))
