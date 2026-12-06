"""Folders in the Chromium build (docs/firefox-design.md, "Folders"), and that they are still there after a
restart.

    py -3 folders.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

A folder is one of the browser's tab groups, drawn above the divider as a row with a folder icon; the rows in
it are 16 further in. It starts empty, its name being typed; it stays when its last tab leaves.

No real sites: the pages are data: URLs.
"""

import argparse
import json
import os
import sys
import time

import cdp


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1>"


# The rows as drawn: "folder:<name>" (with "+" when open), a tab's title (indented with "  " in a folder),
# "|" for the divider. New Tab is left out.
ROWS = """
(() => [...document.querySelectorAll('#rows > *')].map(e =>
  e.id == 'arcla-divider' ? '|' :
  e.matches('.row.folder') ? 'folder:' + e.querySelector('.title').textContent + (e.hasAttribute('open') ? '+' : '') :
  e.matches('.row.tab') ? (e.hasAttribute('infolder') ? '  ' : '') + e.querySelector('.title').textContent :
  null).filter(x => x !== null))()
"""


def wait_rows(sidebar, want, what):
    sidebar.wait(f"JSON.stringify({ROWS}) == {json.dumps(json.dumps(want, separators=(',', ':')))}", what=what)


def tab_id(sidebar, title):
    return sidebar.js(
        "[...document.querySelectorAll('.row.tab')].find(e => "
        f"e.querySelector('.title').textContent == {json.dumps(title)}).dataset.id"
    )


def type_name(sidebar, name, key="Enter"):
    """Types into the folder name box that is open, then presses Enter (or Escape)."""
    sidebar.wait("document.activeElement?.matches('.arcla-folder-name')", what="the folder's name box")
    sidebar.js(
        "(() => { const i = document.activeElement; i.value = " + json.dumps(name) + "; "
        "i.dispatchEvent(new KeyboardEvent('keydown', {key: " + json.dumps(key) + ", bubbles: true})); })()"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    proc, browser, profile = cdp.launch(args.binary, args=[page_url("Alpha")])
    kept = False
    try:
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        for title in ["Beta", "Gamma"]:
            browser.new_tab(page_url(title))
        wait_rows(sidebar, ["|", "Gamma", "Beta", "Alpha"], "three rows")

        step("1. The folder button makes an empty folder above the divider, its name being typed")
        sidebar.js("document.querySelector('#arcla-new-folder').click()")
        type_name(sidebar, "Work")
        wait_rows(sidebar, ["folder:Work+", "|", "Gamma", "Beta", "Alpha"], "the folder Work")
        assert sidebar.js("document.querySelectorAll('.row.tab').length") == 3, "its holder must not be a row"

        step("2. Move to New Folder: the tab goes into a new folder at the top of the pinned section")
        sidebar.js(f"arcla.sidebar.moveToNewFolder({json.dumps(tab_id(sidebar, 'Beta'))})")
        type_name(sidebar, "ignored", key="Escape")
        wait_rows(sidebar, ["folder:Work+", "folder:New Folder+", "  Beta", "|", "Gamma", "Alpha"],
                  "Beta in a new folder")

        step("3. Rows in a folder are 16 further in; the folder's own row is like any row")
        folder = sidebar.rect(".row.folder")
        assert folder[0] == 8 and folder[2:] == [240, 32], folder
        assert sidebar.rect(".row.folder .icon")[0] == 18
        beta = "[...document.querySelectorAll('.row.tab')].find(e => e.textContent.includes('Beta'))"
        icon = sidebar.js(f"(() => {{ const b = {beta}.querySelector('.icon:not([hidden])').getBoundingClientRect(); return [b.x, b.width]; }})()")
        title = sidebar.js(f"{beta}.querySelector('.title').getBoundingClientRect().x")
        assert icon == [34, 16] and title == 58, (icon, title)

        step("4. A click closes a folder; its tabs are hidden, except the one on screen")
        sidebar.click(".row.tab:not([infolder])")  # Gamma or Alpha on screen, not Beta
        sidebar.js("[...document.querySelectorAll('.row.folder')].find(e => e.textContent.includes('New Folder')).click()")
        wait_rows(sidebar, ["folder:Work+", "folder:New Folder", "|", "Gamma", "Alpha"], "the folder closed")
        sidebar.js("[...document.querySelectorAll('.row.folder')].find(e => e.textContent.includes('New Folder')).click()")
        wait_rows(sidebar, ["folder:Work+", "folder:New Folder+", "  Beta", "|", "Gamma", "Alpha"], "open again")

        step("5. Remove from Folder: the tab is the first row under the divider; the folder stays, empty")
        sidebar.js(f"arcla.sidebar.removeFromFolder({json.dumps(tab_id(sidebar, 'Beta'))})")
        wait_rows(sidebar, ["folder:Work+", "folder:New Folder+", "|", "Beta", "Gamma", "Alpha"], "Beta out")

        step("6. A new tab is still the first row under New Tab")
        browser.new_tab(page_url("Delta"))
        wait_rows(sidebar, ["folder:Work+", "folder:New Folder+", "|", "Delta", "Beta", "Gamma", "Alpha"], "Delta")
        time.sleep(0.5)
        browser.screenshot(os.path.join(args.out, "folders-window.png"))
        time.sleep(3)  # the session is written every few seconds

        step("7. After a restart the folders are there, empty and named; no holder is a row")
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        wait_rows(sidebar, ["folder:Work+", "folder:New Folder+", "|", "Delta", "Beta", "Gamma", "Alpha"],
                  "the restored sidebar")

        print(f"folders test passed; screenshot in {os.path.join(args.out, 'folders-window.png')}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
