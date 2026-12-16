"""Settings persistence and the application log."""

import json
import os
import pathlib
import sys
import time

from . import APP_NAME


def app_data_dir():
    """Per-user settings directory, Windows style if APPDATA exists."""
    base = os.environ.get("APPDATA")
    if base:
        path = pathlib.Path(base) / APP_NAME
    else:
        path = pathlib.Path.home() / ".config" / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


class Settings:
    """JSON backed settings with defaults for every option."""

    DEFAULTS = {
        "theme": "dark",               # automatic | dark | light | classic
        "font_size": 12,               # the editor font size (zoom target)
        "word_wrap": False,
        "indent_guides": True,
        "show_whitespace": False,
        "line_numbers": True,
        "auto_indent": True,
        "geometry": "1280x800",
        "workspace": "",               # path of the QEditor folder
        "recent_files": [],
        "console_open": True,
        "tree_width": 260,
    }

    def __init__(self):
        self.path = app_data_dir() / "config.json"
        self.values = dict(self.DEFAULTS)
        self.load()

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for key, value in data.items():
                    if key in self.DEFAULTS:
                        self.values[key] = value
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            self.path.write_text(
                json.dumps(self.values, indent=2, ensure_ascii=False),
                encoding="utf-8")
        except OSError:
            pass

    def get(self, key):
        return self.values.get(key, self.DEFAULTS.get(key))

    def set(self, key, value):
        self.values[key] = value
        self.save()

    def remember_recent(self, path):
        recent = [p for p in self.values.get("recent_files", []) if p != path]
        recent.insert(0, path)
        self.values["recent_files"] = recent[:10]
        self.save()


class AppLog:
    """Plain text log in the app data directory, QVMEditor.log style."""

    def __init__(self):
        self.path = app_data_dir() / "QVMEditor.log"

    def add(self, where, message, level="INFO"):
        stamp = time.strftime("%Y-%m-%d - %H:%M:%S")
        line = "[%s] %s(): %s\n" % (stamp, where, message)
        try:
            with open(self.path, "a", encoding="utf-8", errors="replace") as handle:
                handle.write(line)
        except OSError:
            pass
        if level == "ERROR":
            print(line.rstrip(), file=sys.stderr)

    def info(self, where, message):
        self.add(where, message, "INFO")

    def error(self, where, message):
        self.add(where, message, "ERROR")


def default_workspace():
    """Where the bundled QEditor folder is, checked in order."""
    here = pathlib.Path(__file__).resolve().parents[1]   # .../QVMEditor-Python
    candidates = [here / "QEditor", here.parent / "QEditor",
                  pathlib.Path.cwd() / "QEditor"]
    for candidate in candidates:
        if candidate.is_dir() and (candidate / "keywords.txt").is_file():
            return str(candidate)
    return ""
