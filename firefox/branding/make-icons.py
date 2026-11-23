#!/usr/bin/env python3
"""Draw the Arcla icon and write every size and format the branding directory needs.

  python3 make-icons.py        (needs Pillow)

The outputs are committed, so building Arcla does not need this script; run it again
only to change the icon. Images this script does not write (installer bitmaps, the
Windows Store tiles, the macOS disk image background, Assets.car) are taken from
Firefox's trademark-free "unofficial" branding when the layer is applied.
"""
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arcla")
SS = 4  # supersampling
N = 1024

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{a}"/>
      <stop offset="1" stop-color="{b}"/>
    </linearGradient>
  </defs>
  <rect x="64" y="64" width="896" height="896" rx="208" fill="url(#g)"/>
  <path d="M332 716V482a180 180 0 0 1 360 0v234" fill="none" stroke="#fff" stroke-width="96" stroke-linecap="round"/>
</svg>
"""
WORDMARK_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 372 99">
  <text x="0" y="78" font-family="system-ui, -apple-system, 'Segoe UI', 'Inter', sans-serif" font-size="88" font-weight="700" letter-spacing="-2" fill="context-fill">Arcla</text>
</svg>
"""


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def master(a, b):
    """The icon at 1024px: a rounded square with a diagonal gradient and a white arch."""
    size = N * SS
    grad = Image.new("RGB", (size, size))
    px = ImageDraw.Draw(grad)
    ca, cb = hexrgb(a), hexrgb(b)
    for d in range(2 * size):  # diagonal bands
        px.line([(d, 0), (0, d)], fill=lerp(ca, cb, d / (2 * size - 1)), width=2)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([64 * SS, 64 * SS, 960 * SS, 960 * SS], radius=208 * SS, fill=255)
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    icon.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(icon)
    w = 96 * SS
    cx, cy, r = 512 * SS, 482 * SS, 180 * SS
    d.arc([cx - r - w // 2, cy - r - w // 2, cx + r + w // 2, cy + r + w // 2], 180, 360, fill="white", width=w)
    for x in (cx - r, cx + r):
        d.rectangle([x - w // 2, cy, x + w // 2, 716 * SS], fill="white")
        d.ellipse([x - w // 2, 716 * SS - w // 2, x + w // 2, 716 * SS + w // 2], fill="white")
    return icon.resize((N, N), Image.LANCZOS)


def at(img, size):
    return img.resize((size, size), Image.LANCZOS)


def save(img, *path):
    full = os.path.join(OUT, *path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    img.save(full)


def main():
    colours = {"a": "#7a5cf0", "b": "#e58ad6"}
    private = {"a": "#3a2a78", "b": "#7a3f8f"}
    icon = master(**colours)
    dark = master(**private)

    for size in (16, 22, 24, 32, 48, 64, 128, 256):
        save(at(icon, size), f"default{size}.png")
    for name, sizes in (("firefox.ico", (16, 32, 48, 256)), ("firefox64.ico", (16, 32, 48, 64)),
                        ("newtab.ico", (16, 32, 48, 256)), ("newwindow.ico", (16, 32, 48, 256))):
        icon.save(os.path.join(OUT, name), sizes=[(s, s) for s in sizes])
    dark.save(os.path.join(OUT, "pbmode.ico"), sizes=[(s, s) for s in (16, 32, 48, 256)])
    icon.save(os.path.join(OUT, "firefox.icns"))

    save(at(icon, 300), "VisualElements_150.png")
    save(at(icon, 142), "VisualElements_70.png")
    save(at(dark, 300), "PrivateBrowsing_150.png")
    save(at(dark, 142), "PrivateBrowsing_70.png")

    save(at(icon, 192), "content", "about-logo.png")
    save(at(icon, 384), "content", "about-logo@2x.png")
    save(at(dark, 192), "content", "about-logo-private.png")
    save(at(dark, 384), "content", "about-logo-private@2x.png")
    about = Image.new("RGBA", (300, 236), (0, 0, 0, 0))
    about.paste(at(icon, 210), (45, 13))
    save(about, "content", "about.png")

    for name, text in (("about-logo.svg", LOGO_SVG.format(**colours)),
                       ("about-wordmark.svg", WORDMARK_SVG), ("firefox-wordmark.svg", WORDMARK_SVG)):
        with open(os.path.join(OUT, "content", name), "w") as f:
            f.write(text)


if __name__ == "__main__":
    main()
