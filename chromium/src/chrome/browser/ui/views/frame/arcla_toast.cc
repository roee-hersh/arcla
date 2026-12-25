// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_toast.h"

#include <algorithm>
#include <memory>

#include "base/functional/bind.h"
#include "base/time/time.h"
#include "cc/paint/paint_flags.h"
#include "components/vector_icons/vector_icons.h"
#include "third_party/skia/include/core/SkColor.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/base/models/image_model.h"
#include "ui/compositor/layer.h"
#include "ui/compositor/scoped_layer_animation_settings.h"
#include "ui/gfx/animation/tween.h"
#include "ui/gfx/font_list.h"
#include "ui/gfx/canvas.h"
#include "ui/gfx/geometry/transform.h"
#include "ui/gfx/shadow_value.h"
#include "ui/gfx/skia_paint_util.h"
#include "ui/views/controls/image_view.h"
#include "ui/views/controls/label.h"

namespace {
constexpr int kMargin = 10;
constexpr int kPadX = 12;
constexpr int kPadY = 7;
constexpr int kGap = 6;
constexpr int kIcon = 14;
constexpr int kRadius = 9;
constexpr int kRise = 6;
constexpr base::TimeDelta kIn = base::Milliseconds(150);
constexpr base::TimeDelta kOut = base::Milliseconds(200);
constexpr base::TimeDelta kStay = base::Milliseconds(1600);
// Room around the pill for its shadow (0 4px 14px).
constexpr int kShadow = 20;

// The pill with its shadow: the view is kShadow larger on every side.
class Pill : public views::View {
  METADATA_HEADER(Pill, views::View)

 public:
  void SetColor(SkColor color) {
    color_ = color;
    SchedulePaint();
  }

  void OnPaint(gfx::Canvas* canvas) override {
    gfx::RectF pill(GetLocalBounds());
    pill.Inset(kShadow);
    cc::PaintFlags flags;
    flags.setAntiAlias(true);
    flags.setColor(color_);
    flags.setLooper(gfx::CreateShadowDrawLooper(
        {gfx::ShadowValue(gfx::Vector2d(0, 4), 14,
                          SkColorSetA(SK_ColorBLACK, 0.22f * 255))}));
    canvas->DrawRoundRect(pill, kRadius, flags);
  }

 private:
  SkColor color_ = SK_ColorBLACK;
};

BEGIN_METADATA(Pill)
END_METADATA

}  // namespace

ArclaToast::ArclaToast() {
  SetPaintToLayer();
  layer()->SetFillsBoundsOpaquely(false);
  SetCanProcessEventsWithinSubtree(false);
  SetVisible(false);

  pill_ = AddChildView(std::make_unique<Pill>());
  pill_->SetPaintToLayer();
  pill_->layer()->SetFillsBoundsOpaquely(false);
  icon_ = pill_->AddChildView(std::make_unique<views::ImageView>());
  label_ = pill_->AddChildView(std::make_unique<views::Label>());
  label_->SetFontList(gfx::FontList()
                          .DeriveWithSizeDelta(0)
                          .DeriveWithWeight(gfx::Font::Weight::MEDIUM));
  label_->SetAutoColorReadabilityEnabled(false);
  label_->SetSubpixelRenderingEnabled(false);
}

ArclaToast::~ArclaToast() = default;

void ArclaToast::Show(const std::u16string& text,
                      bool dark,
                      const gfx::VectorIcon* icon) {
  const SkColor bg = dark ? SkColorSetRGB(0xF3, 0xF1, 0xF8)
                          : SkColorSetRGB(0x2A, 0x27, 0x30);
  const SkColor fg = dark ? SkColorSetRGB(0x1F, 0x1A, 0x33) : SK_ColorWHITE;
  static_cast<Pill*>(pill_.get())->SetColor(bg);
  icon_->SetImage(
      ui::ImageModel::FromVectorIcon(icon ? *icon : vector_icons::kLinkIcon,
                                     fg, kIcon));
  label_->SetText(text);
  label_->SetEnabledColor(fg);
  shown_ = true;
  SetVisible(true);
  pill_->SetBoundsRect(PillBounds());
  InvalidateLayout();

  // From 6 above, in over 150 ms.
  ui::Layer* layer = pill_->layer();
  layer->GetAnimator()->StopAnimating();
  gfx::Transform above;
  above.Translate(0, -kRise);
  layer->SetOpacity(0.0f);
  layer->SetTransform(above);
  {
    ui::ScopedLayerAnimationSettings in(layer->GetAnimator());
    in.SetTransitionDuration(kIn);
    in.SetTweenType(gfx::Tween::EASE_OUT);
    layer->SetOpacity(1.0f);
    layer->SetTransform(gfx::Transform());
  }
  timer_.Start(FROM_HERE, kStay,
               base::BindOnce(&ArclaToast::Hide, base::Unretained(this)));
}

std::u16string ArclaToast::shown_text() const {
  return shown_ ? std::u16string(label_->GetText()) : std::u16string();
}

void ArclaToast::Hide() {
  shown_ = false;
  ui::Layer* layer = pill_->layer();
  gfx::Transform above;
  above.Translate(0, -kRise);
  ui::ScopedLayerAnimationSettings out(layer->GetAnimator());
  out.SetTransitionDuration(kOut);
  out.SetTweenType(gfx::Tween::EASE_OUT);
  layer->SetOpacity(0.0f);
  layer->SetTransform(above);
}

gfx::Rect ArclaToast::PillBounds() const {
  const gfx::Size text = label_->GetPreferredSize();
  const int height = std::max(text.height(), kIcon) + 2 * kPadY;
  const int width = kPadX + kIcon + kGap + text.width() + kPadX;
  gfx::Rect pill(this->width() - kMargin - width, kMargin, width, height);
  pill.Outset(kShadow);
  return pill;
}

void ArclaToast::Layout(PassKey) {
  const gfx::Rect pill = PillBounds();
  pill_->SetBoundsRect(pill);
  icon_->SetBounds(kShadow + kPadX, (pill.height() - kIcon) / 2, kIcon, kIcon);
  const gfx::Size text = label_->GetPreferredSize();
  label_->SetBounds(kShadow + kPadX + kIcon + kGap,
                    (pill.height() - text.height()) / 2, text.width(),
                    text.height());
}

BEGIN_METADATA(ArclaToast)
END_METADATA
