"""Spaces in the Chromium build (docs/firefox-design.md, "Spaces"), and that they are still there after a
restart.

    py -3 spaces.py C:/cr/chromium/src/out/Arcla/chrome.exe --out DIR

A window shows one space at a time: its name above the divider, its dot lit in the bottom row, its colour and
Appearance on the window and the sidebar, and only its tabs as rows. The "+" button opens Arc's menu (New Space, New Folder, New Boost, New Split, New Tab); New Space
makes a space with the next unused colour, goes to it and opens its menu (icon, name, colour, Appearance, Delete Space). Deleting
a space gives its tabs to the space before it (asked first when its logins go with it). Two fingers sideways on
the sidebar (touchpad wheel events, sent with CDP) go to the space beside: a short slow swipe springs back, one
past a third of the sidebar or a flick switches, and there is none before the first.

No real sites: the pages are data: URLs.
"""

import argparse
import json
import os
import sys
import time

import cdp
from command import check_pixels
from dark import dark_background
from smoke import window_background


def step(text):
    print(f"step {text}", flush=True)


def page_url(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1>"


# What the sidebar shows of spaces: the name, the dots (an "*" on the lit one), the tab rows' titles.
STATE = """
(() => ({
  name: document.querySelector('#arcla-space-name').textContent,
  dots: [...document.querySelectorAll('#arcla-space-dots .arcla-space-dot')].map(
      d => d.title + (d.classList.contains('active') ? '*' : '')),
  rows: [...document.querySelectorAll('#rows .row.tab .title')].map(e => e.textContent),
}))()
"""


def wait_state(sidebar, name, dots, rows, what):
    want = json.dumps({"name": name, "dots": dots, "rows": rows}, separators=(",", ":"))
    try:
        sidebar.wait(f"JSON.stringify({STATE}) == {json.dumps(want)}", what=what)
    except Exception:
        print("drawn:", sidebar.js(STATE), flush=True)
        raise


def background(browser, hue, saturation, what, dark=False):
    """The window's background under the rows and in the strip above the page is that colour's."""
    w, h = browser.window_size()
    look = dark_background if dark else window_background
    check_pixels(browser, [((x, y), look(x + 0.5, y + 0.5, w, h, hue=hue, saturation=saturation), f"{what}, {where}")
                           for where, (x, y) in {"under the rows": (128, 790), "above the page": (456, cdp.STRIP_Y)}.items()])


def editor(sidebar, js):
    return sidebar.js(f"(() => {{ const e = document.querySelector('#arcla-editor'); {js} }})()")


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

        step("1. A first start has one space, Personal, lavender, its dot lit")
        wait_state(sidebar, "Personal", ["Personal*"], ["Alpha"], "the first space")
        background(browser, 258, 72, "lavender")

        step("2a. The + button opens Arc's menu over it: New Space, New Folder | New Boost | New Split, New Tab")
        menu_open = "document.querySelector('#arcla-add-menu').matches(':popover-open')"
        sidebar.click("#arcla-add-space")
        sidebar.wait(menu_open, what="the + menu")
        items = sidebar.js("[...document.querySelectorAll('#arcla-add-menu .item')].map(i => [i.dataset.item,"
                           " i.querySelector('.label').textContent, i.querySelector('.keys')?.textContent ?? '',"
                           " i.getAttribute('aria-disabled') == 'true'])")
        assert [i[1] for i in items] == ["New Space", "New Folder", "New Boost", "New Split", "New Tab"], items
        assert sidebar.js("document.querySelectorAll('#arcla-add-menu .sep').length") == 2
        assert items[4][2] == "Ctrl+T", items
        # A data: page can have no Boosts, so New Boost is greyed; the rest can be chosen.
        assert [i[3] for i in items] == [False, False, True, False, False], items
        box, button = sidebar.rect("#arcla-add-menu"), sidebar.rect("#arcla-add-space")
        assert box[1] + box[3] <= button[1] and abs((box[0] + box[2]) - (button[0] + button[2])) <= 1, \
            ("over the button, its right edge at the button's", box, button)
        assert sidebar.js("document.activeElement?.dataset.item") == "space", "the first line has the keyboard"
        time.sleep(0.3)
        browser.screenshot(os.path.join(args.out, "spaces-plus-menu.png"))
        sidebar.key_event(type="rawKeyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27,
                          nativeVirtualKeyCode=27)
        sidebar.key_event(type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27,
                          nativeVirtualKeyCode=27)
        sidebar.wait(f"!{menu_open}", what="Esc closes it")
        wait_state(sidebar, "Personal", ["Personal*"], ["Alpha"], "nothing made")

        step("2. New Space: Space 2, the next colour (rose), its menu open, no rows yet")
        sidebar.click("#arcla-add-space")
        sidebar.wait(menu_open, what="the + menu")
        sidebar.click("#arcla-add-menu [data-item=space]")
        sidebar.wait(f"!{menu_open}", what="the + menu closed")
        wait_state(sidebar, "Space 2", ["Personal", "Space 2*"], [], "the new space")
        sidebar.wait("document.querySelector('#arcla-editor').matches(':popover-open')", what="its menu")
        assert editor(sidebar, "return e.querySelector('.swatch.sel')?.dataset.color") == "rose"
        background(browser, 336, 78, "rose")

        step("3. A page opened here is this space's")
        browser.new_tab(page_url("Beta"))
        wait_state(sidebar, "Space 2", ["Personal", "Space 2*"], ["Beta"], "Beta in Space 2")

        step("4. The menu: name, colour, Appearance")
        editor(sidebar, "const i = e.querySelector('#arcla-sp-name'); i.value = 'Work';"
                        "i.dispatchEvent(new Event('input'));")
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Beta"], "renamed Work")
        editor(sidebar, "e.querySelector('[data-color=mint]').click();")
        sidebar.wait("document.querySelector('#arcla-editor .swatch.sel')?.dataset.color == 'mint'",
                     what="mint chosen")
        background(browser, 152, 46, "mint")
        # The name is kept when the colour changes (the menu works on the space as it is now).
        assert sidebar.js("document.querySelector('#arcla-space-name').textContent") == "Work"
        editor(sidebar, "e.querySelector('[data-mode=dark]').click();")
        sidebar.wait("document.documentElement.getAttribute('arcla-mode') == 'dark'", what="the sidebar dark")
        background(browser, 152, 46, "mint, dark", dark=True)
        editor(sidebar, "e.hidePopover();")
        browser.screenshot(os.path.join(args.out, "spaces-window.png"))

        step("5. A dot goes to its space: its rows, its look, the tab used there last")
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "back in Personal")
        assert sidebar.js("document.querySelector('#sidebar').getAttribute('arcla-slide')") == "prev"
        assert sidebar.js("['#rows', '#arcla-space-head'].map(q => "
                          "getComputedStyle(document.querySelector(q)).animationName).join()") == \
            "arcla-slide-prev,arcla-slide-prev", "the name and the rows slide in"
        sidebar.wait("document.documentElement.getAttribute('arcla-mode') == 'light'", what="the sidebar light")
        background(browser, 258, 72, "lavender again")
        assert browser.page(page_url("Alpha")).js("document.visibilityState") == "visible", "Alpha on screen"
        sidebar.js("document.querySelector('.arcla-space-dot[title=Work]').click()")
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Beta"], "in Work again")
        assert sidebar.js("document.querySelector('#sidebar').getAttribute('arcla-slide')") == "next"
        assert sidebar.js("['#rows', '#arcla-space-head'].map(q => "
                          "getComputedStyle(document.querySelector(q)).animationName).join()") == \
            "arcla-slide-next,arcla-slide-next", "the name and the rows slide in"
        assert browser.page(page_url("Beta")).js("document.visibilityState") == "visible", "Beta on screen"

        step("5b. Two fingers sideways on the sidebar: the next or previous space, as in Arc")

        def swipe(delta_x, events, gap, delta_y=0, during=None):
            # Wheel events as a touchpad sends them, over the rows (CDP input, no real touchpad).
            seen = None
            start = time.time()
            for i in range(events):
                # Each event carries the time it would have had, `gap` after the one before: the speed of a
                # flick is measured between events, and CDP's own delivery takes longer than a touchpad's.
                sidebar.send("Input.dispatchMouseEvent", type="mouseWheel", x=120, y=300,
                             deltaX=delta_x, deltaY=delta_y, timestamp=start + i * gap)
                if during and i == events // 2:
                    seen = sidebar.js(during)
                time.sleep(gap)
            time.sleep(0.6)  # the fingers have left (140 ms), the spring back is over, the coasting quiet ended
            return seen

        during = ("[document.querySelector('#sidebar').getAttribute('arcla-swiping'),"
                  " document.querySelector('#arcla-swipe-clip').hasAttribute('shown'),"
                  " document.querySelector('#arcla-swipe-ghost').textContent,"
                  " getComputedStyle(document.querySelector('#rows')).transform != 'none']")
        # A slow nudge to the right (toward Personal) of 60 px springs back.
        seen = swipe(-10, 6, 0.04, during=during)
        assert seen == ["true", True, "Personal", True], seen
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Beta"], "still in Work after a nudge")
        assert not sidebar.js("document.querySelector('#sidebar').hasAttribute('arcla-swiping')")
        # Past a third of the sidebar: Personal, sliding in from the left.
        swipe(-20, 15, 0.016)
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "Personal after a swipe right")
        assert sidebar.js("document.querySelector('#sidebar').getAttribute('arcla-slide')") == "prev"
        # Before the first space there is none: the list only gives a little.
        seen = swipe(-20, 15, 0.016, during="document.querySelector('#arcla-swipe-clip').hasAttribute('shown')")
        assert seen is False, "no space's name slides in before the first"
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "still in Personal")
        # Up and down scroll the list; they switch nothing.
        swipe(4, 10, 0.016, delta_y=40)
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "up and down switch nothing")
        # A short quick flick to the left: Work.
        swipe(15, 3, 0.008)
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Beta"], "Work after a flick left")
        assert sidebar.js("document.querySelector('#sidebar').getAttribute('arcla-slide')") == "next"

        step("6. Move to Space: the tab leaves for the other space's top; the window stays, another tab shown")
        browser.new_tab(page_url("Gamma"))
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Gamma", "Beta"], "Gamma in Work")
        gamma = sidebar.js("[...document.querySelectorAll('.row.tab')].find(e => e.textContent.includes('Gamma')).dataset.id")
        personal = sidebar.js("arcla.spaces.spaces.find(s => s.name == 'Personal').id")
        sidebar.js(f"arcla.spaces.moveTab({json.dumps(gamma)}, {json.dumps(personal)})")
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Beta"], "Gamma gone from Work")
        sidebar.wait("document.querySelector('.row.tab[selected]')?.textContent.includes('Beta')", what="Beta on screen")
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Gamma", "Alpha"], "Gamma first in Personal")
        # (Work has its own logins, so the tab was opened again with Personal's: logins.py. It is a new row.)
        gamma = sidebar.js("[...document.querySelectorAll('.row.tab')].find(e => e.textContent.includes('Gamma')).dataset.id")
        sidebar.js("arcla.spaces.moveTab(" + json.dumps(gamma) + ", arcla.spaces.spaces.find(s => s.name == 'Work').id)")
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "Gamma back to Work")
        sidebar.js("document.querySelector('.arcla-space-dot[title=Work]').click()")
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Gamma", "Beta"], "Gamma first in Work")

        step("7. Keys: Ctrl+Alt+Left and Right, Ctrl+1 and 2, Ctrl+D pins, Ctrl+Tab stays in the space")
        selected = "document.querySelector('.row.tab[selected] .title')?.textContent"

        def press(name, code, vk, ctrl=False, alt=False):
            # The rows are drawn again as a space slides in: wait for the selected one's title.
            sidebar.wait(f"!!({selected})", what="the selected tab's row")
            page = browser.page(page_url(sidebar.js(selected)))
            if not page.js("document.hasFocus()"):
                page.send("Page.bringToFront")
            page.wait("document.visibilityState == 'visible' && document.hasFocus()", what="the page focused")
            for kind in ("rawKeyDown", "keyUp"):
                page.key_event(type=kind, key=name, code=code, windowsVirtualKeyCode=vk,
                          nativeVirtualKeyCode=vk, modifiers=(2 if ctrl else 0) | (1 if alt else 0))

        press("ArrowLeft", "ArrowLeft", 0x25, ctrl=True, alt=True)
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "Ctrl+Alt+Left: Personal")
        press("ArrowLeft", "ArrowLeft", 0x25, ctrl=True, alt=True)
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Gamma", "Beta"], "Ctrl+Alt+Left again: round to Work")
        press("ArrowRight", "ArrowRight", 0x27, ctrl=True, alt=True)
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "Ctrl+Alt+Right: Personal")
        press("2", "Digit2", 0x32, ctrl=True)
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Gamma", "Beta"], "Ctrl+2: Work")
        press("1", "Digit1", 0x31, ctrl=True)
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "Ctrl+1: Personal")
        press("3", "Digit3", 0x33, ctrl=True)  # no third space: nothing happens
        time.sleep(0.5)
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "Ctrl+3: still Personal")
        press("d", "KeyD", 0x44, ctrl=True)
        sidebar.wait("document.querySelector('.row.tab[selected]').compareDocumentPosition("
                     "document.querySelector('#arcla-divider')) & Node.DOCUMENT_POSITION_FOLLOWING",
                     what="Ctrl+D: Alpha pinned, above the divider")
        press("d", "KeyD", 0x44, ctrl=True)
        sidebar.wait("document.querySelector('.row.tab[selected]').compareDocumentPosition("
                     "document.querySelector('#arcla-divider')) & Node.DOCUMENT_POSITION_PRECEDING",
                     what="Ctrl+D again: Alpha under the divider")
        press("2", "Digit2", 0x32, ctrl=True)
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Gamma", "Beta"], "in Work")
        seen = set()
        for _ in range(3):
            before = sidebar.js(selected)
            press("Tab", "Tab", 9, ctrl=True)
            browser.window_key_up(0x11)
            sidebar.wait(f"!!({selected}) && {selected} != {json.dumps(before)}", what=f"Ctrl+Tab from {before}")
            seen.add(sidebar.js(selected))
            assert sidebar.js("document.querySelector('#arcla-space-name').textContent") == "Work"
        assert seen == {"Gamma", "Beta"}, seen
        time.sleep(3)  # the session is written every few seconds

        step("8. After a restart: the spaces, their tabs, the space the window was in")
        cdp.quit(proc, browser, profile, keep_profile=True)
        kept = True
        proc, browser, _ = cdp.launch(args.binary, args=["--restore-last-session"], profile=profile)
        kept = False
        sidebar = browser.page("chrome://arcla/")
        sidebar.wait("document.documentElement.hasAttribute('arcla-ready')", what="the sidebar's first draw")
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Gamma", "Beta"], "the restored window")
        background(browser, 152, 46, "mint, dark, restored", dark=True)
        sidebar.js("document.querySelector('.arcla-space-dot[title=Personal]').click()")
        wait_state(sidebar, "Personal", ["Personal*", "Work"], ["Alpha"], "Personal restored")

        step("9. Delete Space gives its tabs to the space before it")
        sidebar.js("document.querySelector('.arcla-space-dot[title=Work]').click()")
        wait_state(sidebar, "Work", ["Personal", "Work*"], ["Gamma", "Beta"], "in Work")
        sidebar.js("arcla.spaces.openEditor()")
        editor(sidebar, "e.querySelector('.pop-danger').click();")
        # Work has its own logins, which go with it: asked first (logins.py checks what is said).
        sheet = browser.page("chrome://arcla/sheet.html")
        sheet.wait("[...document.querySelectorAll('#arcla-arc button')].some(b => b.textContent == 'Delete Space')",
                   what="the question before deleting a space's logins")
        sheet.js("[...document.querySelectorAll('#arcla-arc button')].find(b => b.textContent == 'Delete Space')"
                 ".setAttribute('data-press', '')")
        sheet.click("#arcla-arc button[data-press]")
        wait_state(sidebar, "Personal", ["Personal*"], ["Alpha", "Gamma", "Beta"], "Work deleted, its tabs in Personal")
        sidebar.js("arcla.spaces.openEditor()")
        assert editor(sidebar, "return !!e.querySelector('.pop-danger')") is False, "the last space can't go"

        print(f"spaces test passed; screenshot in {os.path.join(args.out, 'spaces-window.png')}")
    finally:
        if not kept:
            cdp.quit(proc, browser, profile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
