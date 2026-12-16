"""QSC syntax highlighting for the Tk text widget.

Keywords come from the workspace ``keywords.txt`` (the same file the original
editor feeds Scintilla). Everything else is classified by one compiled
scanner: comments, strings, numbers, model ids, function names and plain
identifiers. Highlighting runs over the whole document on an idle callback,
debounced while typing.

Indices are built from a line offset table (``line.col`` style). Character
offset indices (``1.0+Nc``) would make Tk scan the document for every tag,
which turns into O(n^2) on the bigger level scripts.
"""

import bisect
import re
import tkinter as tk

MODEL_ID_RE = re.compile(r"\b\d{3}_\d{2}_\d\b")

_TOKEN_RE = re.compile(r"""
    (?P<comment>//[^\n]*|/\*(?:.|\n)*?\*/)
  | (?P<string>"(?:[^"\\\n]|\\.)*"?)
  | (?P<number>\b0[xX][0-9a-fA-F]+\b|\b\d+\.\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?\b|\b\d+\b)
  | (?P<model>\b\d{3}_\d{2}_\d\b)
  | (?P<name>[A-Za-z_][A-Za-z_0-9.]*)
""", re.X)

TAG_ORDER = ("comment", "string", "number", "model", "keyword", "constant",
             "function", "bracket")


class SyntaxHighlighter:
    def __init__(self, editor, keywords):
        self.editor = editor          # QSCCodeEditor
        self.text = editor.text
        self.keywords = set(keywords)
        self.constants = set()
        self.guides_enabled = True
        self._job = None
        self._enabled = True

    # ---------------------------------------------------------------- setup
    def set_keywords(self, keywords):
        self.keywords = set(keywords)
        self.constants = {k for k in self.keywords
                          if k.isupper() and "(" not in k and ";" not in k}

    def configure_tags(self, theme):
        t = self.text
        palette = {
            "keyword": (theme["keyword"], {}),
            "constant": (theme["constant"], {}),
            "function": (theme["function"], {}),
            "string": (theme["string"], {}),
            "number": (theme["number"], {}),
            "comment": (theme["comment"], {}),
            "model": (theme["model_id"], {}),
            "bracket": (theme["bracket"], {}),
        }
        for tag, (color, _opts) in palette.items():
            t.tag_configure(tag, foreground=color)
        t.tag_configure("_whitespace_dot", foreground=theme["whitespace_dot"])
        # indent guides: a fine stipple over the leading whitespace
        t.tag_configure("_indent_guide",
                        background=theme["guides"], bgstipple="gray25")

    def set_indent_guides(self, enabled):
        self.guides_enabled = enabled
        if enabled:
            self.schedule(0)
        else:
            self.text.tag_remove("_indent_guide", "1.0", "end")

    def apply_indent_guides(self, source, at):
        """Stipple the leading whitespace of every indented line."""
        text = self.text
        text.tag_remove("_indent_guide", "1.0", "end")
        if not getattr(self, "guides_enabled", True):
            return
        for match in re.finditer(r"(?m)^[ \t]+", source):
            text.tag_add("_indent_guide", at(match.start()), at(match.end()))

    # ---------------------------------------------------------------- drive
    def schedule(self, delay=120):
        """Rehighlight soon; collapses bursts while typing."""
        if not self._enabled:
            return
        if self._job is not None:
            self.editor.after_cancel(self._job)
        self._job = self.editor.after(delay, self.highlight_all)

    def highlight_all(self):
        self._job = None
        text = self.text
        source = text.get("1.0", "end-1c")
        for tag in TAG_ORDER:
            text.tag_remove(tag, "1.0", "end")

        # fast line.col index lookup
        line_starts = [0]
        for match in re.finditer("\n", source):
            line_starts.append(match.end())

        def at(pos):
            line = bisect.bisect_right(line_starts, pos)
            return "%d.%d" % (line, pos - line_starts[line - 1])

        for match in _TOKEN_RE.finditer(source):
            kind = match.lastgroup
            start = at(match.start())
            end = at(match.end())
            if kind == "comment":
                text.tag_add("comment", start, end)
            elif kind == "string":
                text.tag_add("string", start, end)
            elif kind == "number":
                text.tag_add("number", start, end)
            elif kind == "model":
                text.tag_add("model", start, end)
            elif kind == "name":
                word = match.group()
                if word in self.keywords or word in self.constants:
                    text.tag_add("keyword" if word in self.keywords else "constant",
                                 start, end)
                elif self._is_function_name(source, match.end()):
                    text.tag_add("function", start, end)

        self.apply_indent_guides(source, at)

    @staticmethod
    def _is_function_name(source, end):
        """A name directly followed by '(' reads as a call."""
        i = end
        while i < len(source) and source[i] in " \t":
            i += 1
        return i < len(source) and source[i] == "("
