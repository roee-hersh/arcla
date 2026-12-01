#!/usr/bin/env python3
"""Check that the search box's border is the same on all four sides and round all four corners, at
several window and sidebar widths.

  edges.py BINARY [--inject] [--screen]

The box is centred on the page, so its place depends on the window's and the sidebar's width. On a
half pixel its side lines are smeared over two pixels while the top and bottom stay sharp. And a
1 px border is one full pixel along the sides but two paler, half-covered pixels round a corner, so
the corners read lighter than the sides. For each size this opens the box on a new tab and on a
page (the address edited in the pill), closed and with the results list open, and fails unless
(1) the box sits on whole device pixels, (2) the line crossed at the middle of each of the four
sides is exactly the border's width in pixels of the border's own colour, and (3) round each corner
every pixel row and every pixel column that the arc crosses holds a pixel of the border's own
colour, so the line never thins or pales on the way round.

The picture checked is a Marionette screenshot, which is drawn off screen. With --screen (Windows)
it is the window itself as the compositor presents it (PrintWindow), the pixels that reach the
display.
"""
import argparse
import base64
import os
import struct
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

SIZES = [(1440, 900, None), (1457, 902, 348), (1301, 800, 333), (1600, 950, 287), (1123, 760, None)]

BOX = """
  const e = document.querySelector('#urlbar > .urlbar-background');
  const b = e.getBoundingClientRect();
  const cs = getComputedStyle(e);
  const raw = cs.borderTopColor;
  // "rgb(196, 196, 203)", or "color(srgb 0.77 0.74 0.85)" for a mixed colour.
  const c = raw.startsWith('color(') ? raw.match(/[0-9.]+/g).map(v => Math.round(Number(v) * 255)) : raw.match(/[0-9.]+/g).map(Number);
  // With the list open the box is two halves: the bottom edge and corners are the list's.
  const list = gURLBar.view.isOpen ? document.querySelector('.urlbarView-background')?.getBoundingClientRect() : null;
  return { x: b.x, y: b.y, w: b.width, h: (list ? list.bottom : b.bottom) - b.y, input: b.height, open: !!list,
           dpr: window.devicePixelRatio, line: c.slice(0, 3),
           border: parseFloat(cs.borderTopWidth), radius: parseFloat(cs.borderTopLeftRadius),
           inner: [window.mozInnerScreenX, window.mozInnerScreenY],
           win: [window.innerWidth, window.innerHeight] };
"""

# PrintWindow with PW_RENDERFULLCONTENT: the window as the compositor presents it. Prints the
# window's left and top in screen pixels. $args: the profile folder's name, the file to write.
_PRINT_WINDOW = r"""
Add-Type -AssemblyName System.Drawing
Add-Type -Namespace Arcla -Name PW -MemberDefinition '[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f); [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, int[] r); [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][Arcla.PW]::SetProcessDPIAware()
$leaf = $args[0]
$h = [IntPtr]::Zero
foreach ($p in Get-CimInstance Win32_Process -Filter "Name='firefox.exe'") {
  if ($p.CommandLine -like "*$leaf*") {
    $q = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
    if ($q -and $q.MainWindowHandle -ne 0) { $h = $q.MainWindowHandle; break }
  }
}
if ($h -eq [IntPtr]::Zero) { exit 1 }
$r = New-Object int[] 4; [void][Arcla.PW]::GetWindowRect($h, $r)
$bmp = New-Object System.Drawing.Bitmap ($r[2] - $r[0]), ($r[3] - $r[1]), ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
$g = [System.Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
[void][Arcla.PW]::PrintWindow($h, $dc, 2); $g.ReleaseHdc($dc)
$bmp.Save($args[1], [System.Drawing.Imaging.ImageFormat]::Png)
"$($r[0]),$($r[1])"
"""


def print_window(profile, path):
    """Save the browser's window as presented on screen; return its (left, top) in screen pixels."""
    quoted = " ".join("'" + a.replace("'", "''") + "'" for a in (os.path.basename(os.path.normpath(profile)), path))
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "& {" + _PRINT_WINDOW + "} " + quoted],
                         capture_output=True, text=True)
    if out.returncode != 0 or "," not in out.stdout:
        raise RuntimeError("could not capture the window: " + (out.stderr or out.stdout).strip()[:300])
    left, top = out.stdout.strip().splitlines()[-1].split(",")
    return int(left), int(top)


def png_rgb(data):
    """Decode a PNG (8-bit RGB or RGBA, not interlaced) into (width, height, rows of RGB tuples)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, width, height, channels = 8, b"", 0, 0, 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and colour in (2, 6) and interlace == 0, (depth, colour, interlace)
            channels = 3 if colour == 2 else 4
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    stride = width * channels
    rows, prev = [], bytearray(stride)
    for y in range(height):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return width, height, [[tuple(r[x * channels:x * channels + 3]) for x in range(width)] for r in rows]


def line_pixels(pixels, x, y, dx, dy, colour, reach=4):
    """Pixels near (x, y), walking along (dx, dy), that are close to the border's colour."""
    hits = []
    for i in range(-reach, reach + 1):
        px = pixels[y + i * dy][x + i * dx]
        if max(abs(px[k] - colour[k]) for k in range(3)) <= 6:
            hits.append(i)
    return hits


def near(px, colour, tol=6):
    return max(abs(px[k] - colour[k]) for k in range(3)) <= tol


def corner_gaps(pixels, x0, y0, x1, y1, radius, colour):
    """Rows and columns crossing each corner's arc that hold no pixel of the border's colour.

    (x0, y0)-(x1, y1) are the box's first and last pixels. A corner is the radius x radius square at
    it: the arc crosses every row and every column of that square once.
    """
    gaps = {}
    r = int(round(radius))
    for name, cx, cy in (("top left", x0, y0), ("top right", x1 - r + 1, y0),
                         ("bottom left", x0, y1 - r + 1), ("bottom right", x1 - r + 1, y1 - r + 1)):
        rows = [cy + i for i in range(r) if not any(near(pixels[cy + i][cx + j], colour) for j in range(r))]
        cols = [cx + j for j in range(r) if not any(near(pixels[cy + i][cx + j], colour) for i in range(r))]
        if rows or cols:
            gaps[name] = {"rows": rows, "columns": cols}
    return gaps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--screen", action="store_true",
                    help="check the window as presented on screen (Windows), not a Marionette screenshot")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    proc, m, profile = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else None)
    bad = []
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("gBrowser.selectedTab = gBrowser.addTrustedTab('data:text/html,<title>Page</title><body style=\"background:white\">page')")
        time.sleep(1)
        for width, height, sidebar in SIZES:
            m.js("window.resizeTo(arguments[0], arguments[1]); document.getElementById('sidebar-container').style.width = arguments[2] ? arguments[2] + 'px' : '';",
                 width, height, sidebar)
            time.sleep(0.8)
            for state in ("new tab", "new tab, list open", "address", "address, list open"):
                if state == "new tab":
                    m.js("document.getElementById('cmd_newNavigatorTab').doCommand()")
                elif state == "address":
                    m.js("gURLBar.handleRevert(); gURLBar.blur(); gBrowser.selectedBrowser.focus()")
                    time.sleep(0.6)
                    m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Page') || gBrowser.selectedTab")
                    time.sleep(0.4)
                    m.js("document.getElementById('Browser:OpenLocation').doCommand()")
                else:
                    m.js("gURLBar.search('e')")
                    m.wait("return gURLBar.view.isOpen", what="the list")
                m.wait("return gURLBar.focused", what="the box")
                time.sleep(0.8)
                box = m.js(BOX)
                name = f"{width}x{height}, sidebar {sidebar or 'default'}, {state}"
                dpr = box["dpr"]
                off = [v for v in (box["x"], box["y"], box["w"], box["input"]) if abs(v * dpr - round(v * dpr)) > 0.01]
                if off:
                    bad.append(f"{name}: the box is not on whole pixels: {box}")
                shot = os.path.join(args.out, f"edges-{width}-{sidebar or 0}-{state.replace(', ', '-').replace(' ', '-')}.png")
                if args.screen:
                    left, top = print_window(profile, shot)
                    scale, ox, oy = dpr, box["inner"][0] * dpr - left, box["inner"][1] * dpr - top
                else:
                    m.screenshot(shot)
                with open(shot, "rb") as f:
                    w, h, pixels = png_rgb(f.read())
                if not args.screen:
                    scale, ox, oy = w / box["win"][0], 0, 0
                x0, y0 = round(box["x"] * scale + ox), round(box["y"] * scale + oy)
                x1, y1 = round((box["x"] + box["w"]) * scale + ox) - 1, round((box["y"] + box["h"]) * scale + oy) - 1
                # The list's height is not a whole number of pixels; the line is drawn on whole ones.
                while box["open"] and y1 > y0 and not near(pixels[y1][(x0 + x1) // 2], box["line"]):
                    y1 -= 1
                mx, my = (x0 + x1) // 2, y0 + round(box["input"] * scale) // 2
                bw = round(box["border"] * scale)
                first, last = list(range(bw)), list(range(1 - bw, 1))
                sides = {"top": line_pixels(pixels, mx, y0, 0, 1, box["line"]), "bottom": line_pixels(pixels, mx, y1, 0, 1, box["line"]),
                         "left": line_pixels(pixels, x0, my, 1, 0, box["line"]), "right": line_pixels(pixels, x1, my, 1, 0, box["line"])}
                want = {"top": first, "left": first, "bottom": last, "right": last}
                wrong = {k: v for k, v in sides.items() if v != want[k]}
                gaps = corner_gaps(pixels, x0, y0, x1, y1, box["radius"] * scale, box["line"])
                print(f"{name}: box {box['x']}, {box['y']}, {box['w']} x {box['h']}; line pixels {sides}; corner gaps {gaps or 'none'}", flush=True)
                if wrong:
                    bad.append(f"{name}: the border is not {bw} clean pixel(s) on: {wrong}")
                if gaps:
                    bad.append(f"{name}: the line pales or breaks round a corner: {gaps}")
            m.js("gURLBar.handleRevert(); gURLBar.blur(); gBrowser.selectedBrowser.focus()")
            time.sleep(0.6)
            m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == 'Page') || gBrowser.selectedTab")
            time.sleep(0.4)
    finally:
        close(proc, m, profile)
    if bad:
        print(f"\n{len(bad)} problem(s):")
        for b in bad:
            print(" - " + b)
        sys.exit(1)
    print(f"\nedges check passed: {len(SIZES) * 4} boxes, the border's full width and colour on every side and round every corner"
          + (", on the window as presented on screen" if args.screen else ""))


if __name__ == "__main__":
    main()
