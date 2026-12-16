"""Command line interface for the QSC/QVM engine.

    python -m qvmeditor.qvm info <file.qvm>
    python -m qvmeditor.qvm decompile <file.qvm> [out.qsc]
    python -m qvmeditor.qvm compile <file.qsc> [out.qvm]
    python -m qvmeditor.qvm disasm <file.qvm>
"""

import sys

from . import engine
from .errors import QVMError, QSCError
from .reader import parse, disassemble
from .decompiler import decompile_to_ast
from .pretty import ast_to_qsc


def main(argv):
    usage = ("usage: python -m qvmeditor.qvm info|decompile|compile|disasm <file> [out]\n"
             "       decompile writes .qsc (CRLF), compile writes .qvm")
    if not argv:
        print(usage)
        return 2
    command, path = argv[0], argv[1]
    out = argv[2] if len(argv) > 2 else None
    try:
        if command == "info":
            info = engine.read_info(path)
            print("%s: QVM %s, %d identifiers, %d strings, %d instructions"
                  % (path, info["version"], info["identifiers"],
                     info["strings"], info["instructions"]))
        elif command == "decompile":
            written = engine.decompile_file(path, out)
            print("decompiled %s -> %s (%d bytes)" % (path, written,
                                                      written.stat().st_size))
        elif command == "compile":
            written = engine.compile_file(path, out)
            print("compiled %s -> %s (%d bytes)" % (path, written,
                                                    written.stat().st_size))
        elif command == "disasm":
            qvm = parse(path)
            print(disassemble(qvm))
        else:
            print(usage)
            return 2
    except (QVMError, QSCError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
