// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_split_drop_view.h"

#include <memory>

#include "base/time/time.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/compositor/layer.h"
#include "ui/compositor/scoped_layer_animation_settings.h"
#include "ui/gfx/animation/tween.h"
#include "ui/gfx/color_palette.h"
#include "ui/gfx/font_list.h"
#include "ui/views/background.h"
#include "ui/views/border.h"
#include "ui/views/controls/label.h"

namespace {
// The page's corners, as the card's.
constexpr float kCornerRadius = 10.0f;
// The two halves of a split: its pages are 8 apart.
constexpr int kGap = 8;
constexpr base::TimeDelta kFadeIn = base::Milliseconds(160);
constexpr base::TimeDelta kAcross = base::Milliseconds(200);
}  // namespace

ArclaSplitDropView::ArclaSplitDropView() {
  SetPaintToLayer();
  layer()->SetFillsBoundsOpaquely(false);
  SetCanProcessEventsWithinSubtree(false);
  SetVisible(false);

  fill_ = AddChildView(std::make_unique<views::View>());
  fill_->SetPaintToLayer();
  fill_->layer()->SetFillsBoundsOpaquely(false);

  for (auto& label : labels_) {
    label = AddChildView(std::make_unique<views::Label>());
    label->SetPaintToLayer();
    label->layer()->SetFillsBoundsOpaquely(false);
    label->SetFontList(gfx::FontList().DeriveWithSizeDelta(2));
    label->SetBorder(views::CreateEmptyBorder(gfx::Insets::VH(6, 12)));
    label->SetBackground(views::CreateRoundedRectBackground(
        SkColorSetA(SK_ColorWHITE, 0xE0), 8));
    label->SetAutoColorReadabilityEnabled(false);
    // (On a layer that is not opaque.)
    label->SetSubpixelRenderingEnabled(false);
    label->SetElideBehavior(gfx::ELIDE_TAIL);
  }
}

ArclaSplitDropView::~ArclaSplitDropView() = default;

gfx::Rect ArclaSplitDropView::Half(int side) const {
  const int half = (width() - kGap) / 2;
  return side == 0 ? gfx::Rect(0, 0, half, height())
                   : gfx::Rect(width() - half, 0, half, height());
}

void ArclaSplitDropView::Show(int side,
                              const std::u16string& dragged,
                              const std::u16string& other,
                              SkColor accent,
                              SkColor text) {
  const bool appearing = !GetVisible();
  const bool moving = !appearing && side != side_;
  side_ = side;
  fill_->SetBackground(views::CreateRoundedRectBackground(
      SkColorSetA(accent, 0.2f * 255), kCornerRadius));
  labels_.at(side)->SetText(dragged);
  labels_.at(1 - side)->SetText(other);
  for (auto& label : labels_) {
    label->SetEnabledColor(text);
  }
  if (appearing) {
    SetVisible(true);
    fill_->SetBoundsRect(Half(side));
    fill_->layer()->SetOpacity(0.0f);
    ui::ScopedLayerAnimationSettings fade(fill_->layer()->GetAnimator());
    fade.SetTransitionDuration(kFadeIn);
    fade.SetTweenType(gfx::Tween::EASE_OUT);
    fill_->layer()->SetOpacity(1.0f);
  } else if (moving) {
    ui::ScopedLayerAnimationSettings across(fill_->layer()->GetAnimator());
    across.SetTransitionDuration(kAcross);
    across.SetTweenType(gfx::Tween::EASE_IN_OUT);
    fill_->SetBoundsRect(Half(side));
  }
  InvalidateLayout();
}

void ArclaSplitDropView::Hide() {
  side_ = -1;
  SetVisible(false);
}

void ArclaSplitDropView::Layout(PassKey) {
  if (side_ < 0) {
    return;
  }
  if (!fill_->layer()->GetAnimator()->is_animating()) {
    fill_->SetBoundsRect(Half(side_));
  }
  for (int i = 0; i < 2; ++i) {
    const gfx::Rect half = Half(i);
    gfx::Size size = labels_.at(i)->GetPreferredSize();
    size.set_width(std::min(size.width(), half.width() - 32));
    gfx::Rect bounds(size);
    bounds.set_x(half.x() + (half.width() - size.width()) / 2);
    bounds.set_y(half.y() + (half.height() - size.height()) / 2);
    labels_.at(i)->SetBoundsRect(bounds);
  }
}

BEGIN_METADATA(ArclaSplitDropView)
END_METADATA
