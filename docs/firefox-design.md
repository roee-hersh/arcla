# Arcla on Firefox: the design

The window is built to a 1:1 design, drawn as real-size screens and agreed with the maintainer on 2026-11-27.
The numbers below are that design. `firefox/test/design.py` sets up the first screen in a real browser, measures
where everything is drawn and fails if anything is more than 1 px off. Change a number here and in `design.py`
first, then in `arcla.css` (section "The design").

All positions are CSS pixels in a 1440 x 900 window, as `[x, y, width, height]`.

## Window

| | |
|---|---|
| Window colour | One colour per space, drifting gently from the top of the window to the bottom (a hue 28 degrees on, a touch darker), as in Arc. Lavender space: from `#CFC2F2`; text `#2A2340`, quiet text `#4E4669`. Other spaces: the same rule from their hue (`applyTheme` in `arcla.js`). |
| Surfaces in the sidebar | The sidebar's own colour, a shade lighter, never a white box: address pill and favorite tiles are white at 22% over it (36% under the pointer); the selected row is white at 70%. Compared with a screenshot of Arc the maintainer supplied on 2026-11-27. |
| Sidebar | 256 wide until its edge is dragged, 8 padding, so 240 of content at the default width; rows, tiles and the pill follow the width. It has no surface or border of its own. |
| Page | Corners 10, 8 from the right and bottom edges, one soft shadow. Top: 32 on Windows and Linux, 8 on macOS. |
| Window buttons | Windows and Linux: the system's three in their usual order at the top right, each 40 x 28, 2 from the top, 8 from the right; the strip above the page moves the window. macOS: the system's lights at the top left of the sidebar. |
| Font | The system's interface font, 13 px; space name 12 px semibold. |

## Sidebar, top to bottom

| Part | Position and size |
|---|---|
| Back, forward, reload | 28 x 28 each at `[8, 8]`, `[36, 8]`, `[64, 8]` (on macOS at the right end of the row, after the lights). |
| Sidebar button | 28 x 28 at `[220, 8]`, the end of the top row. With the sidebar hidden: at the top left of the window, `[8, 2]`. |
| Address pill | `[8, 42, 240, 36]`, corners 10, white at 22%. Shows the site's name only, 12 in (no scheme, `www.`, path or icon); `Not secure · name` for a page without https; the title for a page with no site. Clicking it shows the whole address to edit. Not shown for a blank tab; its place stays empty. |
| Favorites | Four tiles to a row, each 54 x 44, 8 apart, corners 10, white at 22%; first row at y 88. Icon 20 x 20, centred. |
| Space name | Row `[8, 144, 240, 28]`; icon box 16 x 16 at x 18; name starts at x 42. |
| Rows (pinned, folders, tabs) | 240 x 32, 2 apart, corners 8, first at y 174. Icon 16 x 16 at x 18; title at x 42. Rows in a folder: icon at x 34, title at x 58. |
| Selected row | White at 70%, shadow `0 1px 2px` at 12% plus a 0.5 px ring at 6% of the text colour. Close button 20 x 20, 6 from the row's end. |
| Divider | 18 high, right under the last pinned row; line 1 px, 220 wide, 14% of the text colour. |
| New Tab | Row 240 x 32 right under the divider, quiet text; then today's tabs, 2 below. |
| Bottom row | 32 high, 8 from the bottom: menu `[8, 862, 28, 28]`, extensions `[36, 862, 28, 28]`, space dots centred (current 8 px, others 6 px), new space `[220, 862, 28, 28]`. |

## Command bar (new tab, and editing an address)

Clicking the address pill opens this same bar with the page's address selected; it never opens as a box next to the pill.

640 wide and centred on the page, 160 below the page's top, corners 14, input row 52 high with 17 px text, results in
40 px rows. One shadow (`0 18px 50px` at 22% plus a 0.5 px ring), no border line.

## Dragging a tab

- In the list the dragged tab stays a row, lifted with a shadow; the other rows part to show the open place it will
  land in. Dropped above the divider it is pinned, below it is not.
- Over the favorites the dragged tab turns into its tile, sitting in the next free place; the favorites stay as they
  are. While any tab is dragged, that free place shows as an empty dashed tile.
- When the row of favorites is full, the next place is the first of a new row, and the list moves down to make room
  for that row while the pointer is over the favorites.
- With nothing pinned yet there is no row to drop between: the divider shows a "Pin here" slot instead.
- No page thumbnail follows the pointer.

## Not in the design yet

Dark spaces, the space editor, hover states and the hidden-sidebar state keep what they had; they follow the same
sizes but were not drawn.
