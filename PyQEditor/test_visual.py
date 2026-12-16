"""Programmatic visual verification of the PyQEditor screenshots."""
from PIL import Image
from collections import Counter
import os

SHOTS = "/tmp/pyq_shots"

def analyze(name, checks):
    path = os.path.join(SHOTS, name)
    img = Image.open(path).convert("RGB")
    data = list(img.getdata())
    total = len(data)
    cnt = Counter(data)
    print("\n== %s (%dx%d) ==" % (name, img.width, img.height))
    top = cnt.most_common(8)
    for color, n in top:
        print("   %s  %.1f%%" % (('#%02x%02x%02x' % color), 100.0 * n / total))
    for label, color, min_pct in checks:
        n = cnt.get(color, 0)
        pct = 100.0 * n / total
        status = "OK " if pct >= min_pct else "MISSING"
        print("   [%s] %s %s: %.2f%% (need >= %.2f%%)" % (status, label, '#%02x%02x%02x' % color, pct, min_pct))
        if pct < min_pct:
            return False
    return True

ok = True

# editor: dark bg + editor bg + syntax colors + status bar blue
ok &= analyze("01_editor.png", [
    ("main bg",      (0x1e, 0x1e, 0x1e), 25.0),
    ("panel bg",     (0x25, 0x25, 0x26), 8.0),
    ("status bar",   (0x00, 0x7a, 0xcc), 0.5),
    ("kw blue",      (0x56, 0x9c, 0xd6), 0.10),
    ("normal text",  (0xd4, 0xd4, 0xd4), 0.30),
])

# AI tab: form labels present, panel bg
ok &= analyze("02_ai.png", [
    ("panel bg",     (0x25, 0x25, 0x26), 25.0),
    ("main bg",      (0x1e, 0x1e, 0x1e), 15.0),
    ("status bar",   (0x00, 0x7a, 0xcc), 0.5),
    ("dim text",     (0x85, 0x85, 0x85), 0.15),
])

# models: table rows
ok &= analyze("03_models.png", [
    ("panel bg",     (0x25, 0x25, 0x26), 20.0),
    ("status bar",   (0x00, 0x7a, 0xcc), 0.5),
])

# weapons
ok &= analyze("04_weapons.png", [
    ("panel bg",     (0x25, 0x25, 0x26), 20.0),
    ("status bar",   (0x00, 0x7a, 0xcc), 0.5),
])

# compiler: log text on dark bg, colored ok/warn lines
ok &= analyze("05_compiler.png", [
    ("main bg",      (0x1e, 0x1e, 0x1e), 20.0),
    ("ok green",     (0x89, 0xd1, 0x85), 0.02),
    ("dim gray",     (0x85, 0x85, 0x85), 0.02),
])

print("\nVISUAL:", "PASS" if ok else "FAIL")
raise SystemExit(0 if ok else 1)
