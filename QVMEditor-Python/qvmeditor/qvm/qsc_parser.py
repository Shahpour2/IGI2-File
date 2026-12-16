"""QSC source parser: the small C-like scripting language of Project I.G.I.

The language has expression statements, ``if`` / ``else``, ``while``, calls,
the usual C operators, and four kinds of literal: int, hex, float and string.
Names may contain dots (``CutScene_3103.nTick``) and are treated as one
identifier. Comments are ``//`` and ``/* */``. There are no declarations, no
functions, no ``for``, no ``return``.
"""

import re

from .ast_nodes import Node
from .errors import QSCError

# Operator priorities shared with the pretty printer: larger binds tighter,
# "=" (0) is loosest and right associative.
from .pretty import PRIORITY, RIGHT_ASSOCIATIVE
UNARY_OPS = ("-", "+", "~", "!")
KEYWORDS = ("if", "else", "while")

_TOKEN_RE = re.compile(r"""
    (?P<space>\s+)
  | (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<float>[0-9]+\.[0-9]*(?:[eE][-+]?[0-9]+)?|\.[0-9]+(?:[eE][-+]?[0-9]+)?|[0-9]+[eE][-+]?[0-9]+)
  | (?P<hex>0[xX][0-9a-fA-F]+)
  | (?P<int>[0-9]+)
  | (?P<name>[A-Za-z_][A-Za-z_0-9.]*)
  | (?P<string>"(?:[^"\\]|\\.)*")
  | (?P<op><<|>>|<=|>=|==|!=|&&|\|\||[-+*/&|^<>=~!])
  | (?P<punct>[(){},;])
""", re.X | re.S)


def _unescape(raw):
    out = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            out.append("\n" if nxt == "n" else "\t" if nxt == "t" else nxt)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def tokenize(text):
    """Source text -> list of (kind, value, line) tokens."""
    tokens = []
    pos, line, length = 0, 1, len(text)
    while pos < length:
        match = _TOKEN_RE.match(text, pos)
        if match is None:
            raise QSCError("cannot read %r" % text[pos:pos + 20], line)
        kind = match.lastgroup
        value = match.group()
        line += value.count("\n")
        pos = match.end()
        if kind in ("space", "comment"):
            continue
        if kind == "string":
            value = _unescape(value[1:-1])
        elif kind == "name" and value in KEYWORDS:
            kind = value
        tokens.append((kind, value, line))
    tokens.append(("end", "", line))
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    def peek(self, ahead=0):
        return self.tokens[min(self.index + ahead, len(self.tokens) - 1)]

    def advance(self):
        token = self.tokens[self.index]
        self.index += 1
        return token

    def accept(self, value):
        kind, got, _ = self.peek()
        if got == value or kind == value:
            self.advance()
            return True
        return False

    def expect(self, value):
        kind, got, line = self.peek()
        if got != value and kind != value:
            raise QSCError("expected %r, found %r" % (value, got or kind), line)
        return self.advance()

    # ------------------------------------------------------ statements
    def program(self):
        statements = []
        while self.peek()[0] != "end":
            st = self.statement()
            if st is not None:
                statements.append(st)
        return Node("block", kids=statements)

    def statement(self):
        kind, value, line = self.peek()
        if value == ";":                              # stray semicolon
            self.advance()
            return None
        if value == "{":
            return self.block()
        if kind == "if":
            return self.if_statement()
        if kind == "while":
            self.advance()
            self.expect("(")
            test = self.expression()
            self.expect(")")
            return Node("while", kids=[test, self.body()], line=line)
        expr = self.expression()
        if self.accept(";"):
            pass
        return Node("expr", kids=[expr], line=line)

    def block(self):
        _, _, line = self.expect("{")
        statements = []
        while not self.accept("}"):
            if self.peek()[0] == "end":
                raise QSCError("a block was never closed", line)
            st = self.statement()
            if st is not None:
                statements.append(st)
        return Node("block", kids=statements, line=line)

    def body(self):
        """A statement or a braced block, always returned as a block."""
        if self.peek()[1] == "{":
            return self.block()
        st = self.statement()
        return Node("block", kids=[st] if st is not None else [])

    def if_statement(self):
        _, _, line = self.advance()                   # the "if"
        self.expect("(")
        test = self.expression()
        self.expect(")")
        kids = [test, self.body()]
        if self.peek()[0] == "else":
            self.advance()
            if self.peek()[0] == "if":
                # else-if chains compile as a block holding one if
                kids.append(Node("block", kids=[self.if_statement()], line=line))
            else:
                kids.append(self.body())
        return Node("if", kids=kids, line=line)

    # ------------------------------------------------------ expressions
    def expression(self, min_prio=0):
        """Precedence climbing: parse while operators bind at least min_prio."""
        left = self.unary()
        while True:
            kind, value, line = self.peek()
            if kind != "op" or value not in PRIORITY:
                break
            prio = PRIORITY[value]
            if prio < min_prio:
                break
            self.advance()
            # "=" is right associative (keeps taking its own priority); every
            # other operator binds left to right, so the right side stops at
            # anything not strictly tighter
            right_min = prio if value in RIGHT_ASSOCIATIVE else prio + 1
            right = self.expression(right_min)
            left = Node("binary", value=value, kids=[left, right], line=line)
        return left

    def unary(self):
        kind, value, line = self.peek()
        if kind == "op" and value in UNARY_OPS:
            self.advance()
            return Node("unary", value=value, kids=[self.unary()], line=line)
        return self.postfix()

    def postfix(self):
        node = self.primary()
        while self.peek()[1] == "(":
            if node.kind != "ident":
                raise QSCError("only a name can be called", node.line)
            self.advance()
            args = []
            if not self.accept(")"):
                while True:
                    args.append(self.expression())
                    if not self.accept(","):
                        break
                self.expect(")")
            node = Node("call", value=node.value, kids=args, line=node.line)
        return node

    def primary(self):
        kind, value, line = self.advance()
        if kind == "int":
            return Node("int", value=int(value), line=line)
        if kind == "hex":
            return Node("int", value=int(value, 16), line=line)
        if kind == "float":
            return Node("float", value=float(value), line=line)
        if kind == "string":
            return Node("string", value=value, line=line)
        if kind == "name":
            return Node("ident", value=value, line=line)
        if value == "(":
            inner = self.expression()
            self.expect(")")
            return inner
        raise QSCError("unexpected %r" % (value or kind), line)


def parse_qsc(text):
    """QSC source -> tree (a top level block). Raises QSCError on bad input."""
    return _Parser(tokenize(text)).program()
