"""Puts Arcla's name and icons into a Chromium tree. Safe to run again.

    py -3 chromium/scripts/brand.py C:/cr/chromium/src          do it (python3 and ~/cr/chromium/src on a Mac)
    py -3 chromium/scripts/brand.py --list                      the tree's files it writes

These files are made by rule from Chromium's own, so they are not in chromium/patches/arcla.patch:
a patch over several hundred string lines would break at every Chromium release, and the icons are
already in firefox/branding/arcla.
"""

import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ICONS_FROM = os.path.join(HERE, "..", "..", "firefox", "branding", "arcla")

# Arcla's icon, by size, to the places Chromium keeps its own.
ICONS = {
    "firefox.ico": ["chrome/app/theme/chromium/win/chromium.ico"],
    "default16.png": [
        "chrome/app/theme/chromium/product_logo_16.png",
        "chrome/app/theme/default_100_percent/chromium/product_logo_16.png",
    ],
    "default24.png": ["chrome/app/theme/chromium/product_logo_24.png"],
    "default32.png": [
        "chrome/app/theme/default_100_percent/chromium/product_logo_32.png",
        "chrome/app/theme/default_200_percent/chromium/product_logo_16.png",
    ],
    "default48.png": ["chrome/app/theme/chromium/product_logo_48.png"],
    "default64.png": [
        "chrome/app/theme/chromium/product_logo_64.png",
        "chrome/app/theme/default_200_percent/chromium/product_logo_32.png",
    ],
    "default128.png": ["chrome/app/theme/chromium/product_logo_128.png"],
    "default256.png": ["chrome/app/theme/chromium/product_logo_256.png"],
    # (The Mac's Info.plist names no asset catalogue, so this is the icon it shows.)
    "firefox.icns": ["chrome/app/theme/chromium/mac/app.icns"],
    "VisualElements_150.png": ["chrome/app/theme/chromium/win/tiles/Logo.png"],
    "VisualElements_70.png": ["chrome/app/theme/chromium/win/tiles/SmallLogo.png"],
}

# The files with the browser's name in what people read.
STRINGS = [
    "chrome/app/chromium_strings.grd",
    "chrome/app/settings_chromium_strings.grdp",
    "components/components_chromium_strings.grd",
    "extensions/strings/extensions_chromium_strings.grdp",
]

# "Chromium" is the browser's name, except where it is the project Arcla is built on: its
# operating system, its authors (the copyright line) and the link to it on the About page.
NAME = re.compile(r"(?<!&gt;</ph>)Chromium(?!OS| OS| Authors)")


def brand(tree):
    for source, targets in ICONS.items():
        for target in targets:
            shutil.copyfile(os.path.join(ICONS_FROM, source), os.path.join(tree, target))
    changed = 0
    for path in STRINGS:
        full = os.path.join(tree, path)
        with open(full, encoding="utf-8", newline="") as f:
            text = f.read()
        new, count = NAME.subn("Arcla", text)
        changed += count
        if count:
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(new)
    print(f"icons: {sum(len(t) for t in ICONS.values())} files; name: {changed} places changed")


def main():
    if sys.argv[1:] == ["--list"]:
        for targets in ICONS.values():
            print("\n".join(targets))
        print("\n".join(STRINGS))
        return 0
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    brand(sys.argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
