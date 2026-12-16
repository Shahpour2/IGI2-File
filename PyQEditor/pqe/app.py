"""Main application window: assembles tabs, settings and shared data."""

import json
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from . import APP_NAME, APP_TITLE, __version__
from . import theme
from .qsc import load_keywords
from .qvm import read_qvm, QvmError
from .tabs_editor import EditorTab
from .tabs_ai import AiTab
from .tabs_models import ModelsTab
from .tabs_weapons import WeaponsTab
from .tabs_compiler import CompilerTab

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "pyqeditor_settings.json")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1280x800")
        self.minsize(980, 620)

        self.settings = self._load_settings()
        mono = theme.apply_theme(self)

        self.keywords = set()
        self.aitypes = []
        self.model_ids = []
        self.weapon_ids = set()
        self.qeditor_root = None

        # ------------------------------------------------------ tabs
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)

        self.editor_tab = EditorTab(self.nb, self)
        self.ai_tab = AiTab(self.nb, self)
        self.models_tab = ModelsTab(self.nb, self)
        self.weapons_tab = WeaponsTab(self.nb, self)
        self.compiler_tab = CompilerTab(self.nb, self)

        self.nb.add(self.editor_tab, text=" Script Editor ")
        self.nb.add(self.ai_tab, text=" AI Editor ")
        self.nb.add(self.models_tab, text=" Models Browser ")
        self.nb.add(self.weapons_tab, text=" Weapons ")
        self.nb.add(self.compiler_tab, text=" Compiler / Tools ")

        # ------------------------------------------------------ menu
        menubar = tk.Menu(self)
        m_file = tk.Menu(menubar, tearoff=0)
        m_file.add_command(label="Open QEditor Folder", command=self.choose_root)
        m_file.add_separator()
        m_file.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=m_file)

        m_tools = tk.Menu(menubar, tearoff=0)
        m_tools.add_command(label="Syntax Check Current File", command=self.compiler_tab.check_current)
        m_tools.add_command(label="Syntax Check Whole Folder", command=self.compiler_tab.check_folder)
        m_tools.add_separator()
        m_tools.add_command(label="Inspect .qvm File", command=self.compiler_tab.inspect_qvm)
        m_tools.add_command(label="Compile Current QSC (experimental)", command=self.compiler_tab.compile_qsc)
        menubar.add_cascade(label="Tools", menu=m_tools)

        m_help = tk.Menu(menubar, tearoff=0)
        m_help.add_command(label="About", command=self._about)
        menubar.add_cascade(label="Help", menu=m_help)
        self.configure(menu=menubar)

        # status bar
        self.status_var = tk.StringVar(value="Ready")
        status = tk.Frame(self, bg=theme.STATUS_BG)
        status.pack(fill="x", side="bottom")
        ttk.Label(status, textvariable=self.status_var, style="Status.TLabel").pack(side="left", padx=8)
        ttk.Label(status, text="%s v%s - Python %s" % (APP_NAME, __version__, sys.version.split()[0]),
                  style="Status.TLabel").pack(side="right", padx=8)

        self.bind_all("<KeyRelease>", self._track_cursor, add="+")

        # restore last session
        self.after(200, self._restore_session)

    # ---------------------------------------------------------- data
    def remember_weapon(self, wid):
        if wid and wid not in self.weapon_ids:
            self.weapon_ids.add(wid)
            self.ai_tab.refresh_weapons()

    def show_compiler_tab(self, check_path=None):
        self.nb.select(self.compiler_tab)
        if check_path:
            self.compiler_tab.check_from_request(check_path)

    def set_status(self, text):
        self.status_var.set(text)
        self.after(4000, lambda: self.status_var.set("Ready") if self.status_var.get() == text else None)

    def _track_cursor(self, event):
        w = event.widget
        if isinstance(w, tk.Text) and w.master in (self.editor_tab.editors.values()
                                                   if self.editor_tab.editors else ()):
            self.editor_tab._update_status()

    # ------------------------------------------------------ settings
    def _load_settings(self):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=2)
        except OSError:
            pass

    # ------------------------------------------------------ session
    def _restore_session(self):
        root = self.settings.get("qeditor_root")
        if root and os.path.isdir(root):
            self.load_qeditor_root(root, quiet=True)
        else:
            self.set_status("Open your QEditor folder via File > Open QEditor Folder")
        for key, opener in (("editor_folder", self.editor_tab.open_folder),
                            ("ai_folder", self.ai_tab.open_folder),
                            ("weapons_folder", self.weapons_tab.open_folder)):
            path = self.settings.get(key)
            if path and os.path.isdir(path):
                try:
                    opener(path)
                except Exception:
                    pass

    def choose_root(self):
        path = filedialog.askdirectory(title="Select your QEditor folder (contains QFiles, AIFiles, ...)")
        if not path:
            return
        self.load_qeditor_root(path)

    def load_qeditor_root(self, path, quiet=False):
        self.qeditor_root = path
        self.settings["qeditor_root"] = path
        self.save_settings()

        # keywords.txt
        kw_path = os.path.join(path, "keywords.txt")
        self.keywords = load_keywords(kw_path) or {"TRUE", "FALSE"}
        for ed in self.editor_tab.editors.values():
            ed.set_keywords(self.keywords)

        # IGIModels.json
        models_path = os.path.join(path, "IGIModels.json")
        if os.path.isfile(models_path):
            try:
                with open(models_path, "r", encoding="utf-8") as f:
                    models = json.load(f)
                self.aitypes = [m.get("ModelName") for m in models
                                if str(m.get("ModelName", "")).startswith("AITYPE_")]
                self.model_ids = [m.get("ModelId") for m in models if m.get("ModelId")]
                self.models_tab.rows = [(m.get("ModelName", "?"), m.get("ModelId", "?")) for m in models]
                self.models_tab.refresh()
                self.ai_tab.cmb_type["values"] = sorted(self.aitypes)
                self.ai_tab.cmb_model["values"] = sorted(self.model_ids)
            except (OSError, ValueError):
                pass

        # default folders (auto-attach tabs to the standard subfolders)
        qsc_root = os.path.join(path, "QFiles", "IGI_QSC")
        if os.path.isdir(qsc_root):
            self.editor_tab.open_folder(qsc_root)
        ai_root = os.path.join(path, "AIFiles")
        if os.path.isdir(ai_root):
            self.ai_tab.open_folder(ai_root)
        w_root = os.path.join(path, "QWeapons", "Group")
        if os.path.isdir(w_root):
            self.weapons_tab.open_folder(w_root)

        if not quiet:
            messagebox.showinfo(APP_NAME, "QEditor folder loaded:\n%s" % path,
                                parent=self)
            self.nb.select(self.editor_tab)

    # ---------------------------------------------------------- about
    def _about(self):
        messagebox.showinfo(
            "About %s" % APP_NAME,
            "%s v%s\n\nA Python/Tkinter reimplementation of the QEditor "
            "toolkit for IGI 2: Covert Strike modding.\n\n"
            "Features:\n"
            "- QSC script editor with syntax highlighting\n"
            "- AI enemy JSON editor\n"
            "- Model browser (622 game models)\n"
            "- Weapon group editor + weaponconfig.qvm viewer\n"
            "- QSC syntax checker and QVM inspector\n"
            "- Experimental QSC -> QVM compiler (verified subset)\n\n"
            "Python %s, no external dependencies." % (APP_NAME, __version__, sys.version.split()[0]),
            parent=self)


def main():
    app = App()
    app.mainloop()
