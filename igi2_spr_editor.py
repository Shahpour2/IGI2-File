#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
igi2_spr_editor.py — IGI 2 SPR File Editor (Single-File) — v2.0
================================================================

View, edit, create and convert IGI 2: Covert Strike .spr (sprite) files.
SPR files use the LOOP/TEX09 format (same as v9 textures).

What changed in v2.0 (fixes verified against igipy 1.0.0, the reference
IGI converter — igipy.core.formats.tex / igipy.core.services.tex_to_tga):
  * mode 2 is ARGB1555 (A1R5G5B5, 2 bytes/pixel) — the old version wrongly
    treated it as RGBA4444, which produced corrupted colors.
  * mode 3 / mode 67 are ARGB8888 stored as uint32 LE = 0xAARRGGBB.
  * the first pixel row is the TOP of the image (matches igipy TGA export).
  * item header is "<2I4H4I" (32 bytes) so pixel data really starts at
    offset 84 — the old writer packed 36 bytes and shifted the bitmap.
  * the TEX06 footer is parsed with the correct field layout
    ("<4sI4H2I" header + count_x*count_y "<4I" entries).
  * multi-item files (count > 1) are now supported: all items are read and
    composed into a count_x x count_y grid, like igipy does.
  * 5-bit -> 8-bit channel expansion uses (v << 3) | (v >> 2) for accuracy.

Features:
  - Open .spr files directly (drag & drop)
  - Preview sprite image
  - Export to PNG (single composed image or --frames per item)
  - Import from PNG (replace sprite image)
  - Create new .spr files from images
  - Save directly back to .spr format

Usage:
    python igi2_spr_editor.py              # Launch GUI
    python igi2_spr_editor.py file.spr     # Open specific file in GUI
    python igi2_spr_editor.py --info in.spr            # Show header info
    python igi2_spr_editor.py -e in.spr -o out.png     # Export to PNG
    python igi2_spr_editor.py -e in.spr --frames       # Export every item
    python igi2_spr_editor.py -i in.png -o out.spr     # Import from PNG
    python igi2_spr_editor.py -i in.png --mode 2       # Import as ARGB1555

Requirements:
    pip install Pillow tkinterdnd2   (tkinterdnd2 is optional, for drag&drop)
"""

from __future__ import annotations
import argparse
import struct
import sys
from io import BytesIO
from pathlib import Path
from typing import Optional

# ─────────────────────────────────────────────────────────────────────────────
#  1. SPR / TEX09 Format Parser & Writer
#     Layout verified against igipy 1.0.0 (igipy/core/formats/tex.py):
#
#     TEX09 main header  "<4s12I" (52 bytes):
#       [0] b'LOOP'  [1] version (7 or 9)  [2..6] unknowns (v9: ...,327680,...)
#       [7] offset   [8] count (items)     [9] unknown
#       [10] width   [11] height  [12] mode (2=ARGB1555, 3/67=ARGB8888)
#
#     TEX09 item header  "<2I4H4I" (32 bytes):   TEX07 item "<2I16H" (40 bytes)
#       [0] data offset (v9: 52+32*count, e.g. 84)
#       width / height live at uint16 slots [3] / [4] in both versions.
#
#     Pixel data follows all item headers; every item is width x height.
#     TEX06 footer "<4sI4H2I" (24 bytes) + count_x*count_y "<4I" entries;
#     count_x / count_y define the tile grid of the composed image.
# ─────────────────────────────────────────────────────────────────────────────

SPR_MAGIC = b"LOOP"
SUPPORTED_VERSIONS = (7, 9)
PIXEL_DEPTH = {2: 2, 3: 4, 67: 4}
MODE_NAMES = {2: "ARGB1555 (16-bit)", 3: "ARGB8888 (32-bit)", 67: "ARGB8888 (32-bit)"}

TEX09_HEADER = struct.Struct("<4s12I")
TEX09_ITEM = struct.Struct("<2I4H4I")
TEX07_ITEM = struct.Struct("<2I16H")
TEX06_HEADER = struct.Struct("<4sI4H2I")
TEX06_CONTENT = struct.Struct("<4I")

SCALE5 = [(v << 3) | (v >> 2) for v in range(32)]   # accurate 5 -> 8 bit
# The one TEX06 content entry observed in real IGI2 files (mission3.spr).
FOOTER_CONTENT_DEFAULT = (0, 0, 0, 1)


def decode_argb1555(raw: bytes, width: int, height: int):
    """mode 2: uint16 LE, A1 R5 G5 B5 (D3DFMT_A1R5G5B5)."""
    from PIL import Image
    words = struct.unpack(f"<{width * height}H", raw)
    buf = bytearray(width * height * 4)
    for i, p in enumerate(words):
        j = i * 4
        buf[j] = SCALE5[(p >> 10) & 0x1F]          # R
        buf[j + 1] = SCALE5[(p >> 5) & 0x1F]       # G
        buf[j + 2] = SCALE5[p & 0x1F]              # B
        buf[j + 3] = 255 if (p >> 15) else 0       # A (1 bit)
    return Image.frombytes("RGBA", (width, height), bytes(buf))


def decode_argb8888(raw: bytes, width: int, height: int):
    """mode 3/67: uint32 LE = 0xAARRGGBB."""
    from PIL import Image
    words = struct.unpack(f"<{width * height}I", raw)
    buf = bytearray(width * height * 4)
    for i, p in enumerate(words):
        j = i * 4
        buf[j] = (p >> 16) & 0xFF                  # R
        buf[j + 1] = (p >> 8) & 0xFF               # G
        buf[j + 2] = p & 0xFF                      # B
        buf[j + 3] = (p >> 24) & 0xFF              # A
    return Image.frombytes("RGBA", (width, height), bytes(buf))


def _parse_tex06_footer(data: bytes, offset: int) -> tuple[int, int]:
    """Return (count_x, count_y) from the TEX06 footer, default (1, 1)."""
    if len(data) < offset + TEX06_HEADER.size:
        return 1, 1
    fields = TEX06_HEADER.unpack_from(data, offset)
    if fields[0] != SPR_MAGIC or fields[1] != 6:
        return 1, 1
    count_x, count_y = fields[6], fields[7]
    return (count_x or 1), (count_y or 1)


def parse_spr(data: bytes) -> dict:
    """Parse SPR/TEX09 (or TEX07) data.

    Returns dict: version, width, height, mode, count, count_x, count_y,
    items (list of RGBA PIL Images), image (composed RGBA PIL Image),
    item_offsets, file_size.
    """
    from PIL import Image

    if data[:4] != SPR_MAGIC:
        raise ValueError("Not an SPR/TEX file (missing 'LOOP' magic)")

    header = TEX09_HEADER.unpack_from(data, 0)
    version = header[1]
    if version not in SUPPORTED_VERSIONS:
        raise ValueError(f"Unsupported version: {version} (supported: 7, 9)")

    count = header[8]
    width, height, mode = header[10], header[11], header[12]
    if mode not in PIXEL_DEPTH:
        raise ValueError(f"Unsupported color mode: {mode} (supported: 2, 3, 67)")
    if width == 0 or height == 0:
        raise ValueError(f"Invalid image size: {width}x{height}")

    item_struct = TEX09_ITEM if version == 9 else TEX07_ITEM
    item_size = item_struct.size
    bpp = PIXEL_DEPTH[mode]

    item_offsets = []
    for i in range(count):
        base = TEX09_HEADER.size + i * item_size
        if len(data) < base + item_size:
            raise ValueError(f"Truncated item header {i}")
        fields = item_struct.unpack_from(data, base)
        item_offsets.append(fields[0])

    items: list = []
    pos = TEX09_HEADER.size + count * item_size   # pixel data starts here
    for i in range(count):
        needed = width * height * bpp
        raw = data[pos:pos + needed]
        if len(raw) < needed:
            raise ValueError(f"Pixel data of item {i} truncated: "
                             f"{len(raw)} < {needed}")
        if mode == 2:
            img = decode_argb1555(raw, width, height)
        else:
            img = decode_argb8888(raw, width, height)
        items.append(img)
        pos += needed

    count_x, count_y = _parse_tex06_footer(data, pos)

    # Compose tiles into the full image (same logic as igipy TEX07/TEX09).
    if count == 1:
        composed = items[0]
    else:
        tw, th = items[0].size
        composed = Image.new("RGBA", (tw * count_x, th * count_y), (0, 0, 0, 0))
        for idx, tile in enumerate(items):
            if idx >= count_x * count_y:
                break
            row, col = divmod(idx, count_x)
            composed.paste(tile, (col * tw, row * th))

    return {
        "version": version,
        "width": width,
        "height": height,
        "mode": mode,
        "count": count,
        "count_x": count_x,
        "count_y": count_y,
        "items": items,
        "image": composed,
        "item_offsets": item_offsets,
        "file_size": len(data),
    }


def encode_pixels(rgba: bytes, mode: int) -> bytes:
    """RGBA8888 bytes -> raw SPR pixel data in the target mode."""
    if mode == 3 or mode == 67:
        out = bytearray(len(rgba))
        for i in range(0, len(rgba), 4):
            r, g, b, a = rgba[i], rgba[i + 1], rgba[i + 2], rgba[i + 3]
            j = (i // 4) * 4
            # uint32 LE = 0xAARRGGBB
            out[j] = b & 0xFF
            out[j + 1] = g & 0xFF
            out[j + 2] = r & 0xFF
            out[j + 3] = a & 0xFF
        return bytes(out)
    if mode == 2:
        words = bytearray()
        for i in range(0, len(rgba), 4):
            r, g, b, a = rgba[i], rgba[i + 1], rgba[i + 2], rgba[i + 3]
            r5, g5, b5, a1 = r >> 3, g >> 3, b >> 3, a >> 7
            words += struct.pack("<H", (a1 << 15) | (r5 << 10) | (g5 << 5) | b5)
        return bytes(words)
    raise ValueError(f"Unsupported mode: {mode}")


def write_spr(width: int, height: int, mode: int, rgba: bytes) -> bytes:
    """Build a single-item TEX09 SPR file from RGBA pixel data."""
    if mode not in (2, 3):
        raise ValueError(f"Unsupported write mode: {mode} (use 2 or 3)")
    if not (0 < width <= 0xFFFF and 0 < height <= 0xFFFF):
        raise ValueError("Width/height must be within 1..65535")
    if len(rgba) != width * height * 4:
        raise ValueError(f"RGBA size mismatch: {len(rgba)} != {width * height * 4}")

    pixel_data = encode_pixels(rgba, mode)
    data_offset = TEX09_HEADER.size + TEX09_ITEM.size      # 52 + 32 = 84

    header = TEX09_HEADER.pack(
        SPR_MAGIC,        # [0]  signature
        9,                # [1]  version (TEX09)
        0, 0,             # [2]  unknown_01, [3] unknown_02
        0x50000,          # [4]  unknown_03 (327680, as in real files)
        0, 0,             # [5]  unknown_04, [6] unknown_05
        data_offset,      # [7]  offset to pixel data
        1,                # [8]  count = 1 item
        0,                # [9]  unknown_06
        width,            # [10] width
        height,           # [11] height
        mode,             # [12] mode
    )

    # "<2I4H4I": offset, mode, u01, width, height, u02, u03, u04, u05, u06
    item = TEX09_ITEM.pack(data_offset, mode, 0,
                           width, height, 0, 0, 0, 0, 0)

    footer = TEX06_HEADER.pack(SPR_MAGIC, 6, 0, 0, 0, 0, 1, 1)
    footer += TEX06_CONTENT.pack(*FOOTER_CONTENT_DEFAULT)

    result = bytearray(header + item + pixel_data + footer)
    while len(result) % 4:                                  # 4-byte alignment
        result.append(0)
    return bytes(result)


# ─────────────────────────────────────────────────────────────────────────────
#  2. Image conversion helpers
# ─────────────────────────────────────────────────────────────────────────────

def spr_to_png(spr_data: bytes) -> bytes:
    """Convert SPR file data to PNG bytes."""
    info = parse_spr(spr_data)
    buf = BytesIO()
    info["image"].save(buf, format="PNG")
    return buf.getvalue()


def png_to_spr(png_data: bytes, mode: int = 3) -> bytes:
    """Convert PNG image data to SPR file bytes (single item)."""
    from PIL import Image
    img = Image.open(BytesIO(png_data)).convert("RGBA")
    return write_spr(img.width, img.height, mode, img.tobytes())


# ─────────────────────────────────────────────────────────────────────────────
#  3. GUI Application
# ─────────────────────────────────────────────────────────────────────────────

THEME = {
    'bg': '#1e1e2e', 'surface': '#2a2a3c', 'surface_alt': '#363650',
    'primary': '#c792ea', 'accent': '#ff79c6',
    'text': '#f8f8f2', 'text_muted': '#7a7a8e',
    'success': '#50fa7b', 'error': '#ff5555',
    'border': '#444466',
    'font_family': 'Segoe UI', 'font_size': 10,
}


def run_gui(initial_file: Optional[str] = None):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from PIL import Image, ImageTk

    try:
        import tkinterdnd2
        HAS_DND = True
    except ImportError:
        HAS_DND = False

    t = THEME

    class SPREditor:
        def __init__(self, root):
            self.root = root
            self.current_file: Optional[Path] = None
            self.spr_data: Optional[bytes] = None
            self.spr_info: Optional[dict] = None
            self.preview_image: Optional[ImageTk.PhotoImage] = None
            self.modified = False

            self.setup_window()
            self.build_ui()
            if initial_file:
                self.load_file(Path(initial_file))

        def setup_window(self):
            self.root.title("IGI 2 SPR Editor v2")
            self.root.geometry("700x600")
            self.root.minsize(600, 500)
            self.root.configure(bg=t['bg'])

        def build_ui(self):
            style = ttk.Style()
            try:
                style.theme_use('clam')
            except Exception:
                pass
            style.configure('TFrame', background=t['bg'])
            style.configure('Surface.TFrame', background=t['surface'])
            style.configure('TLabel', background=t['bg'], foreground=t['text'],
                            font=(t['font_family'], t['font_size']))
            style.configure('Title.TLabel', background=t['bg'], foreground=t['primary'],
                            font=(t['font_family'], t['font_size'] + 6, 'bold'))
            style.configure('Surface.TLabel', background=t['surface'], foreground=t['text'],
                            font=(t['font_family'], t['font_size']))
            style.configure('TButton', background=t['surface_alt'], foreground=t['text'],
                            font=(t['font_family'], t['font_size']))
            style.map('TButton',
                      background=[('active', t['primary'])],
                      foreground=[('active', t['bg'])])
            style.configure('Accent.TButton', background=t['accent'], foreground='#ffffff',
                            font=(t['font_family'], t['font_size'], 'bold'))
            style.map('Accent.TButton', background=[('active', t['primary'])])

            # Header
            header = ttk.Frame(self.root, style='Surface.TFrame')
            header.pack(fill='x')
            ttk.Label(header, text="🖼️ IGI 2 SPR Editor", style='Title.TLabel').pack(pady=(12, 4))
            self.status_var = tk.StringVar(value="No file loaded")
            ttk.Label(header, textvariable=self.status_var, style='Surface.TLabel').pack(pady=(0, 8))

            # Main
            main = ttk.Frame(self.root)
            main.pack(fill='both', expand=True, padx=16, pady=8)

            # Preview area
            preview_frame = ttk.Frame(main, style='Surface.TFrame')
            preview_frame.pack(fill='both', expand=True, pady=(0, 8))
            self.preview_label = tk.Label(preview_frame, text="📂 Drop .spr file here\n\n—or click to browse—",
                                           bg=t['surface'], fg=t['text_muted'],
                                           font=(t['font_family'], t['font_size'] + 2, 'bold'))
            self.preview_label.pack(expand=True, fill='both', padx=8, pady=8)

            # Info panel
            info_frame = ttk.Frame(main, style='Surface.TFrame')
            info_frame.pack(fill='x', pady=(0, 8), ipady=6, ipadx=12)
            self.info_label = ttk.Label(info_frame, text="", style='Surface.TLabel',
                                         font=(t['font_family'], t['font_size'] - 1))
            self.info_label.pack(anchor='w', padx=12, pady=4)

            # Drag & drop
            if HAS_DND:
                try:
                    self.preview_label.drop_target_register('*')
                    self.preview_label.dnd_bind('<<Drop>>', self.on_drop)
                except Exception:
                    pass
            self.preview_label.bind('<Button-1>', lambda e: self.browse_file())

            # Buttons
            btns = ttk.Frame(self.root)
            btns.pack(fill='x', padx=16, pady=(0, 12))
            ttk.Button(btns, text="Open", command=self.browse_file).pack(side='left', padx=2)
            ttk.Button(btns, text="Export PNG", command=self.export_png).pack(side='left', padx=2)
            ttk.Button(btns, text="Import PNG", command=self.import_png).pack(side='left', padx=2)
            ttk.Button(btns, text="New", command=self.create_new).pack(side='left', padx=2)
            ttk.Button(btns, text="Save", style='Accent.TButton', command=self.save_file).pack(side='right', padx=2)
            ttk.Button(btns, text="Save As...", command=self.save_as).pack(side='right', padx=2)

        def on_drop(self, event):
            path = event.data.strip().strip('{}')
            if path.lower().endswith('.spr'):
                self.load_file(Path(path))
            elif path.lower().endswith('.png'):
                self.import_from_path(Path(path))

        def browse_file(self):
            path = filedialog.askopenfilename(
                title="Select .spr file",
                filetypes=[("SPR files", "*.spr"), ("All files", "*.*")])
            if path:
                self.load_file(Path(path))

        def load_file(self, path: Path):
            try:
                with open(path, 'rb') as f:
                    data = f.read()
                self.spr_info = parse_spr(data)
                self.spr_data = data
                self.current_file = path
                self.modified = False
                self.update_preview()
                self.status_var.set(f"Loaded: {path.name}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to load:\n{e}")

        def update_preview(self):
            if not self.spr_info:
                return
            info = self.spr_info
            img = info['image'].copy()

            # Scale up small images for preview
            max_size = 400
            if img.width < max_size and img.height < max_size:
                scale = min(max_size // img.width, max_size // img.height, 8)
                if scale > 1:
                    img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)

            self.preview_image = ImageTk.PhotoImage(img)
            self.preview_label.configure(image=self.preview_image, text="")

            mode_name = MODE_NAMES.get(info['mode'], f"mode {info['mode']}")
            grid = f"  |  Grid: {info['count_x']}×{info['count_y']}" if info['count'] > 1 else ""
            self.info_label.configure(
                text=f"Size: {info['width']}×{info['height']}  |  Mode: {mode_name}  |  "
                     f"Items: {info['count']}{grid}  |  "
                     f"File: {info['file_size']:,} bytes  |  TEX{info['version']:02d}")

        def export_png(self):
            if not self.spr_info:
                messagebox.showwarning("No file", "Load an .spr file first.")
                return
            path = filedialog.asksaveasfilename(
                title="Export as PNG",
                defaultextension=".png",
                filetypes=[("PNG files", "*.png")])
            if path:
                try:
                    self.spr_info['image'].save(path, format='PNG')
                    self.status_var.set(f"Exported: {Path(path).name}")
                except Exception as e:
                    messagebox.showerror("Export Error", str(e))

        def import_png(self):
            path = filedialog.askopenfilename(
                title="Select PNG image",
                filetypes=[("PNG files", "*.png"), ("Image files", "*.png *.bmp *.jpg *.jpeg"), ("All files", "*.*")])
            if path:
                self.import_from_path(Path(path))

        def import_from_path(self, path: Path):
            try:
                with open(path, 'rb') as f:
                    png_data = f.read()
                # Reuse the loaded file's color mode; fall back to ARGB8888.
                mode = (self.spr_info or {}).get('mode', 3)
                if mode == 67:
                    mode = 3
                self.spr_data = png_to_spr(png_data, mode=mode)
                self.spr_info = parse_spr(self.spr_data)
                self.modified = True
                self.update_preview()
                self.status_var.set(f"Imported: {path.name} "
                                    f"({MODE_NAMES.get(mode, mode)}, modified)")
            except Exception as e:
                messagebox.showerror("Import Error", str(e))

        def create_new(self):
            dialog = tk.Toplevel(self.root)
            dialog.title("New SPR")
            dialog.geometry("300x220")
            dialog.configure(bg=t['bg'])
            dialog.transient(self.root)
            dialog.grab_set()

            ttk.Label(dialog, text="Width:").pack(pady=(12, 4))
            w_var = tk.IntVar(value=32)
            ttk.Entry(dialog, textvariable=w_var).pack()

            ttk.Label(dialog, text="Height:").pack(pady=(4, 4))
            h_var = tk.IntVar(value=32)
            ttk.Entry(dialog, textvariable=h_var).pack()

            ttk.Label(dialog, text="Mode:").pack(pady=(4, 4))
            mode_var = tk.StringVar(value="ARGB8888 (32-bit)")
            ttk.Combobox(dialog, textvariable=mode_var,
                         values=["ARGB8888 (32-bit)", "ARGB1555 (16-bit)"],
                         state='readonly').pack()

            def ok():
                w = w_var.get()
                h = h_var.get()
                mode = 3 if "8888" in mode_var.get() else 2
                rgba = bytes([0, 0, 0, 0] * w * h)  # Transparent
                self.spr_data = write_spr(w, h, mode, rgba)
                self.spr_info = parse_spr(self.spr_data)
                self.modified = True
                self.current_file = None
                self.update_preview()
                self.status_var.set(f"New: {w}×{h} (modified)")
                dialog.destroy()

            ttk.Button(dialog, text="Create", style='Accent.TButton', command=ok).pack(pady=8)

        def save_file(self):
            if not self.spr_data:
                messagebox.showwarning("No file", "Nothing to save.")
                return
            if not self.current_file:
                self.save_as()
                return
            try:
                with open(self.current_file, 'wb') as f:
                    f.write(self.spr_data)
                self.modified = False
                self.status_var.set(f"Saved: {self.current_file.name}")
            except Exception as e:
                messagebox.showerror("Save Error", str(e))

        def save_as(self):
            if not self.spr_data:
                return
            path = filedialog.asksaveasfilename(
                title="Save SPR as",
                defaultextension=".spr",
                filetypes=[("SPR files", "*.spr")])
            if path:
                self.current_file = Path(path)
                self.save_file()

    if HAS_DND:
        root = tkinterdnd2.Tk()
    else:
        root = tk.Tk()
    SPREditor(root)
    root.mainloop()


# ─────────────────────────────────────────────────────────────────────────────
#  4. CLI
# ─────────────────────────────────────────────────────────────────────────────

def show_info(path: Path) -> int:
    data = Path(path).read_bytes()
    info = parse_spr(data)
    mode_name = MODE_NAMES.get(info['mode'], f"mode {info['mode']}")
    print(f"File   : {path}")
    print(f"Format : LOOP TEX{info['version']:02d} (IGI 2 sprite/texture)")
    print(f"Size   : {info['width']} x {info['height']} px")
    print(f"Mode   : {info['mode']} = {mode_name}")
    print(f"Items  : {info['count']} (grid {info['count_x']} x {info['count_y']})")
    print(f"Bytes  : {info['file_size']:,}")
    return 0


def main():
    ap = argparse.ArgumentParser(
        description="IGI 2 SPR Editor v2 (ARGB1555/ARGB8888 — verified with igipy)")
    ap.add_argument('file', nargs='?', help='SPR file to open in the GUI')
    ap.add_argument('-e', '--export', metavar='SPR',
                    help='Export SPR to PNG (set output with -o)')
    ap.add_argument('-i', '--import-png', metavar='PNG',
                    help='Import PNG as SPR (set output with -o)')
    ap.add_argument('-o', '--output', help='Output file path')
    ap.add_argument('--mode', type=int, choices=(2, 3), default=3,
                    help='Color mode for import: 2=ARGB1555 (16-bit), '
                         '3=ARGB8888 (32-bit, default)')
    ap.add_argument('--frames', action='store_true',
                    help='With -e: export each item as frame_NN.png')
    ap.add_argument('--info', metavar='SPR', help='Show SPR header info and exit')
    args = ap.parse_args()

    # Info mode
    if args.info:
        return show_info(Path(args.info))

    # Export mode
    if args.export:
        data = Path(args.export).read_bytes()
        info = parse_spr(data)
        out = Path(args.output) if args.output else Path(args.export).with_suffix('.png')
        if args.frames and info['count'] > 1:
            for i, frame in enumerate(info['items']):
                frame_path = out.with_name(f"{out.stem}_frame_{i:02d}{out.suffix}")
                frame.save(frame_path, format='PNG')
                print(f"✓ Exported frame {i}: {frame_path}")
        else:
            info['image'].save(out, format='PNG')
            mode_name = MODE_NAMES.get(info['mode'], info['mode'])
            print(f"✓ Exported: {args.export} → {out} "
                  f"({info['width']}x{info['height']}, {mode_name}, "
                  f"{info['count']} item(s))")
        return 0

    # Import mode
    if args.import_png:
        png_data = Path(args.import_png).read_bytes()
        spr_data = png_to_spr(png_data, mode=args.mode)
        out = Path(args.output) if args.output else Path(args.import_png).with_suffix('.spr')
        out.write_bytes(spr_data)
        print(f"✓ Imported: {args.import_png} → {out} "
              f"(mode {args.mode} = {MODE_NAMES[args.mode]})")
        return 0

    # GUI mode
    run_gui(initial_file=args.file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
