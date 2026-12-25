// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_split_drop_view.h"

#include <algorithm>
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
  if (count_ == 2 && !stacked_) {
    const int half = (width() - kGap) / 2;
    return side == 0 ? gfx::Rect(0, 0, half, height())
                     : gfx::Rect(width() - half, 0, half, height());
  }
  // Equal panes, kGap apart, along the split's way.
  const int length = stacked_ ? height() : width();
  const int pane = (length - (count_ - 1) * kGap) / count_;
  const int start = side * (pane + kGap);
  const int size = side == count_ - 1 ? length - start : pane;
  return stacked_ ? gfx::Rect(0, start, width(), size)
                  : gfx::Rect(start, 0, size, height());
}

void ArclaSplitDropView::Show(int side,
                              const std::vector<std::u16string>& names,
                              bool stacked,
                              SkColor accent,
                              SkColor text) {
  const int count = std::clamp(static_cast<int>(names.size()), 2,
                               static_cast<int>(labels_.size()));
  side = std::clamp(side, 0, count - 1);
  const bool appearing = !GetVisible();
  const bool moving = !appearing && (side != side_ || count != count_ ||
                                     stacked != stacked_);
  side_ = side;
  count_ = count;
  stacked_ = stacked;
  fill_->SetBackground(views::CreateRoundedRectBackground(
      SkColorSetA(accent, 0.2f * 255), kCornerRadius));
  for (size_t i = 0; i < labels_.size(); ++i) {
    const bool used = static_cast<int>(i) < count;
    labels_[i]->SetVisible(used);
    labels_[i]->SetText(used ? names[i] : std::u16string());
    labels_[i]->SetEnabledColor(text);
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
  for (int i = 0; i < count_; ++i) {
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
