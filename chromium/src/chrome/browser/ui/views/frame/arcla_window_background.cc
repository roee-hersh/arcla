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
#include "third_party/skia/include/core/SkClipOp.h"
#include "third_party/skia/include/core/SkPoint.h"
#include "third_party/skia/include/core/SkRRect.h"
#include "third_party/skia/include/core/SkRect.h"
#include "third_party/skia/include/core/SkTileMode.h"
#include "chrome/browser/arcla/spaces.h"
#include "components/sessions/core/session_id.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "components/prefs/pref_service.h"
#include "ui/color/color_id.h"
#include "ui/color/color_provider.h"
#include "ui/gfx/color_utils.h"
#include "ui/gfx/canvas.h"
#include "ui/gfx/geometry/point.h"
#include "ui/gfx/geometry/rect.h"
#include "ui/gfx/geometry/rect_f.h"
#include "ui/gfx/geometry/size.h"
#include "ui/gfx/scoped_canvas.h"
#include "ui/gfx/shadow_value.h"
#include "ui/gfx/skia_paint_util.h"
#include "ui/views/widget/widget.h"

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

}  // namespace

// static
ArclaWindowLook ArclaWindowLook::Default() {
  return Of(arcla::kColours[0].h, arcla::kColours[0].s, /*dark=*/false);
}

// static
ArclaWindowLook ArclaWindowLook::Of(float h, float s, bool dark) {
  if (dark) {
    return {.bg1 = Hsl(h, s * 0.42f, 19).toSkColor(),
            .bg2 = Hsl(h + 26, s * 0.46f, 13).toSkColor(),
            .fg = Hsl(h, 35, 96).toSkColor(),
            .accent = Hsl(h, std::max(s * 0.8f, 8.0f), 56).toSkColor(),
            .dark = true};
  }
  return {.bg1 = Hsl(h, s * 0.9f, 85).toSkColor(),
          .bg2 = Hsl(h + 28, s * 0.9f, 84).toSkColor(),
          .fg = Hsl(h, 29, 19).toSkColor(),
          .accent = Hsl(h, std::max(s * 0.8f, 8.0f), 52).toSkColor(),
          .dark = false};
}

// static
ArclaWindowLook ArclaWindowLook::For(BrowserWindowInterface* browser,
                                     const views::Widget* widget) {
  // The widget's colour mode (its key is not public): its colours are a dark
  // set exactly when the mode is dark.
  const ui::ColorProvider* colours = widget ? widget->GetColorProvider() : nullptr;
  const bool dark =
      colours && color_utils::IsDark(colours->GetColor(ui::kColorPrimaryBackground));
  std::string color = arcla::kColours[0].id;
  if (browser) {
    const std::string active =
        arcla::ActiveSpace(browser->GetSessionID().id());
    for (const arcla::Space& space :
         arcla::LoadSpaces(browser->GetProfile()->GetPrefs())) {
      if (space.id == active) {
        color = space.color;
      }
    }
  }
  const arcla::Colour& c = arcla::ColourOf(color);
  return Of(c.h, c.s, dark);
}

void PaintArclaWindowBackground(gfx::Canvas* canvas,
                                const gfx::Point& window_origin,
                                const gfx::Size& window_size,
                                const ArclaWindowLook& look) {
  gfx::Rect clip;
  if (!canvas->GetClipBounds(&clip) || window_size.IsEmpty()) {
    return;
  }
  const float w = window_size.width();
  const float h = window_size.height();

  // linear-gradient(172deg, bg1, bg2). The angle is clockwise from "up"; the
  // gradient line goes through the centre and is as long as CSS makes it, so
  // that the corners get exactly the end colours.
  const float angle = 172.0f * std::numbers::pi_v<float> / 180.0f;
  const float dx = std::sin(angle);
  const float dy = -std::cos(angle);
  const float half = (std::abs(w * dx) + std::abs(h * dy)) / 2.0f;
  const SkPoint centre = SkPoint::Make(window_origin.x() + w / 2.0f,
                                       window_origin.y() + h / 2.0f);
  const SkPoint points[2] = {
      SkPoint::Make(centre.x() - dx * half, centre.y() - dy * half),
      SkPoint::Make(centre.x() + dx * half, centre.y() + dy * half)};
  const SkColor4f colours[2] = {SkColor4f::FromColor(look.bg1),
                                SkColor4f::FromColor(look.bg2)};
  cc::PaintFlags flags;
  flags.setShader(cc::PaintShader::MakeLinearGradient(
      points, colours, nullptr, 2, SkTileMode::kClamp));
  canvas->DrawRect(gfx::RectF(clip), flags);
}

void PaintArclaPageShadow(gfx::Canvas* canvas,
                          const gfx::RectF& card,
                          float radius) {
  if (card.IsEmpty()) {
    return;
  }
  const SkRRect shape =
      SkRRect::MakeRectXY(SkRect::MakeXYWH(card.x(), card.y(), card.width(), card.height()), radius, radius);
  gfx::ScopedCanvas scoped(canvas);
  canvas->sk_canvas()->clipRRect(shape, SkClipOp::kDifference,
                                 /*do_anti_alias=*/true);

  // 0 2px 10px rgba(0, 0, 0, 0.12).
  cc::PaintFlags shadow;
  shadow.setAntiAlias(true);
  shadow.setColor(SK_ColorBLACK);
  shadow.setLooper(gfx::CreateShadowDrawLooper(
      {gfx::ShadowValue(gfx::Vector2d(0, 2), 10, SkColorSetA(SK_ColorBLACK, 31))}));
  canvas->sk_canvas()->drawRRect(shape, shadow);

  // 0 0 0 0.5px rgba(0, 0, 0, 0.14): half a pixel of ring, drawn as a line
  // 1 px wide at half the strength, centred half a pixel out.
  SkRRect ring = shape;
  ring.outset(0.5f, 0.5f);
  cc::PaintFlags line;
  line.setAntiAlias(true);
  line.setStyle(cc::PaintFlags::kStroke_Style);
  line.setStrokeWidth(1.0f);
  line.setColor(SkColorSetA(SK_ColorBLACK, 18));
  canvas->sk_canvas()->drawRRect(ring, line);
}

void PaintArclaAiShadow(gfx::Canvas* canvas,
                        const gfx::RectF& card,
                        float radius,
                        const ArclaWindowLook& look) {
  if (card.IsEmpty()) {
    return;
  }
  const SkRRect shape = SkRRect::MakeRectXY(
      SkRect::MakeXYWH(card.x(), card.y(), card.width(), card.height()),
      radius, radius);
  gfx::ScopedCanvas scoped(canvas);
  canvas->sk_canvas()->clipRRect(shape, SkClipOp::kDifference,
                                 /*do_anti_alias=*/true);
  gfx::ShadowValues shadows;
  if (look.dark) {
    shadows.emplace_back(gfx::Vector2d(0, 14), 34,
                         SkColorSetA(SK_ColorBLACK, 140));
  } else {
    // mix(accent, black, 0.65).
    const SkColor shade =
        color_utils::AlphaBlend(SK_ColorBLACK, look.accent, 0.65f);
    shadows.emplace_back(gfx::Vector2d(0, 1), 2, SkColorSetA(shade, 26));
    shadows.emplace_back(gfx::Vector2d(0, 14), 34, SkColorSetA(shade, 51));
  }
  cc::PaintFlags shadow;
  shadow.setAntiAlias(true);
  shadow.setColor(SK_ColorBLACK);
  shadow.setLooper(gfx::CreateShadowDrawLooper(shadows));
  canvas->sk_canvas()->drawRRect(shape, shadow);
}
