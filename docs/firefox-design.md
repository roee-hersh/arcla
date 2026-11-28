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
| Page | Corners 10, 8 from the right and bottom edges, one soft shadow. Top: 36 on Windows and Linux, 8 on macOS. |
| Window buttons | Windows and Linux: the system's three in their usual order at the top right, each 40 x 28, 4 from the top (the same line as the sidebar's top row), 8 from the right; the strip above the page moves the window. macOS: the system's lights at the top left of the sidebar. |
| Font | The system's interface font, 13 px; space name 12 px semibold. |

## Sidebar, top to bottom

| Part | Position and size |
|---|---|
| Back, forward, reload | 28 x 28 each at `[8, 4]`, `[36, 4]`, `[64, 4]` (on macOS at the right end of the row, after the lights). |
| Sidebar button | 28 x 28 at `[220, 4]`, the end of the top row. With the sidebar hidden: at the top left of the window, `[8, 4]`. |
| Address pill | `[8, 38, 240, 36]`, corners 10, white at 22%. Shows the site's name only, 12 in (no scheme, `www.`, path or icon); `Not secure · name` for a page without https; the title for a page with no site. Clicking it edits the whole address in place (see below). On a blank tab it holds a quiet "Search or enter address". |
| Favorites | Up to four tiles to a row, 44 high, 8 apart, corners 10, white at 22%; first row at y 84. They fill the row, as in Arc: one is 240 wide, two are 116 each, three 74.7, four or more 54. Icon 20 x 20, centred. |
| Space name | Row `[8, 140, 240, 28]`; icon box 16 x 16 at x 18; name starts at x 42. |
| Rows (pinned, folders, tabs) | 240 x 32, 2 apart, corners 8, first at y 170. Icon 16 x 16 at x 18; title at x 42. Rows in a folder: icon at x 34, title at x 58. |
| Selected row | White at 70%, shadow `0 1px 2px` at 12% plus a 0.5 px ring at 6% of the text colour. Close button 20 x 20, 6 from the row's end. |
| Divider | 18 high, right under the last pinned row; line 1 px from x 18 to a quiet "Clear" at its right end, 14% of the text colour. |
| New Tab | Row 240 x 32 right under the divider, quiet text; then today's tabs, 2 below. |
| Bottom row | 32 high, 8 from the bottom: menu `[8, 862, 28, 28]`, extensions `[36, 862, 28, 28]`, space dots centred (current 8 px, others 6 px), new space `[220, 862, 28, 28]`. |

## Editing an address

As in Arc, the address of a page is edited in the pill itself (a click on it, or Ctrl/Cmd+L): the box opens exactly
over the pill, 36 high, corners 10, the same 13 px text starting at the same place, the whole address selected. Its
surface is the sidebar's colour a shade lighter (not white), with a 2 px line (the text colour, 20% into the surface)
and a shadow in the text colour, and the list of
results drops from it at the same width; nothing reaches over the page. With the
sidebar hidden there is no pill, and the command bar below is used instead.

## Command bar (new tab)

640 wide and centred on the page, 160 below the page's top, corners 14, input row 52 high with 17 px text. It holds
a search glass and what is typed, and none of Firefox's chips or page buttons. One box for the input and the list,
the same size open or closed. Plain white, with a real 2 px border in a solid neutral grey (`#CFCFD6`; `#4C4C55` on
the dark surface) running unbroken round the input and the list, and a soft neutral shadow under it; no colour from
the space. The line is 2 px because of the corners: at 1 px the straight sides are one pixel of the full colour but
each corner is drawn as pairs of half-covered, paler pixels, so the corners look lighter and beaded next to the
sides. At 2 px every pixel row and column through a corner keeps a pixel of the full colour. Border widths snap to
whole pixels, so there is nothing between 1 and 2; the colour is lighter than the old 1 px line to keep the weight
down. The surface runs under the border (`background-clip: border-box`): clipped to the inside of it, the page
behind showed as a thin seam between line and surface round the corners, plain on a dark box over a light page.
The box sits on whole pixels. (Drawn as a see-through shadow ring the line came out heavier in the corners.)
`test/edges.py` checks sides and corners; with `--screen` it checks the window as presented on screen. Results are soft rows; the
chosen one is a light veil of the accent colour. The address pill stays in the sidebar while the bar is open.

## Dragging a tab

- In the list the dragged tab stays a row, lifted with a shadow; the other rows part to show the open place it will
  land in. Dropped above the divider it is pinned, below it is not.
- Over the favorites the dragged tab turns into its tile, sitting in the next free place. While any tab is dragged,
  fewer than four favorites move up to leave that place free, and it shows as an empty dashed tile.
- When the row of favorites is full (or there are none yet), the next place is the first of a new row: it appears,
  and the list moves down to make room for it, once the pointer is over the favorites.
- With nothing pinned yet there is no row to drop between: the divider shows a quiet "Pin" slot instead, in the
  sidebar's own colour.
- The divider and New Tab stay right above the first unpinned row while rows part for a dragged tab.
- No page thumbnail follows the pointer.

## Rows and titles

- A new tab with no page in it is not a row in the list; the bar over the page is it.
- Titles start beside their icon whatever their language, and fade out at the right.
- With more tabs than fit, the list fades at whichever end has more; no scrollbar is drawn; the selected row is
  brought into view.

## Space menu: Look (drawing: `docs/firefox/16-space-menu-look-switch.png`)

A space uses one of Arcla's eight colours **or** an installed Firefox theme, never both.

| | |
|---|---|
| Rows | Space (icon, name); Look: a two-part switch "Colour \| Theme" drawn like the Appearance control, then what that half holds. |
| Colour half | The eight dots, then Appearance (Auto, Light, Dark), as before. Choosing Colour, or a dot, puts the space on its colour at once (the colour it had before a theme is kept all along). |
| Theme half | The installed Firefox themes, one 32 high row each: a 28 x 18 swatch (radius 5) of the colours the space will get, the name, a tick on the chosen one; at most 264 high, then the list scrolls. Below it "Get more themes" opens the Themes page of the add-ons manager. No Appearance: a theme is already light or dark. Opening this half alone changes nothing until a theme is picked. |
| Not listed | Firefox's "System theme – auto" (a colour space with Appearance Auto is that). |
| Browser-wide | Choosing a theme for a space never turns it on for Firefox. Two spaces (and two windows) can show two themes; switching spaces repaints only the window it happens in. |
| Uninstalled | A space whose theme is uninstalled (or gone at start, a temporary add-on for example) quietly goes back to its colour. |

How a theme becomes a space's colours (`themePalette` in `arcla.js`), from its manifest's `theme` section:

- Window gradient: the two ends of the theme's CSS gradient background when it has one (the Nova themes Sun,
  Spark, Flame, Flare), otherwise `frame` to `toolbar` laid over `frame`; when those are the same, `frame` and a
  touch darker (or lighter). Themes that are a picture (Twilight Cityscape, Moonshine Wood, Sunset Ambience) give
  their frame colour only; the picture is not drawn.
- Text: `tab_background_text` (or `textcolor`, `toolbar_text`), moved toward near-black `#15141A` or near-white
  `#FBFBFE`, whichever needs the smaller move, until it is at least 4.5:1 on both ends of the gradient. When no text
  colour reaches that (a mid-tone red), the text keeps the theme's side and the background is deepened or lightened
  just enough. Quiet text: the text 30% toward the background, at least 3.5:1.
- Dark or light: light text means a dark space (Firefox's own menus and scroll bars follow). `Arcla.isDark()` is the
  one place that answers it, for theme and colour spaces alike.
- Accent: the first of `tab_line`, `popup_highlight`, `icons_attention`, `toolbar_field_border_focus`, `icons` with at
  least 2:1 on the background; else the text colour. Selected row: white at 70% (light), the text colour at 16% (dark).
- A theme's `dark_theme` variant (Firefox uses it when the system is dark) is not used: the space shows the theme
  as its swatch does.
- Firefox's built-in Light and Dark carry no colours in their manifests; Arcla uses Firefox's own values
  (Light: `#F0F0F4` / `#F9F9FB`, text `#15141A`; Dark: `#1C1B22` / `#2B2A33`, text `#FBFBFE`).
- The result is stored with the space (`arcla.spaces`), so a restart paints at once; it is read again from the
  installed theme after start and on every theme install or uninstall.

## Not in the design yet

Dark spaces, hover states and the hidden-sidebar state keep what they had; they follow the same sizes but were not
drawn. The space menu is drawn only for its Look row (above).
