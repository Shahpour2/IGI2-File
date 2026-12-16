"""The code editor widget: Tk Text plus a multi-purpose gutter.

The gutter canvas draws three columns: code folding boxes, bookmarks and line
numbers. Folding hides brace balanced block ranges with an elide tag, exactly
like Scintilla's folder does for C style code. Bookmarks toggle on margin
click and survive scrolling.
"""

import re
import tkinter as tk
from tkinter import ttk

from .highlight import SyntaxHighlighter

MODEL_ID_RE = re.compile(r"\b\d{3}_\d{2}_\d\b")

GUTTER_BOOKMARK_W = 16
GUTTER_FOLD_W = 16


class QSCCodeEditor(ttk.Frame):
    """Single document code editor with gutter, folding and bookmarks."""

    def __init__(self, master, theme_manager, on_change=None, on_status=None,
                 on_model_dclick=None, **kw):
        super().__init__(master, **kw)
        self.theme_manager = theme_manager
        self.on_change = on_change            # called with dirty=True after edits
        self.on_status = on_status            # called with (line, col) after moves
        self.on_model_dclick = on_model_dclick  # called with the model id text

        self.dirty = False
        self.file_path = None
        self.file_kind = None                 # "qsc" | "qvm" | "text"
        self.qvm_version_text = ""            # "v0_85" when opened from a QVM
        self.bookmarks = set()
        self._fold_regions = {}               # start index -> (end index, tag)
        self._whitespace_backup = None
        self._programmatic = False
        self._gutter_job = None
        self._last_click_index = None

        # -------------------------------------------------- widgets
        self.gutter = tk.Canvas(self, width=GUTTER_BOOKMARK_W + GUTTER_FOLD_W + 46,
                                highlightthickness=0, bd=0, takefocus=0)
        self.text = tk.Text(self, wrap="none", undo=True, maxundo=-1,
                            autoseparators=True, insertwidth=2, spacing1=1,
                            spacing3=2, tabs="16", blockcursor=False)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=self._on_yscroll,
                            xscrollcommand=self.hsb.set)

        self.gutter.grid(row=0, column=0, rowspan=2, sticky="ns")
        self.text.grid(row=0, column=1, sticky="nsew")
        self.vsb.grid(row=0, column=2, sticky="ns")
        self.hsb.grid(row=1, column=1, sticky="ew")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self.highlighter = SyntaxHighlighter(self, [])
        self._bind_events()
        self.gutter.bind("<Button-1>", self._gutter_click)

    # ================================================================ theme
    def apply_theme(self, theme):
        t = self.text
        t.configure(background=theme["editor_bg"], foreground=theme["editor_fg"],
                    insertbackground=theme["caret"],
                    selectbackground=theme["selection_bg"],
                    selectforeground=theme["selection_fg"])
        t.tag_configure("current_line", background=theme["current_line"])
        t.tag_configure("bracket_match", background=theme["bracket"],
                        foreground=theme["editor_bg"])
        t.tag_configure("_fold_hidden", elide=True)
        self.gutter.configure(background=theme["gutter_bg"],
                              highlightbackground=theme["gutter_bg"])
        self.highlighter.configure_tags(theme)
        self.refresh_gutter()

    def font_size(self):
        return int(self.theme_manager.editor_font["size"])

    # ================================================================ events
    def _bind_events(self):
        t = self.text
        t.bind("<<Modified>>", self._on_modified, add=True)
        t.bind("<KeyRelease>", self._on_key_release, add=True)
        t.bind("<ButtonRelease-1>", self._on_click, add=True)
        t.bind("<Double-Button-1>", self._on_double_click, add=True)
        t.bind("<Return>", self._on_return, add=True)
        t.bind("<Tab>", self._on_tab, add=True)
        t.bind("<<Selection>>", lambda e: self._match_bracket(), add=True)
        t.bind("<Configure>", lambda e: self.refresh_gutter(), add=True)
        self.text.bind("<MouseWheel>", lambda e: self.after(10, self.refresh_gutter),
                       add=True)

    def _on_yscroll(self, first, last):
        self.vsb.set(first, last)
        self.refresh_gutter()

    def _on_modified(self, event):
        # Tk fires Modified for tag edits too; reset the flag immediately
        flag = self.text.edit_modified()
        if flag and not self._programmatic:
            self.dirty = True
            if self.on_change:
                self.on_change()
            self.highlighter.schedule()
            self._schedule_gutter()

    def _on_key_release(self, event):
        self._update_status()
        if event.keysym in ("Up", "Down", "Left", "Right", "Home", "End",
                            "Prior", "Next"):
            self.refresh_gutter()
            self._highlight_current_line()

    def _on_click(self, event):
        self._highlight_current_line()
        self._update_status()

    def _gutter_click(self, event):
        """Route clicks that landed on the gutter canvas columns."""
        x = event.x
        if x < GUTTER_BOOKMARK_W:
            self._toggle_bookmark_at(event)
        elif x < GUTTER_BOOKMARK_W + GUTTER_FOLD_W:
            self._toggle_fold_at(event)
        return "break"

    def _on_double_click(self, event):
        index = self.text.index("@%d,%d" % (event.x, event.y))
        if self.on_model_dclick:
            token = self._token_at(index)
            if token and MODEL_ID_RE.fullmatch(token):
                self.on_model_dclick(token)

    def _token_at(self, index):
        line_start = self.text.index("%s linestart" % index)
        line_end = self.text.index("%s lineend" % index)
        line = self.text.get(line_start, line_end)
        col = int(index.split(".")[1])
        for match in MODEL_ID_RE.finditer(line):
            if match.start() <= col <= match.end():
                return match.group()
        # not on a model id: return the word under the cursor anyway
        return self.text.get("insert wordstart", "insert wordend").strip()

    # ================================================================ gutter
    def _schedule_gutter(self):
        if self._gutter_job is not None:
            self.after_cancel(self._gutter_job)
        self._gutter_job = self.after(150, self.refresh_gutter)

    def refresh_gutter(self):
        canvas = self.gutter
        theme = self.theme_manager.theme
        canvas.delete("all")
        top_index = self.text.index("@0,0")
        if self.text.dlineinfo(top_index) is None:
            return
        first_line = int(top_index.split(".")[0])

        # one pass: brace depth per line and where each opened block closes
        end_line = int(self.text.index("end-1c").split(".")[0])
        depths = [0] * (end_line + 2)          # depth BEFORE each line
        closes = {}                             # opener line -> closing line
        stack = []
        for line in range(1, end_line + 1):
            depths[line] = len(stack)
            content = _strip_comments_strings(
                self.text.get("%d.0" % line, "%d.0 lineend" % line))
            opens = content.count("{") - content.count("}")
            for _ in range(max(opens, 0) if opens > 0 else 0):
                stack.append(line)
            if opens < 0:
                for _ in range(-opens):
                    if stack:
                        opener = stack.pop()
                        closes[opener] = line
        for opener, closing in stack:
            closes[opener] = end_line + 1

        current_insert = int(self.text.index("insert").split(".")[0])
        font = self.theme_manager.editor_font
        bookmark = theme["bookmark"]
        fold_fg = theme["fold_fg"]
        gutter_fg = theme["gutter_fg"]

        line = first_line
        while True:
            info = self.text.dlineinfo("%d.0" % line)
            if info is None:
                break
            y = info[1] + info[3] / 2.0          # vertical centre of the line

            # bookmark diamond
            if line in self.bookmarks:
                canvas.create_polygon(
                    4, y - 4, 8, y, 4, y + 4, 0, y,
                    fill=bookmark, outline=bookmark)

            # line number
            color = (theme["gutter_current_fg"] if line == current_insert
                     else gutter_fg)
            canvas.create_text(GUTTER_BOOKMARK_W + GUTTER_FOLD_W + 4, y,
                               text=str(line), anchor="w", fill=color,
                               font=font)

            # fold box for lines that open a brace block
            depth_before = depths[line] if line < len(depths) else 0
            closing = closes.get(line)
            content = _strip_comments_strings(
                self.text.get("%d.0" % line, "%d.0 lineend" % line)) if line <= end_line else ""
            opens_here = content.count("{") > content.count("}")
            if opens_here:
                cx = GUTTER_BOOKMARK_W + GUTTER_FOLD_W / 2.0
                s = 5
                hidden = self._is_fold_hidden(line)
                if hidden:
                    canvas.create_rectangle(cx - s, y - s, cx + s, y + s,
                                            outline=fold_fg,
                                            fill=theme["gutter_bg"])
                    canvas.create_line(cx - 3, y, cx + 3, y, fill=fold_fg)
                    canvas.create_line(cx, y - 3, cx, y + 3, fill=fold_fg)
                else:
                    canvas.create_rectangle(cx - s, y - s, cx + s, y + s,
                                            outline=fold_fg,
                                            fill=theme["gutter_bg"])
                    canvas.create_line(cx - 3, y, cx + 3, y, fill=fold_fg)
            line += 1

    # ================================================================ folding
    def _is_fold_hidden(self, line):
        return bool(self.text.tag_ranges("_fold_%d" % line))

    def _toggle_fold_at(self, event):
        y = self.text.index("@%d,%d" % (event.x, event.y))
        line = int(y.split(".")[0])
        self.toggle_fold(line)
        return "break"

    def toggle_fold(self, line):
        tag = "_fold_%d" % line
        existing = self.text.tag_ranges(tag)
        if existing:
            self.text.tag_remove(tag, "1.0", "end")
            return
        end_line = int(self.text.index("end-1c").split(".")[0])
        stack = []
        closes = {}
        for current in range(1, end_line + 1):
            content = _strip_comments_strings(
                self.text.get("%d.0" % current, "%d.0 lineend" % current))
            opens = content.count("{") - content.count("}")
            for _ in range(max(opens, 0)):
                stack.append(current)
            for _ in range(max(-opens, 0)):
                if stack:
                    closes[stack.pop()] = current
        region_end = closes.get(line)
        if not region_end or region_end <= line + 1:
            return
        start = "%d.end" % line
        end = "%d.0" % region_end
        self.text.tag_add(tag, start, end)
        self.text.tag_lower(tag)
        self.refresh_gutter()

    def collapse_all(self):
        """Fold every brace block that starts at the outermost level."""
        self.expand_all()
        end_line = int(self.text.index("end-1c").split(".")[0])
        depth = 0
        top_openers = []
        for line in range(1, end_line + 1):
            content = _strip_comments_strings(
                self.text.get("%d.0" % line, "%d.0 lineend" % line))
            opens = content.count("{") - content.count("}")
            if opens > 0 and depth == 0:
                top_openers.append(line)
            depth += opens
            if depth < 0:
                depth = 0
        for line in top_openers:
            self.toggle_fold(line)

    def expand_all(self):
        for tag in list(self.text.tag_names()):
            if tag.startswith("_fold_"):
                self.text.tag_remove(tag, "1.0", "end")
        self.refresh_gutter()

    # ================================================================ bookmarks
    def _toggle_bookmark_at(self, event):
        y = self.text.index("@%d,%d" % (event.x, event.y))
        line = int(y.split(".")[0])
        if line in self.bookmarks:
            self.bookmarks.discard(line)
        else:
            self.bookmarks.add(line)
        self.refresh_gutter()
        return "break"

    # ================================================================ editing
    def _on_return(self, event):
        if not self.app_setting_autoindent():
            return None
        insert = self.text.index("insert")
        line_start = self.text.index("insert linestart")
        prefix = self.text.get(line_start, insert)
        indent = prefix[:len(prefix) - len(prefix.lstrip("\t"))]
        prev_char = self.text.get("insert -1c") if insert != line_start else ""
        if prev_char == "{":
            indent += "\t"
        self.text.insert(insert, "\n" + indent)
        self.text.see("insert")
        return "break"

    def app_setting_autoindent(self):
        return getattr(self, "_auto_indent", True)

    def _on_tab(self, event):
        if self.text.tag_ranges("sel"):
            self.indent_selection()
            return "break"
        self.text.insert("insert", "\t")
        return "break"

    def indent_selection(self):
        try:
            first, last = self.text.index("sel.first"), self.text.index("sel.last")
        except tk.TclError:
            self.text.insert("insert", "\t")
            return
        first_line = int(first.split(".")[0])
        last_line = int(last.split(".")[0])
        for line in range(first_line, last_line + 1):
            self.text.insert("%d.0" % line, "\t")
        self.text.tag_add("sel", "%d.0" % first_line, "%d.end" % last_line)

    def outdent_selection(self):
        try:
            first = self.text.index("sel.first")
            last = self.text.index("sel.last")
        except tk.TclError:
            return
        first_line = int(first.split(".")[0])
        last_line = int(last.split(".")[0])
        for line in range(first_line, last_line + 1):
            if self.text.get("%d.0" % line, "%d.1" % line) == "\t":
                self.text.delete("%d.0" % line, "%d.1" % line)
        self.text.tag_add("sel", "%d.0" % first_line,
                          "%d.end" % max(last_line, first_line))

    # ================================================================ helpers
    def _highlight_current_line(self):
        self.text.tag_remove("current_line", "1.0", "end")
        try:
            self.text.tag_add("current_line", "insert linestart", "insert lineend +1c")
        except tk.TclError:
            pass

    def _match_bracket(self):
        self.text.tag_remove("bracket_match", "1.0", "end")
        char_after = self.text.get("insert", "insert +1c")
        char_before = self.text.get("insert -1c", "insert")
        openers = "([{"
        closers = ")]}"
        if char_after in openers:
            target = char_after
            mate = {"(": ")", "[": "]", "{": "}"}[char_after]
            depth = 0
            index = self.text.index("insert")
            while self.text.compare(index, "<", "end"):
                char = self.text.get(index)
                if char == target:
                    depth += 1
                elif char == mate:
                    depth -= 1
                    if depth == 0:
                        self.text.tag_add("bracket_match", index, "%s+1c" % index)
                        return
                index = self.text.index("%s+1c" % index)
        elif char_before in closers:
            target = char_before
            mate = {")": "(", "]": "[", "}": "{"}[char_before]
            depth = 0
            index = self.text.index("insert -1c")
            while self.text.compare(index, ">=", "1.0"):
                char = self.text.get(index)
                if char == target:
                    depth += 1
                elif char == mate:
                    depth -= 1
                    if depth == 0:
                        self.text.tag_add("bracket_match", index, "%s+1c" % index)
                        return
                index = self.text.index("%s-1c" % index)

    def _update_status(self):
        if self.on_status:
            insert = self.text.index("insert")
            line, col = insert.split(".")
            self.on_status(int(line), int(col) + 1)

    def set_auto_indent(self, enabled):
        self._auto_indent = enabled

    def set_word_wrap(self, enabled):
        self.text.configure(wrap="word" if enabled else "none")

    # ================================================================ file IO
    def get_text(self):
        return self.text.get("1.0", "end-1c")

    def set_text(self, content, reset_undo=True):
        self._programmatic = True
        try:
            self.expand_all()
            self.text.delete("1.0", "end")
            self.text.insert("1.0", content)
            if reset_undo:
                self.text.edit_reset()
                self.text.edit_modified(False)
            self.bookmarks.clear()
            self.dirty = False
        finally:
            self._programmatic = False
        self.highlighter.schedule()
        self._highlight_current_line()
        self._update_status()
        self._schedule_gutter()

    def mark_saved(self, path, kind):
        self.file_path = path
        self.file_kind = kind
        self.dirty = False
        self._programmatic = True
        try:
            self.text.edit_modified(False)
        finally:
            self._programmatic = False

    # ================================================================ whitespace view
    def set_whitespace_visible(self, enabled):
        """Read only view where spaces and tabs become visible marks."""
        if enabled:
            if self._whitespace_backup is not None:
                return
            self._whitespace_backup = self.get_text()
            shown = (self._whitespace_backup.replace("\t", "\u2192")
                     .replace(" ", "\u00b7"))
            self._programmatic = True
            try:
                self.text.delete("1.0", "end")
                self.text.insert("1.0", shown)
                self.text.configure(state="disabled")
            finally:
                self._programmatic = False
            self.highlighter.schedule()
        else:
            if self._whitespace_backup is None:
                return
            self._programmatic = True
            try:
                self.text.configure(state="normal")
                self.text.delete("1.0", "end")
                self.text.insert("1.0", self._whitespace_backup)
            finally:
                self._programmatic = False
            self._whitespace_backup = None
            self.highlighter.schedule()
        self._schedule_gutter()


def _strip_comments_strings(line):
    """Remove comments and string contents so brace counting is safe."""
    out = []
    i, n = 0, len(line)
    in_string = False
    while i < n:
        ch = line[i]
        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "/" and i + 1 < n and line[i + 1] == "/":
            break
        out.append(ch)
        i += 1
    return "".join(out)
