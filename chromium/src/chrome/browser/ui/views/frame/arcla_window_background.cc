// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_window_background.h"

#include <algorithm>
#include <cmath>
#include <numbers>

#include "cc/paint/paint_flags.h"
#include "cc/paint/paint_shader.h"
#include "third_party/skia/include/core/SkPoint.h"
#include "third_party/skia/include/core/SkTileMode.h"
#include "ui/gfx/canvas.h"
#include "ui/gfx/geometry/point.h"
#include "ui/gfx/geometry/rect.h"
#include "ui/gfx/geometry/rect_f.h"
#include "ui/gfx/geometry/size.h"
#include "ui/gfx/scoped_canvas.h"

namespace {

// CSS hsl(): hue in degrees, saturation and lightness in percent.
SkColor4f Hsl(float h, float s, float l) {
  s /= 100.0f;
  l /= 100.0f;
  const float a = s * std::min(l, 1.0f - l);
  auto channel = [&](float n) {
    const float k = std::fmod(n + h / 30.0f, 12.0f);
    return l - a * std::max(-1.0f, std::min({k - 3.0f, 9.0f - k, 1.0f}));
  };
  return {channel(0), channel(8), channel(4), 1.0f};
}

// CSS color-mix(in srgb, a, b amount): both opaque.
SkColor4f Mix(const SkColor4f& a, const SkColor4f& b, float amount) {
  return {a.fR + (b.fR - a.fR) * amount, a.fG + (b.fG - a.fG) * amount,
          a.fB + (b.fB - a.fB) * amount, 1.0f};
}

// An ellipse of `colour` fading to nothing at its edge, as CSS draws
// radial-gradient(rx ry at centre, colour, transparent): the colour keeps its
// hue while its opacity falls, which is what interpolating to `transparent`
// does in CSS.
void PaintGlow(gfx::Canvas* canvas,
               const gfx::RectF& area,
               const SkPoint& centre,
               float rx,
               float ry,
               const SkColor4f& colour) {
  if (rx <= 0 || ry <= 0) {
    return;
  }
  const SkColor4f colours[2] = {colour,
                                {colour.fR, colour.fG, colour.fB, 0.0f}};
  cc::PaintFlags flags;
  flags.setShader(cc::PaintShader::MakeRadialGradient(
      SkPoint::Make(0, 0), 1.0f, colours, nullptr, 2, SkTileMode::kClamp));
  // A circle of radius 1 at the origin, stretched into the ellipse by the
  // canvas; `area` is drawn in the stretched coordinates.
  gfx::ScopedCanvas scoped(canvas);
  canvas->sk_canvas()->translate(centre.x(), centre.y());
  canvas->sk_canvas()->scale(rx, ry);
  canvas->DrawRect(gfx::RectF((area.x() - centre.x()) / rx,
                              (area.y() - centre.y()) / ry, area.width() / rx,
                              area.height() / ry),
                   flags);
}

}  // namespace

// static
ArclaWindowLook ArclaWindowLook::Default() {
  // THEMES[0] in arcla.js: { id: "lavender", h: 258, s: 72 }, light.
  const float h = 258, s = 72;
  return {.bg1 = Hsl(h, s * 0.9f, 85).toSkColor(),
          .bg2 = Hsl(h + 28, s * 0.9f, 84).toSkColor(),
          .accent = Hsl(h, std::max(s * 0.8f, 8.0f), 52).toSkColor(),
          .dark = false};
}

void PaintArclaWindowBackground(gfx::Canvas* canvas,
                                const gfx::Point& window_origin,
                                const gfx::Size& window_size,
                                const ArclaWindowLook& look) {
  gfx::Rect clip;
  if (!canvas->GetClipBounds(&clip) || window_size.IsEmpty()) {
    return;
  }
  const gfx::RectF area(clip);
  const float x = window_origin.x();
  const float y = window_origin.y();
  const float w = window_size.width();
  const float h = window_size.height();
  const SkColor4f bg1 = SkColor4f::FromColor(look.bg1);
  const SkColor4f bg2 = SkColor4f::FromColor(look.bg2);
  const SkColor4f accent = SkColor4f::FromColor(look.accent);

  // linear-gradient(155deg, bg1, bg2). The angle is clockwise from "up"; the
  // gradient line goes through the centre and is as long as CSS makes it, so
  // that the corners get exactly the end colours.
  {
    const float angle = 155.0f * std::numbers::pi_v<float> / 180.0f;
    const float dx = std::sin(angle);
    const float dy = -std::cos(angle);
    const float half = (std::abs(w * dx) + std::abs(h * dy)) / 2.0f;
    const SkPoint centre = SkPoint::Make(x + w / 2.0f, y + h / 2.0f);
    const SkPoint points[2] = {
        SkPoint::Make(centre.x() - dx * half, centre.y() - dy * half),
        SkPoint::Make(centre.x() + dx * half, centre.y() + dy * half)};
    const SkColor4f colours[2] = {bg1, bg2};
    cc::PaintFlags flags;
    flags.setShader(cc::PaintShader::MakeLinearGradient(
        points, colours, nullptr, 2, SkTileMode::kClamp));
    canvas->DrawRect(area, flags);
  }

  // radial-gradient(70% 70% at 100% 100%, mix(bg2, accent 18%), transparent)
  PaintGlow(canvas, area, SkPoint::Make(x + w, y + h), 0.7f * w, 0.7f * h,
            Mix(bg2, accent, 0.18f));

  // radial-gradient(90% 60% at 0% 0%, mix(bg1, white or black 35%),
  // transparent), on top.
  PaintGlow(canvas, area, SkPoint::Make(x, y), 0.9f * w, 0.6f * h,
            Mix(bg1, look.dark ? SkColors::kBlack : SkColors::kWhite, 0.35f));
}
