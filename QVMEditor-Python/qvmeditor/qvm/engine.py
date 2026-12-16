"""High level engine API: one call to compile or decompile, files or text."""

import pathlib

from .errors import QVMError, QSCError
from .qsc_parser import parse_qsc
from .writer import compile_ast
from .reader import parse, read_version
from .decompiler import decompile_to_ast
from .pretty import ast_to_qsc


def compile_text(text):
    """QSC source text -> QVM bytes."""
    return compile_ast(parse_qsc(text))


def decompile_bytes(data):
    """QVM bytes -> QSC source text (LF endings; callers write CRLF)."""
    statements = decompile_to_ast(data)
    return ast_to_qsc(statements)


def read_qvm_version(path):
    """(major, minor, error) for a file, without parsing it fully."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(60)
    except OSError as exc:
        return 0, 0, str(exc)
    return read_version(head)


def compile_file(src, dst=None):
    """Compile one .qsc file; returns the path written."""
    src = pathlib.Path(src)
    try:
        text = src.read_text(encoding="latin-1")
    except OSError as exc:
        raise QVMError("cannot read %s: %s" % (src, exc))
    data = compile_text(text)
    dst = pathlib.Path(dst) if dst else src.with_suffix(".qvm")
    dst.write_bytes(data)
    return dst


def decompile_file(src, dst=None):
    """Decompile one .qvm file to a .qsc file (CRLF, as the game tools wrote)."""
    src = pathlib.Path(src)
    qvm = parse(src)
    text = ast_to_qsc(decompile_to_ast(qvm))
    if dst is None:
        dst = src.with_suffix(".qsc")
    dst = pathlib.Path(dst)
    dst.write_bytes(text.replace("\n", "\r\n").encode("latin-1"))
    return dst


def decompile_dir(src_dir, dst_dir):
    """Decompile every .qvm in a folder into dst_dir; returns count."""
    src_dir, dst_dir = pathlib.Path(src_dir), pathlib.Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for qvm_path in sorted(src_dir.glob("*.qvm")):
        decompile_file(qvm_path, dst_dir / (qvm_path.stem + ".qsc"))
        count += 1
    return count


def compile_dir(src_dir, dst_dir):
    """Compile every .qsc in a folder into dst_dir; returns count."""
    src_dir, dst_dir = pathlib.Path(src_dir), pathlib.Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for qsc_path in sorted(src_dir.glob("*.qsc")):
        compile_file(qsc_path, dst_dir / (qsc_path.stem + ".qvm"))
        count += 1
    return count


def read_info(path):
    """Header facts for the status bar / file listing: dict or raises."""
    qvm = parse(path)
    return {
        "path": str(qvm.path),
        "version": "%d.%d" % (qvm.header["ver_major"], qvm.header["ver_minor"]),
        "version_text": qvm.version_text,
        "experimental": qvm.experimental,
        "identifiers": len(qvm.identifiers),
        "strings": len(qvm.strings),
        "instructions": len(qvm.code),
        "size": pathlib.Path(path).stat().st_size if qvm.path else None,
    }


__all__ = [
    "compile_text", "decompile_bytes", "compile_file", "decompile_file",
    "decompile_dir", "compile_dir", "read_info", "read_qvm_version",
    "QVMError", "QSCError",
]
