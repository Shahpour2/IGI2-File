"""Native IGI QSC/QVM engine — pure Python, no external tools.

This package reads, decompiles, compiles and writes the ``LOOP`` v8.5 script
files used by Project I.G.I (``.qvm``) and their C-like source language
(``.qsc``), replacing the original gconv.exe / dconv.exe toolchain with an
in-process implementation.

Quick use::

    from qvmeditor.qvm import engine
    text = engine.decompile_file("objects.qvm")      # QVM  -> QSC text
    data = engine.compile_text(text)                  # QSC  -> QVM bytes
    engine.compile_file("objects.qsc", "objects.qvm")

Format credits: the container layout and opcode set were reverse engineered by
HeavenHM (project-igi-editor) and documented by the project-igi-studio team;
this is an independent implementation of that documented format.
"""

from .errors import QVMError, QSCError
from .reader import parse, QVMFile, Instr, read_version
from .decompiler import decompile_to_ast
from .pretty import ast_to_qsc
from .qsc_parser import parse_qsc
from .writer import compile_ast

__all__ = [
    "QVMError", "QSCError",
    "parse", "QVMFile", "Instr", "read_version",
    "decompile_to_ast", "ast_to_qsc", "parse_qsc", "compile_ast",
]
