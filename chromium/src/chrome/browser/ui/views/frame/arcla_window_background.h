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
class Size;
}  // namespace gfx

// The colours of the space on screen, as arcla.js's applyTheme makes them.
struct ArclaWindowLook {
  // Lavender, light: the first space's look.
  static ArclaWindowLook Default();

  SkColor bg1;
  SkColor bg2;
  SkColor accent;
  bool dark = false;
};

// Paints Arcla's window background, the same three layers as the Firefox
// build's `:root > body` rule in arcla.css:
//
//   radial-gradient(90% 60% at 0% 0%, mix(bg1, white|black 35%), transparent),
//   radial-gradient(70% 70% at 100% 100%, mix(bg2, accent 18%), transparent),
//   linear-gradient(155deg, bg1, bg2)
//
// over a window of `window_size` whose top left corner is at `window_origin`
// in the canvas's coordinates. Every view that shows a piece of the window's
// background calls this with its own offset, so the pieces are one picture.
void PaintArclaWindowBackground(gfx::Canvas* canvas,
                                const gfx::Point& window_origin,
                                const gfx::Size& window_size,
                                const ArclaWindowLook& look);

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_WINDOW_BACKGROUND_H_
