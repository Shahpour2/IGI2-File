"""Pretty printer: syntax tree -> QSC source text in the game tools' layout.

Layout rules, matching the original decompiler output:
    * tabs for indentation;
    * a blank line after an ``else`` block and after a ``while`` body, but not
      after the true half of an ``if``;
    * call arguments wrap at 300 characters, and a nested call starts on a
      line of its own;
    * parentheses reinserted only where operator priority requires them.
"""

from .ast_nodes import Node
from .errors import QVMError

# Operator priorities, C style: a larger number binds tighter, "=" (0) is the
# loosest and right associative. Both the parser and this printer share it.
PRIORITY = {
    "=": 0,
    "||": 1, "&&": 2,
    "|": 3, "^": 4, "&": 5,
    "==": 6, "!=": 6,
    "<": 7, "<=": 7, ">": 7, ">=": 7,
    "<<": 8, ">>": 8,
    "+": 9, "-": 9,
    "*": 10, "/": 10,
}
RIGHT_ASSOCIATIVE = {"="}

WRAP_WIDTH = 300


def _format_float(value):
    """Shortest decimal that reads back as the same 32 bit number."""
    text = repr(float(value))
    if "e" not in text and "E" not in text and "." not in text:
        text += ".0"
    return text


def _escape_string(text):
    return text.replace("\n", "\\n").replace('"', '\\"')


def _needs_parens(child, op, is_right):
    """Does ``child`` need parentheses inside ``op`` on this side?

    A child binds differently than its parent only when it is looser, or when
    it has the same priority and the parent's associativity pushes it the
    other way: ``a - (b - c)`` keeps parens on the right, ``(a = b) = c`` on
    the left.
    """
    if child.kind != "binary":
        return False
    prio = PRIORITY[op]
    child_prio = PRIORITY[child.value]
    if child_prio < prio:
        return True
    if child_prio == prio:
        if is_right and op not in RIGHT_ASSOCIATIVE:
            return True
        if not is_right and op in RIGHT_ASSOCIATIVE:
            return True
    return False


def expr_text(node, tabs=0):
    kind = node.kind
    if kind == "int":
        return str(node.value)
    if kind == "float":
        return _format_float(node.value)
    if kind == "string":
        return '"%s"' % _escape_string(node.value)
    if kind == "ident":
        return node.value
    if kind == "unary":
        operand = node.kids[0]
        if operand.kind in ("unary", "binary"):
            return node.value + "(" + expr_text(operand, tabs) + ")"
        return node.value + expr_text(operand, tabs)
    if kind == "binary":
        left, right = node.kids
        left_text = expr_text(left, tabs)
        right_text = expr_text(right, tabs)
        if _needs_parens(left, node.value, is_right=False):
            left_text = "(" + left_text + ")"
        if _needs_parens(right, node.value, is_right=True):
            right_text = "(" + right_text + ")"
        return "%s %s %s" % (left_text, node.value, right_text)
    if kind == "call":
        return _call_text(node, tabs)
    raise QVMError("cannot print expression node %s" % kind)


def _call_text(node, tabs):
    head = expr_text(node.value, tabs) if isinstance(node.value, Node) else str(node.value)
    width = len(head)
    parts = []
    for arg in node.kids:
        text = expr_text(arg, tabs + 1)
        if arg.kind == "call":
            # a nested call starts on a line of its own, indented one level
            text = "\n" + "\t" * (tabs + 1) + text
            width = len(text) + 2
        elif width + len(text) > WRAP_WIDTH:
            text = "\n" + text
            width = len(text) + 2
        else:
            width += len(text) + 2
        parts.append(text)
    return head + "(" + ", ".join(parts) + ")"


def _block(head, body, tabs, nested_gap):
    pad = "\t" * tabs
    out = pad + head + "\n" + pad + "{\n"
    for st in body:
        if st.kind in ("if", "while"):
            out += st_text(st, tabs + 1) + nested_gap
        else:
            out += "\t" * (tabs + 1) + expr_text(st.kids[0], tabs + 1) + ";\n"
    return out + pad + "}\n"


def st_text(node, tabs=0):
    if node.kind == "while":
        return _block("while(" + expr_text(node.kids[0], tabs + 1) + ")",
                      node.kids[1].kids, tabs, "\n")
    if node.kind == "if":
        out = _block("if(" + expr_text(node.kids[0], tabs + 1) + ")",
                     node.kids[1].kids, tabs, "")
        if len(node.kids) > 2:
            out += _block("else", node.kids[2].kids, tabs, "\n")
        return out
    raise QVMError("cannot print statement node %s" % node.kind)


def ast_to_qsc(statements):
    """Top level statements -> QSC text (with trailing newline per statement)."""
    out = []
    for st in statements:
        if st.kind in ("if", "while"):
            out.append(st_text(st, 0))
        elif st.kind == "expr":
            out.append(expr_text(st.kids[0], 0) + ";\n")
        elif st.kind == "block":
            out.append(ast_to_qsc(st.kids))
        else:
            raise QVMError("cannot print statement node %s" % st.kind)
    return "".join(out)
