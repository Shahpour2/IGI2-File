"""Editor themes: Dark (modern), Light and Classic, plus font sizing.

Every theme colours the whole window: menus, tree, editor, gutters, console —
not only the text, so switching themes restyles the app in place.
"""

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

MONO_FALLBACKS = ("Consolas", "Cascadia Mono", "Courier New",
                  "DejaVu Sans Mono", "Menlo", "monospace")

FONT_SIZES = {"small": 10, "medium": 12, "large": 14}

THEMES = {
    "dark": {
        "name": "Dark",
        "window_bg": "#1e1f24",
        "window_fg": "#e8e8ea",
        "menu_bg": "#24252b",
        "menu_fg": "#dcdcdf",
        "menu_active_bg": "#3a3d4d",
        "menu_active_fg": "#ffffff",
        "panel_bg": "#222329",
        "panel_fg": "#c9c9cf",
        "border": "#33343c",
        "accent": "#4f8cff",
        "status_bg": "#181920",
        "status_fg": "#9fa3b0",
        "tree_bg": "#1b1c21",
        "tree_fg": "#d4d4da",
        "tree_field": "#16171c",
        "tree_sel_bg": "#2f4f8f",
        "tree_sel_fg": "#ffffff",
        "console_bg": "#141519",
        "console_fg": "#a9b6c6",
        "editor_bg": "#1a1b20",
        "editor_fg": "#dcdfe4",
        "caret": "#5faaff",
        "selection_bg": "#31436b",
        "selection_fg": "#ffffff",
        "current_line": "#212230",
        "keyword": "#5faaff",
        "constant": "#c792ea",
        "function": "#ffd580",
        "string": "#9ece6a",
        "number": "#ff9e64",
        "comment": "#6b7089",
        "model_id": "#4fd6be",
        "bracket": "#e0af68",
        "gutter_bg": "#17181d",
        "gutter_fg": "#6d7385",
        "gutter_current_fg": "#c0c6d8",
        "bookmark": "#e0af68",
        "fold_fg": "#8b93a7",
        "guides": "#2c2e38",
        "whitespace_dot": "#4a4f63",
    },
    "light": {
        "name": "Light",
        "window_bg": "#f2f2f4",
        "window_fg": "#202124",
        "menu_bg": "#ffffff",
        "menu_fg": "#202124",
        "menu_active_bg": "#d5e3ff",
        "menu_active_fg": "#101318",
        "panel_bg": "#eaeaee",
        "panel_fg": "#33363d",
        "border": "#c9cbd3",
        "accent": "#1a66d6",
        "status_bg": "#e4e6ec",
        "status_fg": "#5b5f6b",
        "tree_bg": "#ffffff",
        "tree_fg": "#24262b",
        "tree_field": "#fbfbfd",
        "tree_sel_bg": "#bcd4ff",
        "tree_sel_fg": "#0c1118",
        "console_bg": "#f7f8fa",
        "console_fg": "#3c4250",
        "editor_bg": "#ffffff",
        "editor_fg": "#1c1e24",
        "caret": "#1a66d6",
        "selection_bg": "#b8d2fb",
        "selection_fg": "#0c1118",
        "current_line": "#f2f6ff",
        "keyword": "#0b62c4",
        "constant": "#8a3fbe",
        "function": "#9a6a00",
        "string": "#1c7d38",
        "number": "#c25a12",
        "comment": "#8a8f9c",
        "model_id": "#0f9d8a",
        "bracket": "#a36200",
        "gutter_bg": "#eceef2",
        "gutter_fg": "#9aa0ad",
        "gutter_current_fg": "#3c4250",
        "bookmark": "#d18f00",
        "fold_fg": "#8f95a3",
        "guides": "#e3e6ee",
        "whitespace_dot": "#c4c9d6",
    },
    "classic": {
        "name": "Classic",
        "window_bg": "#d4d0c8",          # the Windows 95/2000 look
        "window_fg": "#000000",
        "menu_bg": "#d4d0c8",
        "menu_fg": "#000000",
        "menu_active_bg": "#0a246a",
        "menu_active_fg": "#ffffff",
        "panel_bg": "#d4d0c8",
        "panel_fg": "#000000",
        "border": "#808080",
        "accent": "#0a246a",
        "status_bg": "#d4d0c8",
        "status_fg": "#000000",
        "tree_bg": "#ffffff",
        "tree_fg": "#000000",
        "tree_field": "#ffffff",
        "tree_sel_bg": "#0a246a",
        "tree_sel_fg": "#ffffff",
        "console_bg": "#ffffff",
        "console_fg": "#000000",
        "editor_bg": "#ffffff",
        "editor_fg": "#000000",
        "caret": "#000000",
        "selection_bg": "#0a246a",
        "selection_fg": "#ffffff",
        "current_line": "#e8e6f8",
        "keyword": "#0000cc",
        "constant": "#800080",
        "function": "#006600",
        "string": "#a31515",
        "number": "#b34700",
        "comment": "#008000",
        "model_id": "#008080",
        "bracket": "#cc6600",
        "gutter_bg": "#d4d0c8",
        "gutter_fg": "#606060",
        "gutter_current_fg": "#000000",
        "bookmark": "#cc6600",
        "fold_fg": "#606060",
        "guides": "#dcdcd4",
        "whitespace_dot": "#b0b0a8",
    },
}

THEME_ORDER = ("dark", "light", "classic")


def pick_mono_font(root):
    """The first installed monospace family from a preferred list."""
    families = set(tkfont.families(root))
    for family in MONO_FALLBACKS:
        if family in families:
            return family
    return "TkFixedFont"


def is_night():
    """The original editor's automatic rule: dark between 18:00 and 06:00."""
    import time
    hour = time.localtime().tm_hour
    return hour >= 18 or hour < 6


def resolve_theme(choice):
    """Map the theme menu selection to a concrete theme name."""
    if choice == "automatic":
        try:
            import winreg                          # honour Windows app mode
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if value else "dark"
        except Exception:
            return "dark" if is_night() else "light"
    return choice


class ThemeManager:
    """Applies a theme to the application and tracks derived fonts."""

    def __init__(self, app):
        self.app = app
        self.name = "dark"
        self.theme = THEMES["dark"]
        self.mono_family = pick_mono_font(app)
        self.editor_font = tkfont.Font(family=self.mono_family, size=12)
        families = set(tkfont.families(app))
        self.ui_font = (tkfont.Font(family="Segoe UI", size=9)
                        if "Segoe UI" in families
                        else tkfont.nametofont("TkDefaultFont"))
        self.style = ttk.Style(app)

    def apply(self, name, font_size):
        self.name = name
        self.theme = THEMES[name]
        self.editor_font.configure(family=self.mono_family, size=font_size)
        self._apply_ttk(self.theme)
        self._apply_widgets(self.app, self.theme)
        self.style.configure(".", font=self.ui_font)

    def _apply_ttk(self, t):
        style = self.style
        style.theme_use("clam")
        style.configure(".", background=t["panel_bg"], foreground=t["panel_fg"],
                        bordercolor=t["border"], focuscolor=t["accent"])
        style.configure("TFrame", background=t["panel_bg"])
        style.configure("TLabel", background=t["panel_bg"], foreground=t["panel_fg"])
        style.configure("TButton", background=t["panel_bg"], foreground=t["panel_fg"],
                        bordercolor=t["border"], lightcolor=t["panel_bg"],
                        darkcolor=t["panel_bg"])
        style.map("TButton",
                  background=[("active", t["menu_active_bg"])],
                  foreground=[("active", t["menu_active_fg"])])
        style.configure("Treeview", background=t["tree_bg"], foreground=t["tree_fg"],
                        fieldbackground=t["tree_field"], bordercolor=t["border"],
                        rowheight=20)
        style.map("Treeview",
                  background=[("selected", t["tree_sel_bg"])],
                  foreground=[("selected", t["tree_sel_fg"])])
        style.configure("Treeview.Heading", background=t["panel_bg"],
                        foreground=t["panel_fg"], relief="flat")
        style.configure("TPanedwindow", background=t["panel_bg"])
        style.configure("Sash", sashthickness=4, background=t["border"])
        style.configure("Horizontal.TProgressbar", background=t["accent"],
                        troughcolor=t["panel_bg"])
        style.configure("TScrollbar", background=t["panel_bg"],
                        troughcolor=t["editor_bg"], bordercolor=t["border"],
                        arrowcolor=t["panel_fg"])
        style.configure("TEntry", fieldbackground=t["editor_bg"],
                        foreground=t["editor_fg"], bordercolor=t["border"],
                        insertcolor=t["editor_fg"])
        style.map("TEntry", bordercolor=[("focus", t["accent"])])

    def _apply_widgets(self, widget, t):
        """Recursively restyle classic tk widgets (menus, text, canvas)."""
        klass = widget.winfo_class()
        if klass in ("Menu",):
            widget.configure(background=t["menu_bg"], foreground=t["menu_fg"],
                             activebackground=t["menu_active_bg"],
                             activeforeground=t["menu_active_fg"],
                             borderwidth=0)
        elif klass in ("Frame", "Tk_frame"):
            bg_key = "window_bg" if widget is self.app else "panel_bg"
            widget.configure(background=t[bg_key])
        elif klass in ("Canvas", "Tk_canvas"):
            try:
                widget.configure(background=t["panel_bg"],
                                 highlightbackground=t["panel_bg"])
            except tk.TclError:
                pass
        elif klass in ("Label", "Tk_label"):
            try:
                widget.configure(background=t["panel_bg"], foreground=t["panel_fg"])
            except tk.TclError:
                pass
        elif klass in ("Text", "Tk_text", "Ttk_text"):
            pass                      # the editor restyles itself
        for child in widget.winfo_children():
            self._apply_widgets(child, t)
