// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_WINDOW_BACKGROUND_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_WINDOW_BACKGROUND_H_

#include "third_party/skia/include/core/SkColor.h"

namespace gfx {
class Canvas;
class Point;
class RectF;
class Size;
}  // namespace gfx

namespace views {
class Widget;
}  // namespace views

class BrowserWindowInterface;

// The colours of the space on screen, as arcla.js's applyTheme makes them.
struct ArclaWindowLook {
  // Lavender, light: the first space's look.
  static ArclaWindowLook Default();
  // A space's colour (hue, saturation), light or dark (applyTheme in
  // arcla.js; look.ts in the pages).
  static ArclaWindowLook Of(float h, float s, bool dark);
  // The look of `browser`'s window, whose widget is `widget`: the colour of
  // the space on screen, dark when the window's colours are (the space's
  // Appearance sets the window's colour mode; Auto leaves the browser's).
  static ArclaWindowLook For(BrowserWindowInterface* browser,
                             const views::Widget* widget);

  SkColor bg1;
  SkColor bg2;
  // Text and icons.
  SkColor fg;
  // The space's accent: the outline of the page in use in a split view.
  SkColor accent;
  bool dark = false;
};

// Paints Arcla's window background, as the Firefox build's design rule does
// (arcla.css, "The design"): one colour per space, drifting from the top of
// the window to the bottom:
//
//   linear-gradient(172deg, bg1, bg2)
//
// over a window of `window_size` whose top left corner is at `window_origin`
// in the canvas's coordinates. Every view that shows a piece of the window's
// background calls this with its own offset, so the pieces are one picture.
void PaintArclaWindowBackground(gfx::Canvas* canvas,
                                const gfx::Point& window_origin,
                                const gfx::Size& window_size,
                                const ArclaWindowLook& look);

// Paints the page card's shadow, outside `card` (its corners `radius`) only,
// as the Firefox build's #tabbrowser-tabbox has it: a 0.5 px ring at 14% and
// 0 2px 10px at 12%, both black.
void PaintArclaPageShadow(gfx::Canvas* canvas,
                          const gfx::RectF& card,
                          float radius);

// Paints the AI panel's shadow, outside `card` (its corners `radius`) only,
// as aiColors in arcla.js makes it: dark spaces 0 14px 34px black at 55%;
// light ones 0 1px 2px at 10% and 0 14px 34px at 20% of a very dark shade of
// the space's accent.
void PaintArclaAiShadow(gfx::Canvas* canvas,
                        const gfx::RectF& card,
                        float radius,
                        const ArclaWindowLook& look);

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_WINDOW_BACKGROUND_H_
