"""QSC language support: lexer, parser, validator, stats.

QSC is the C-like script language used by IGI 2 game data (mission
scripts, AI event handlers, weapon configs). Real files are if/else
chains over AIFunction_GetCurrentEventType() and big Task_New(...)
config trees.

This module is GUI-free so it can be unit-tested headlessly.
"""

import re
from dataclasses import dataclass, field

# ----------------------------------------------------------------- tokens
T_ID, T_INT, T_FLOAT, T_STRING = "ID", "INT", "FLOAT", "STRING"
T_PUNCT = "PUNCT"

PUNCTS = [
    "==", "!=", "<=", ">=", "&&", "||",
    "(", ")", "{", "}", "[", "]", ",", ";",
    "=", "<", ">", "+", "-", "*", "/", "%", "!", ".", ":",
]

_ID_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUM_RE = re.compile(r"\d+\.\d+([eE][+-]?\d+)?|\.\d+|\d+([eE][+-]?\d+)?|\d+")


class QscError(Exception):
    pass


@dataclass
class Token:
    type: str
    value: object
    line: int
    col: int


@dataclass
class QscIssue:
    line: int
    col: int
    msg: str
    severity: str = "error"          # "error" | "warning"

    def render(self):
        tag = "ERROR" if self.severity == "error" else "WARN "
        return "line %4d:%-3d %s  %s" % (self.line, self.col, tag, self.msg)


# ----------------------------------------------------------------- lexer
def tokenize(text):
    """Tokenize QSC source. Unterminated strings raise QscError."""
    toks = []
    i, line, col = 0, 1, 1
    n = len(text)

    def advance(k=1):
        nonlocal i, line, col
        for _ in range(k):
            if i < n and text[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            advance()
            continue
        # comments
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            advance((n - i) if j == -1 else (j - i))
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            if j == -1:
                raise QscError("unterminated /* comment starting at line %d" % line)
            advance(j + 2 - i)
            continue
        # strings
        if ch == '"':
            start_line, start_col = line, col
            advance()
            buf = []
            while True:
                if i >= n:
                    raise QscError("unterminated string starting at line %d, col %d"
                                   % (start_line, start_col))
                c = text[i]
                if c == "\\" and i + 1 < n:
                    buf.append(text[i:i + 2])
                    advance(2)
                    continue
                if c == '"':
                    advance()
                    break
                if c == "\n":
                    raise QscError("newline inside string starting at line %d, col %d"
                                   % (start_line, start_col))
                buf.append(c)
                advance()
            toks.append(Token(T_STRING, "".join(buf), start_line, start_col))
            continue
        # numbers
        m = _NUM_RE.match(text, i)
        if m and (ch.isdigit() or (ch == "." and i + 1 < n and text[i + 1].isdigit())):
            raw = m.group(0)
            if "." in raw or "e" in raw or "E" in raw:
                toks.append(Token(T_FLOAT, float(raw), line, col))
            else:
                toks.append(Token(T_INT, int(raw), line, col))
            advance(len(raw))
            continue
        # identifiers
        m = _ID_RE.match(text, i)
        if m:
            toks.append(Token(T_ID, m.group(0), line, col))
            advance(len(m.group(0)))
            continue
        # puncts
        for p in PUNCTS:
            if text.startswith(p, i):
                toks.append(Token(T_PUNCT, p, line, col))
                advance(len(p))
                break
        else:
            raise QscError("unexpected character %r at line %d, col %d" % (ch, line, col))
    toks.append(Token("EOF", None, line, col))
    return toks


# ----------------------------------------------------------------- AST
@dataclass
class Node:
    line: int


@dataclass
class Call(Node):
    name: str
    args: list = field(default_factory=list)


@dataclass
class Literal(Node):
    value: object
    kind: str = "int"            # int/float/string/bool/const


@dataclass
class Unary(Node):
    op: str
    operand: Node = None


@dataclass
class Binary(Node):
    op: str
    left: Node = None
    right: Node = None


@dataclass
class Assign(Node):
    name: str
    value: Node = None


@dataclass
class If(Node):
    cond: Node = None
    body: list = field(default_factory=list)
    elsebody: list = field(default_factory=list)


@dataclass
class While(Node):
    cond: Node = None
    body: list = field(default_factory=list)


@dataclass
class ExprStmt(Node):
    expr: Node = None


@dataclass
class FuncDef(Node):
    ret: str
    name: str
    params: list = field(default_factory=list)
    body: list = field(default_factory=list)


@dataclass
class ParseResult:
    stmts: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    fatal: str = None            # lexer-level fatal error, if any


# ----------------------------------------------------------------- parser
class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.pos = 0
        self.issues = []

    def peek(self, k=0):
        p = min(self.pos + k, len(self.toks) - 1)
        return self.toks[p]

    def at_end(self):
        return self.peek().type == "EOF"

    def next(self):
        t = self.toks[self.pos]
        if t.type != "EOF":
            self.pos += 1
        return t

    def expect(self, value):
        t = self.next()
        if t.value != value:
            self.err("expected %r but found %r" % (value, t.value if t.value is not None else "end of file"), t)
        return t

    def err(self, msg, tok=None):
        tok = tok or self.peek()
        self.issues.append(QscIssue(tok.line, tok.col, msg, "error"))

    def sync(self):
        """Error recovery: skip to next ';' or '}' boundary."""
        depth = 0
        while self.peek().type != "EOF":
            t = self.next()
            if t.value == "(":
                depth += 1
            elif t.value == ")":
                depth -= 1
            elif t.value == ";" and depth <= 0:
                return
            elif t.value == "}":
                if depth <= 0:
                    self.pos -= 1
                    return
                depth -= 1

    # ---- top level
    def parse_program(self):
        stmts = []
        while not self.at_end():
            before = self.pos
            st = self.parse_statement()
            if st is not None:
                stmts.append(st)
            if self.pos == before:               # safety: always advance
                self.next()
        return stmts

    def parse_statement(self):
        t = self.peek()
        if t.type == "EOF":
            return None
        if t.value == "{":
            return self.parse_block()
        if t.value == "if":
            return self.parse_if()
        if t.value == "while":
            return self.parse_while()
        # possible function definition: "type name(...)"
        if t.type == T_ID and t.value in ("int", "void", "float", "string", "bool"):
            nxt = self.peek(1)
            nxt2 = self.peek(2)
            if nxt.type == T_ID and nxt2.value == "(":
                return self.parse_funcdef()
        expr = self.try_parse_expression()
        if expr is None:
            self.err("unexpected token %r" % (t.value,))
            self.next()
            self.sync()
            return None
        if self.peek().value == "=" and isinstance(expr, Call):
            # not an assignment target, but tolerate
            pass
        if self.peek().value == "=":
            self.next()
            value = self.try_parse_expression()
            if value is None:
                self.err("missing expression after '='", self.peek())
            st = Assign(expr.line, _node_name(expr), value)
        else:
            st = ExprStmt(t.line, expr)
        if self.peek().value == ";":
            self.next()
        else:
            self.err("missing ';' after statement (found %r)"
                     % (self.peek().value,))
        return st

    def parse_funcdef(self):
        ret = self.next().value
        name = self.next().value
        self.expect("(")
        params = []
        while not self.at_end() and self.peek().value != ")":
            if self.peek().type == T_ID:
                params.append(self.next().value)
            else:
                self.next()
            if self.peek().value == ",":
                self.next()
        self.expect(")")
        body = self.parse_block(required=False)
        return FuncDef(self.toks[max(0, self.pos - 1)].line, ret, name, params, body)

    def parse_block(self, required=True):
        if self.peek().value != "{":
            if required:
                self.err("expected '{' but found %r" % (self.peek().value,))
            body = []
            st = self.parse_statement()
            if st:
                body.append(st)
            return body
        self.expect("{")
        body = []
        while not self.at_end() and self.peek().value != "}":
            before = self.pos
            st = self.parse_statement()
            if st is not None:
                body.append(st)
            if self.pos == before:
                self.next()
        if self.peek().value != "}":
            self.err("missing closing '}'")
        else:
            self.next()
        return body

    def parse_if(self):
        tok = self.expect("if")
        self.expect("(")
        cond = self.try_parse_expression()
        if cond is None:
            self.err("missing condition after 'if('")
            cond = Literal(tok.line, 0, "int")
        self.expect(")")
        body = self.parse_block(required=False)
        elsebody = []
        if self.peek().value == "else":
            self.next()
            if self.peek().value == "if":
                elsebody = [self.parse_if()]
            else:
                elsebody = self.parse_block(required=False)
        return If(tok.line, cond, body, elsebody)

    def parse_while(self):
        tok = self.expect("while")
        self.expect("(")
        cond = self.try_parse_expression() or Literal(tok.line, 0, "int")
        self.expect(")")
        body = self.parse_block(required=False)
        return While(tok.line, cond, body)

    # ---- expressions (precedence climbing, tolerant)
    _BINOPS = [
        ("||",), ("&&",),
        ("==", "!=", ), ("<", ">", "<=", ">="),
        ("+", "-"), ("*", "/", "%"),
    ]

    def try_parse_expression(self, min_prec=0):
        left = self.try_parse_unary()
        if left is None:
            return None
        while True:
            t = self.peek()
            if t.type != T_PUNCT:
                return left
            prec = None
            for level, ops in enumerate(self._BINOPS, start=1):
                if t.value in ops:
                    prec = level
                    break
            if prec is None or prec < min_prec:
                return left
            self.next()
            right = self.try_parse_expression(prec + 1)
            if right is None:
                self.err("missing right operand after %r" % t.value)
                right = Literal(t.line, 0, "int")
            left = Binary(t.line, t.value, left, right)

    def try_parse_unary(self):
        t = self.peek()
        if t.type == T_PUNCT and t.value in ("!", "-", "+"):
            self.next()
            operand = self.try_parse_unary()
            if operand is None:
                self.err("missing operand after unary %r" % t.value)
                return None
            return Unary(t.line, t.value, operand)
        return self.try_parse_primary()

    def try_parse_primary(self):
        t = self.peek()
        if t.value == "(":
            self.next()
            expr = self.try_parse_expression()
            if self.peek().value != ")":
                self.err("missing ')' in expression")
            else:
                self.next()
            return expr
        if t.type == T_INT:
            self.next()
            return Literal(t.line, t.value, "int")
        if t.type == T_FLOAT:
            self.next()
            return Literal(t.line, t.value, "float")
        if t.type == T_STRING:
            self.next()
            return Literal(t.line, t.value, "string")
        if t.type == T_ID:
            self.next()
            if self.peek().value == "(":
                return self.parse_call(t)
            # member access chain: obj.member or obj.member.sub
            if self.peek().value == ".":
                name = t.value
                while self.peek().value == "." and self.peek(1).type == T_ID:
                    self.next()                      # consume '.'
                    name += "." + self.next().value  # consume member id
                return Literal(t.line, name, "const")
            if t.value in ("TRUE", "FALSE"):
                return Literal(t.line, t.value == "TRUE", "bool")
            return Literal(t.line, t.value, "const")
        return None

    def parse_call(self, name_tok):
        self.expect("(")
        args = []
        while not self.at_end() and self.peek().value != ")":
            arg = self.try_parse_expression()
            if arg is None:
                self.err("bad argument in call to %s()" % name_tok.value)
                self.next()
                continue
            args.append(arg)
            if self.peek().value == ",":
                self.next()
            elif not self.at_end() and self.peek().value != ")":
                self.err("expected ',' or ')' in call to %s() (found %r)"
                         % (name_tok.value, self.peek().value))
                break
        if self.peek().value == ")":
            self.next()
        else:
            self.err("missing ')' to close call to %s()" % name_tok.value)
        return Call(name_tok.line, name_tok.value, args)


def _node_name(node):
    return getattr(node, "name", None) or "expr"


# ----------------------------------------------------------------- API
def parse_source(text):
    """Parse QSC text -> ParseResult(stmts, issues, fatal)."""
    try:
        toks = tokenize(text)
    except QscError as e:
        return ParseResult(issues=[], fatal=str(e))
    parser = _Parser(toks)
    stmts = parser.parse_program()
    return ParseResult(stmts=stmts, issues=parser.issues)


class _Collector:
    def __init__(self):
        self.funcdefs = {}
        self.calls = {}
        self.n_if = 0
        self.n_while = 0
        self.n_expr = 0
        self.max_depth = 0
        self.strings = set()

    def walk(self, stmts, depth=0):
        self.max_depth = max(self.max_depth, depth)
        for st in stmts:
            if isinstance(st, FuncDef):
                self.funcdefs.setdefault(st.name, st)
                self.walk(st.body, depth + 1)
            elif isinstance(st, If):
                self.n_if += 1
                self._expr(st.cond)
                self.walk(st.body, depth + 1)
                self.walk(st.elsebody, depth + 1)
            elif isinstance(st, While):
                self.n_while += 1
                self._expr(st.cond)
                self.walk(st.body, depth + 1)
            elif isinstance(st, ExprStmt):
                self.n_expr += 1
                self._expr(st.expr)
            elif isinstance(st, Assign):
                self.n_expr += 1
                self._expr(st.value)

    def _expr(self, node, depth=0):
        if node is None or depth > 200:
            return
        if isinstance(node, Call):
            self.calls[node.name] = self.calls.get(node.name, 0) + 1
            for a in node.args:
                self._expr(a, depth + 1)
        elif isinstance(node, Binary):
            self._expr(node.left, depth + 1)
            self._expr(node.right, depth + 1)
        elif isinstance(node, Unary):
            self._expr(node.operand, depth + 1)
        elif isinstance(node, Literal):
            if node.kind == "string":
                self.strings.add(node.value)


def validate(text, known_keywords=None):
    """Full check. Returns (issues, stats_dict).

    known_keywords: set of valid function/constant names (from
    keywords.txt). Names not present are reported as warnings only.
    """
    res = parse_source(text)
    issues = list(res.issues)
    if res.fatal:
        issues.insert(0, QscIssue(1, 1, res.fatal, "error"))
        return issues, {"functions": 0, "calls": 0, "ifs": 0, "strings": 0}

    col = _Collector()
    col.walk(res.stmts)

    if known_keywords:
        for name, cnt in sorted(col.calls.items()):
            if name not in known_keywords and name not in col.funcdefs:
                first_line = 0
                issues.append(QscIssue(first_line, 1,
                                       "unknown function/constant '%s' (not in keywords.txt, not defined in file) - %d call(s)"
                                       % (name, cnt), "warning"))
        # duplicate definitions
        seen = {}
        for st in _iter_funcdefs(res.stmts):
            if st.name in seen:
                issues.append(QscIssue(st.line, 1,
                                       "duplicate function definition '%s'" % st.name, "error"))
            seen[st.name] = True

    stats = {
        "functions": len(col.funcdefs),
        "calls": sum(col.calls.values()),
        "distinct_calls": len(col.calls),
        "ifs": col.n_if,
        "whiles": col.n_while,
        "strings": len(col.strings),
        "max_depth": col.max_depth,
    }
    # stable order: by line
    issues.sort(key=lambda i: (i.line, i.col))
    return issues, stats


def _iter_funcdefs(stmts):
    for st in stmts:
        if isinstance(st, FuncDef):
            yield st
            yield from _iter_funcdefs(st.body)
        elif isinstance(st, If):
            yield from _iter_funcdefs(st.body)
            yield from _iter_funcdefs(st.elsebody)
        elif isinstance(st, While):
            yield from _iter_funcdefs(st.body)


def load_keywords(path):
    """Load keywords.txt (one identifier per line)."""
    kw = set()
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                w = line.strip()
                if w and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", w):
                    kw.add(w)
    except OSError:
        pass
    kw.update({"TRUE", "FALSE"})
    return kw
