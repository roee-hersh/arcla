"""How fast two builds of Arcla are, side by side. Not a test: it passes nothing and fails nothing.

    python3 speed.py out/Arcla/Arcla.app/Contents/MacOS/Arcla out/ArclaRelease/Arcla.app/Contents/MacOS/Arcla
    py -3 speed.py C:/cr/chromium/src/out/Arcla/chrome.exe C:/cr/chromium/src/out/ArclaRelease/chrome.exe

Each round starts every build once, on a new profile, in turn, so that a computer that slows down (heat,
other work) slows all of them; the first round only warms the disk's cache up and is not counted. Two builds
take about a minute. The medians, in milliseconds (lower is faster), are of:

    start    from the command to the sidebar's first picture
    script   JavaScript alone: objects, strings, sorting, numbers
    page     making, styling and laying out a page's elements

No real site is opened. For a number to hold against other browsers, run Speedometer
(https://browserbench.org) by hand. Close other programs first, and keep a laptop on its charger.
To see how much the times move by themselves, give the same build twice: a smaller difference says nothing.
"""

import argparse
import statistics
import time

import cdp

SIDEBAR = "chrome://arcla/"

# Each runs some times unmeasured first, so that it is measured once the engine has compiled it.
WORK = """(() => {
  const script = () => {
    const rows = [];
    for (let i = 0; i < 60000; i++) rows.push({id: (i * 7919) % 60013, name: 'row ' + i, n: Math.sqrt(i)});
    rows.sort((a, b) => a.id - b.id);
    const seen = new Map();
    for (const r of rows) seen.set(r.name, (seen.get(r.name) || 0) + r.n);
    return JSON.stringify(rows).length + seen.size;
  };
  const page = () => {
    const box = document.createElement('div');
    document.body.append(box);
    for (let i = 0; i < 3000; i++) {
      const row = document.createElement('div');
      row.style.cssText = 'display:flex;gap:4px;padding:2px;width:' + (200 + i % 300) + 'px';
      row.innerHTML = '<b>Row</b><span>some words that wrap in a narrow row</span><i>' + i + '</i>';
      box.append(row);
    }
    let height = box.offsetHeight;
    for (let w = 0; w < 10; w++) { box.style.width = 300 + w * 20 + 'px'; height += box.offsetHeight; }
    box.remove();
    return height;
  };
  const measure = work => {
    for (let i = 0; i < 3; i++) work();
    const times = [];
    for (let i = 0; i < 7; i++) { const t = performance.now(); work(); times.push(performance.now() - t); }
    return times.sort((a, b) => a - b)[3];
  };
  return {script: measure(script), page: measure(page)};
})()"""


def measure(binary):
    """One start of the build and its times."""
    url = "data:text/html,<title>Speed</title><body></body>"
    began = time.time() * 1000
    proc, browser, profile = cdp.launch(binary, args=[url])
    try:
        # The page's own clock, not when this script came to ask.
        drawn = browser.page(SIDEBAR).wait(
            "(() => { const p = performance.getEntriesByName('first-contentful-paint')[0];"
            " return p && performance.timeOrigin + p.startTime; })()", what="the sidebar's first picture")
        time.sleep(1)  # what a start still does behind the window
        page = browser.page(url[:14])
        page.wait("document.readyState == 'complete' && !document.hidden", what="the page on screen")
        return {"start": drawn - began, **page.js(WORK)}
    finally:
        cdp.quit(proc, browser, profile)


def main():
    parser = argparse.ArgumentParser(description="Compares how fast builds of Arcla are.")
    parser.add_argument("binary", nargs="+", help="the builds; the first is what the others are compared with")
    parser.add_argument("--rounds", type=int, default=9, help="counted starts of each build (default 9)")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")

    results = [[] for _ in args.binary]
    for number in range(args.rounds + 1):
        for i, binary in enumerate(args.binary):
            times = measure(binary)
            counted = number > 0
            if counted:
                results[i].append(times)
            print(f"round {number}" + ("" if counted else " (not counted)") + f", build {i + 1}: "
                  + ", ".join(f"{k} {v:.0f}" for k, v in times.items()), flush=True)

    medians = [{k: statistics.median(t[k] for t in r) for k in r[0]} for r in results]
    print()
    for i, binary in enumerate(args.binary):
        print(f"build {i + 1}: {binary}")
    print()
    print("median, ms".ljust(12) + "".join(f"build {i + 1}".rjust(18) for i in range(len(medians))))
    for name, base in medians[0].items():
        cells = [f"{base:.0f}".rjust(18)]
        for other in medians[1:]:
            change = (other[name] - base) / base * 100
            cells.append(f"{other[name]:.0f} ({change:+.0f}%)".rjust(18))
        print(name.ljust(12) + "".join(cells))


if __name__ == "__main__":
    main()
