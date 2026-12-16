"""Error types for the QSC / QVM engine."""


class QVMError(Exception):
    """Raised for malformed or unsupported QVM bytecode files."""


class QSCError(Exception):
    """Raised for malformed QSC source text. ``.line`` carries the source line."""

    def __init__(self, message, line=0):
        super().__init__(message)
        self.line = line
