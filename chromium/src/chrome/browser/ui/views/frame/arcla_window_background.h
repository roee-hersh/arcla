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

// The colours of the space on screen, as arcla.js's applyTheme makes them.
struct ArclaWindowLook {
  // Lavender, light: the first space's look.
  static ArclaWindowLook Default();
  // Lavender, light or dark (applyTheme in arcla.js; look.ts in the pages).
  static ArclaWindowLook Lavender(bool dark);
  // The look of the window `widget` (null: light). Until there are spaces
  // (milestone 3) the first space, Appearance Auto: light or dark as the
  // browser is, the same answer the pages get from prefers-color-scheme.
  static ArclaWindowLook For(const views::Widget* widget);

  SkColor bg1;
  SkColor bg2;
  // Text and icons.
  SkColor fg;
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

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_WINDOW_BACKGROUND_H_
