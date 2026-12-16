"""Dark theme (VS Code style) and shared ttk styling for PyQEditor."""

import tkinter as tk
from tkinter import ttk

# ---------------------------------------------------------------- palette
BG        = "#1e1e1e"   # main window background
BG_PANEL  = "#252526"   # side panels / toolbars
BG_EDITOR = "#1e1e1e"   # editor background
BG_EVEN   = "#2a2d2e"   # alternating tree rows
FG        = "#d4d4d4"   # normal text
FG_DIM    = "#858585"   # dim text / line numbers
FG_BRIGHT = "#ffffff"
ACCENT    = "#0e639c"   # buttons / selection
ACCENT_HI = "#1177bb"
BORDER    = "#3c3c3c"
SEL_BG    = "#264f78"
ERROR_FG  = "#f48771"
WARN_FG   = "#e5c07b"
OK_FG     = "#89d185"
STATUS_BG = "#007acc"   # blue status bar like VS Code
STATUS_FG = "#ffffff"

# syntax colors
C_KEYWORD   = "#569cd6"
C_CONTROL   = "#c586c0"
C_STRING    = "#ce9178"
C_NUMBER    = "#b5cea8"
C_COMMENT   = "#6a9955"
C_FUNC      = "#dcdcaa"
C_CONST     = "#4fc1ff"
C_PREPROC   = "#9cdcfe"
C_DEFAULT   = FG

MONO_FONTS = ("Consolas", "Courier New", "DejaVu Sans Mono", "monospace")
UI_FONT    = ("Segoe UI", "9")

CONTROL_KEYWORDS = {"if", "else", "while", "for", "return", "break", "continue"}
TYPE_KEYWORDS = {"int", "void", "float", "string", "bool", "const"}


def font_family(root):
    """First available monospace family (falls back gracefully)."""
    avail = set(tk.font.families(root))
    for name in MONO_FONTS:
        if name in avail:
            return name
    return "TkFixedFont"


def apply_theme(root):
    """Configure ttk styles + option database for the dark look."""
    root.configure(bg=BG)
    try:
        mono = font_family(root)
    except Exception:
        mono = "Courier New"

    root.option_add("*Font", UI_FONT)
    root.option_add("*Background", BG_PANEL)
    root.option_add("*Foreground", FG)
    root.option_add("*Entry.Background", BG)
    root.option_add("*Entry.Foreground", FG)
    root.option_add("*Entry.InsertBackground", FG)
    root.option_add("*Text.Background", BG_EDITOR)
    root.option_add("*Text.Foreground", FG)
    root.option_add("*Text.InsertBackground", FG)
    root.option_add("*Listbox.Background", BG_PANEL)
    root.option_add("*Listbox.Foreground", FG)
    root.option_add("*Listbox.SelectBackground", SEL_BG)
    root.option_add("*Menu.Background", BG_PANEL)
    root.option_add("*Menu.Foreground", FG)
    root.option_add("*Menu.activeBackground", ACCENT)
    root.option_add("*Menu.activeForeground", FG_BRIGHT)
    root.option_add("*Dialog.Background", BG_PANEL)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", background=BG_PANEL, foreground=FG, bordercolor=BORDER,
                    darkcolor=BG_PANEL, lightcolor=BG_PANEL, troughcolor=BG,
                    focuscolor=ACCENT, selectbackground=SEL_BG,
                    selectforeground=FG_BRIGHT, font=UI_FONT)

    style.configure("TNotebook", background=BG, bordercolor=BORDER)
    style.configure("TNotebook.Tab", background=BG_PANEL, foreground=FG_DIM,
                    padding=(12, 5), bordercolor=BORDER)
    style.map("TNotebook.Tab",
              background=[("selected", BG)],
              foreground=[("selected", FG_BRIGHT)])

    style.configure("Treeview", background=BG_PANEL, foreground=FG,
                    fieldbackground=BG_PANEL, bordercolor=BORDER,
                    rowheight=22, font=UI_FONT)
    style.configure("Treeview.Heading", background=BG, foreground=FG_DIM,
                    relief="flat", font=UI_FONT)
    style.map("Treeview",
              background=[("selected", SEL_BG)],
              foreground=[("selected", FG_BRIGHT)])
    style.map("Treeview.Heading", background=[("active", BG)])

    style.configure("TButton", background=BG_PANEL, foreground=FG,
                    bordercolor=BORDER, focuscolor=ACCENT, padding=(8, 4))
    style.map("TButton",
              background=[("active", ACCENT), ("pressed", ACCENT_HI)],
              foreground=[("active", FG_BRIGHT)])

    style.configure("Accent.TButton", background=ACCENT, foreground=FG_BRIGHT)
    style.map("Accent.TButton",
              background=[("active", ACCENT_HI), ("pressed", ACCENT)],
              foreground=[("active", FG_BRIGHT)])

    style.configure("TEntry", fieldbackground=BG, foreground=FG,
                    insertcolor=FG, bordercolor=BORDER, lightcolor=BG,
                    darkcolor=BG)
    style.map("TEntry",
              fieldbackground=[("readonly", BG)],
              bordercolor=[("focus", ACCENT)])

    style.configure("TCombobox", fieldbackground=BG, background=BG_PANEL,
                    foreground=FG, arrowcolor=FG, bordercolor=BORDER)
    style.map("TCombobox",
              fieldbackground=[("readonly", BG)],
              selectbackground=[("readonly", SEL_BG)],
              selectforeground=[("readonly", FG)])

    style.configure("TSpinbox", fieldbackground=BG, background=BG_PANEL,
                    foreground=FG, arrowcolor=FG, bordercolor=BORDER,
                    lightcolor=BG, darkcolor=BG)

    style.configure("TCheckbutton", background=BG_PANEL, foreground=FG,
                    focuscolor=BG_PANEL)
    style.map("TCheckbutton",
              background=[("active", BG_PANEL)],
              indicatorcolor=[("selected", ACCENT), ("!selected", BG)])

    style.configure("TLabel", background=BG_PANEL, foreground=FG)
    style.configure("Dim.TLabel", background=BG_PANEL, foreground=FG_DIM)
    style.configure("Header.TLabel", background=BG_PANEL, foreground=FG_BRIGHT,
                    font=(UI_FONT[0], 10, "bold"))
    style.configure("Status.TLabel", background=STATUS_BG, foreground=STATUS_FG)

    style.configure("Horizontal.TProgressbar", background=ACCENT,
                    troughcolor=BG, bordercolor=BG)

    style.configure("TLabelframe", background=BG_PANEL, foreground=FG,
                    bordercolor=BORDER)
    style.configure("TLabelframe.Label", background=BG_PANEL, foreground=FG_DIM)

    style.configure("TPanedwindow", background=BG)

    style.configure("Vertical.TScrollbar", background=BG_PANEL,
                    troughcolor=BG, bordercolor=BG, arrowcolor=FG_DIM)
    style.configure("Horizontal.TScrollbar", background=BG_PANEL,
                    troughcolor=BG, bordercolor=BG, arrowcolor=FG_DIM)

    return mono
