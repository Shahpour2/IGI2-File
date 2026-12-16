"""Decompiler: replays the stack machine and rebuilds QSC syntax.

The bytecode is a stack machine, so reading it back is a matter of walking the
instructions with an expression stack that holds syntax nodes instead of
values:

    * operators pop their operands and push one combined node;
    * ``CALL`` carries the address of each argument's block of code, and every
      argument block ends with ``BRK`` — both sides walk each block;
    * ``BF`` becomes an ``if`` or a ``while`` depending on the ``BRA`` that
      precedes its jump target: a ``BRA`` jumping backwards is a loop, one
      jumping forward is an ``else``, and one jumping nowhere closes a plain
      ``if``.
"""

import sys

from .ast_nodes import Node
from .errors import QVMError
from .reader import parse

BINARY_SYMBOL = {
    "ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/",
    "SHL": "<<", "SHR": ">>", "AND": "&", "OR": "|", "XOR": "^",
    "LAND": "&&", "LOR": "||",
    "EQ": "==", "NE": "!=", "LT": "<", "LE": "<=", "GT": ">", "GE": ">=",
    "ASSIGN": "=",
}
UNARY_SYMBOL = {"PLUS": "+", "MINUS": "-", "INV": "~", "NOT": "!"}

CONSTANT_NODES = {"PUSH0": "0", "PUSH1": "1", "PUSHM": "4294967295"}

LITERAL_PUSHES = ("PUSH", "PUSHB", "PUSHW", "PUSHF")
STRING_PUSHES = ("PUSHSI", "PUSHSIB", "PUSHSIW")
IDENT_PUSHES = ("PUSHII", "PUSHIIB", "PUSHIIW")

# Jump offsets are signed and relative to the end of the jump instruction.
def _signed(value):
    return value - 0x100000000 if value >= 0x80000000 else value


def escape_string(text):
    return text.replace("\n", "\\n").replace('"', '\\"')


class _Walker:
    def __init__(self, qvm):
        self.qvm = qvm
        self.by_address = {ins.address: i for i, ins in enumerate(qvm.code)}

    def instruction_at(self, address):
        index = self.by_address.get(address)
        return self.qvm.code[index] if index is not None else None

    def walk(self, start, stop_address=None):
        """Replay code from ``start``; returns (statement list, end address).

        The walk stops at ``BRK`` (block terminator), ``BRA`` (block tail
        jump), ``RET``, at a missing address, or when it reaches
        ``stop_address``.
        """
        statements = []
        exprs = []
        address = start
        while True:
            ins = self.instruction_at(address)
            if ins is None:
                break
            if stop_address is not None and ins.address == stop_address:
                break
            if ins.op in ("BRK", "BRA", "RET"):
                break
            after = ins.address + ins.size
            op = ins.op

            if op == "NOP":
                address = after

            elif op == "POP":
                # end of an expression statement
                if exprs:
                    statements.append(Node("expr", kids=[exprs.pop()],
                                           line=ins.address))
                address = after

            elif op in LITERAL_PUSHES:
                if op == "PUSHF":
                    exprs.append(Node("float", value=ins.fvalue, line=ins.address))
                else:
                    exprs.append(Node("int", value=ins.operand, line=ins.address))
                address = after

            elif op in CONSTANT_NODES:
                exprs.append(Node("int", value=int(CONSTANT_NODES[op]),
                                  line=ins.address))
                address = after

            elif op in STRING_PUSHES:
                exprs.append(Node("string", value=self.qvm.string(ins.operand),
                                  line=ins.address))
                address = after

            elif op in IDENT_PUSHES:
                exprs.append(Node("ident", value=self.qvm.ident(ins.operand),
                                  line=ins.address))
                address = after

            elif op in UNARY_SYMBOL:
                if not exprs:
                    raise QVMError("%s at %d has no operand to apply to"
                                   % (op, ins.address))
                exprs.append(Node("unary", value=UNARY_SYMBOL[op],
                                  kids=[exprs.pop()], line=ins.address))
                address = after

            elif op in BINARY_SYMBOL:
                if len(exprs) < 2:
                    raise QVMError("%s at %d needs two operands" % (op, ins.address))
                right = exprs.pop()
                left = exprs.pop()
                exprs.append(Node("binary", value=BINARY_SYMBOL[op],
                                  kids=[left, right], line=ins.address))
                address = after

            elif op == "CALL":
                if not exprs:
                    raise QVMError("CALL at %d has no callee on the stack" % ins.address)
                callee = exprs.pop()
                args = []
                for target in ins.targets or []:
                    arg_stmts, _ = self.walk(target & 0xFFFFFFFF)
                    arg_expr = _statements_to_expr(arg_stmts, target & 0xFFFFFFFF)
                    args.append(arg_expr)
                exprs.append(Node("call", value=callee, kids=args, line=ins.address))
                # the BRA right after the call jumps over the argument blocks
                jump = self.instruction_at(after)
                if jump is not None and jump.op == "BRA":
                    address = jump.address + jump.size + _signed(jump.operand)
                else:
                    address = after

            elif op == "BF":
                if not exprs:
                    raise QVMError("BF at %d has no test condition" % ins.address)
                test = exprs.pop()
                target = after + _signed(ins.operand)
                # a BRA ending exactly at the target decides if/else/while
                closing = self.instruction_at(target - 5) if target >= 5 else None
                if closing is not None and closing.op == "BRA" \
                        and closing.address + closing.size == target:
                    offset = _signed(closing.operand)
                else:
                    offset = 0
                body, _ = self.walk(after)
                if offset < 0:                        # jumps back to the test: while
                    statements.append(Node("while", kids=[test, Node("block", kids=body)],
                                           line=ins.address))
                    address = target
                elif offset > 0:                      # jumps over the else branch
                    stop = target + offset
                    other, _ = self.walk(target, stop)
                    statements.append(Node("if", kids=[test, Node("block", kids=body),
                                                       Node("block", kids=other)],
                                           line=ins.address))
                    address = stop
                else:                                 # plain if, BRA jumps nowhere
                    statements.append(Node("if", kids=[test, Node("block", kids=body)],
                                           line=ins.address))
                    address = target

            else:
                raise QVMError("cannot read %s at address %d" % (op, ins.address))

        if exprs:
            # trailing expression without POP: keep it as a statement anyway
            for node in exprs:
                statements.append(Node("expr", kids=[node], line=address))
        return statements, address


def _statements_to_expr(statements, address):
    """Argument blocks hold exactly one expression; tolerate stray POPs."""
    exprs = []
    for st in statements:
        if st.kind == "expr":
            exprs.append(st.kids[0])
        else:
            raise QVMError("argument block at %d contains a %s statement"
                           % (address, st.kind))
    if not exprs:
        raise QVMError("argument block at %d is empty" % address)
    if len(exprs) > 1:
        raise QVMError("argument block at %d holds %d expressions" % (address, len(exprs)))
    return exprs[0]


def decompile_to_ast(src, allow_igi2=True):
    """QVM file path / bytes / parsed QVMFile -> list of top level statements."""
    if hasattr(src, "code"):                      # already a QVMFile
        qvm = src
    else:
        qvm = parse(src, allow_igi2=allow_igi2)
    if not qvm.code:
        return []
    walker = _Walker(qvm)
    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, 20000))
    try:
        statements, _ = walker.walk(0)
    finally:
        sys.setrecursionlimit(old_limit)
    return statements
