#!/usr/bin/env python3
"""PyQEditor launcher. Run:  python pyqeditor.py   (Python 3.8+)"""

import os
import sys
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    try:
        from pqe.app import App
    except ImportError as e:
        tk_err = None
        try:
            import tkinter  # noqa: F401
        except ImportError:
            tk_err = e
        if tk_err is not None:
            print("ERROR: tkinter is not available in this Python installation.")
            print("On Windows, reinstall Python from python.org with 'tcl/tk and IDLE' enabled.")
            sys.exit(1)
        raise
    App().mainloop()


if __name__ == "__main__":
    main()
