"""Syntax tree shared by the QSC parser, the bytecode decompiler and the writer.

Statements:  block, expr, if, while
Expressions: int, float, string, ident, call, unary, binary
"""

STATEMENT_KINDS = ("block", "expr", "if", "while")


class Node:
    __slots__ = ("kind", "value", "kids", "line")

    def __init__(self, kind, value=None, kids=None, line=0):
        self.kind = kind
        self.value = value
        self.kids = kids if kids is not None else []
        self.line = line

    def __repr__(self):
        text = "%s(%r)" % (self.kind, self.value)
        if self.kids:
            text += " [%d]" % len(self.kids)
        return text


def block(kids, line=0):
    return Node("block", kids=kids, line=line)
