// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_placeholder_view.h"

#include <algorithm>
#include <memory>
#include <utility>

#include "base/functional/bind.h"
#include "cc/paint/paint_flags.h"
#include "third_party/skia/include/core/SkColor.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/color/color_id.h"
#include "ui/color/color_provider.h"
#include "ui/compositor/layer.h"
#include "ui/gfx/canvas.h"
#include "ui/gfx/color_utils.h"
#include "ui/gfx/font_list.h"
#include "ui/gfx/geometry/rect_f.h"
#include "ui/gfx/text_constants.h"
#include "ui/views/controls/button/md_text_button.h"
#include "ui/views/controls/image_view.h"
#include "ui/views/controls/label.h"

namespace {
// The page card's corners.
constexpr int kRadius = 10;
constexpr int kIcon = 32;
constexpr int kGap = 12;
constexpr int kLineGap = 4;
constexpr int kButtonGap = 18;
constexpr int kMaxTextWidth = 420;
}  // namespace

ArclaPlaceholderView::ArclaPlaceholderView() {
  // (Over the pages, which are on layers of their own.)
  SetPaintToLayer();
  layer()->SetFillsBoundsOpaquely(false);
  SetVisible(false);
  icon_ = AddChildView(std::make_unique<views::ImageView>());
  title_ = AddChildView(std::make_unique<views::Label>());
  title_->SetFontList(gfx::FontList()
                          .DeriveWithSizeDelta(3)
                          .DeriveWithWeight(gfx::Font::Weight::SEMIBOLD));
  title_->SetElideBehavior(gfx::ELIDE_TAIL);
  title_->SetAutoColorReadabilityEnabled(false);
  // (On a layer that is not opaque.)
  title_->SetSubpixelRenderingEnabled(false);
  line_ = AddChildView(std::make_unique<views::Label>(
      u"This tab is open in another window."));
  line_->SetAutoColorReadabilityEnabled(false);
  line_->SetSubpixelRenderingEnabled(false);
  button_ = AddChildView(std::make_unique<views::MdTextButton>(
      base::BindRepeating(&ArclaPlaceholderView::OnBring,
                          base::Unretained(this)),
      u"Bring It Here"));
  button_->SetStyle(ui::ButtonStyle::kProminent);
}

ArclaPlaceholderView::~ArclaPlaceholderView() = default;

void ArclaPlaceholderView::Show(const ui::ImageModel& icon,
                                const std::u16string& title,
                                base::RepeatingClosure bring_here) {
  bring_here_ = std::move(bring_here);
  icon_->SetImage(icon);
  icon_->SetImageSize(gfx::Size(kIcon, kIcon));
  icon_->SetVisible(!icon.IsEmpty());
  title_->SetText(title);
  SetVisible(true);
  UpdateColors();
  InvalidateLayout();
  SchedulePaint();
}

void ArclaPlaceholderView::Hide() {
  bring_here_.Reset();
  SetVisible(false);
}

void ArclaPlaceholderView::OnBring() {
  if (bring_here_) {
    // (It may hide this view, and the callback with it.)
    base::RepeatingClosure bring = bring_here_;
    bring.Run();
  }
}

void ArclaPlaceholderView::UpdateColors() {
  const ui::ColorProvider* colors = GetColorProvider();
  dark_ = colors &&
          color_utils::IsDark(colors->GetColor(ui::kColorPrimaryBackground));
  const SkColor text = dark_ ? SkColorSetRGB(0xF3, 0xF1, 0xF8)
                             : SkColorSetRGB(0x1F, 0x1A, 0x33);
  title_->SetEnabledColor(text);
  line_->SetEnabledColor(SkColorSetA(text, 0xA0));
  SchedulePaint();
}

void ArclaPlaceholderView::OnThemeChanged() {
  views::View::OnThemeChanged();
  UpdateColors();
}

void ArclaPlaceholderView::OnPaint(gfx::Canvas* canvas) {
  cc::PaintFlags flags;
  flags.setAntiAlias(true);
  flags.setColor(dark_ ? SkColorSetRGB(0x2A, 0x27, 0x30) : SK_ColorWHITE);
  canvas->DrawRoundRect(gfx::RectF(GetLocalBounds()), kRadius, flags);
}

void ArclaPlaceholderView::Layout(PassKey) {
  // The button's middle is the page's middle; the rest stands above it.
  const gfx::Size button = button_->GetPreferredSize();
  const int cx = width() / 2;
  const int cy = height() / 2;
  button_->SetBounds(cx - button.width() / 2, cy - button.height() / 2,
                     button.width(), button.height());
  int bottom = button_->y() - kButtonGap;
  const int text_width = std::min(kMaxTextWidth, std::max(0, width() - 40));
  const gfx::Size line = line_->GetPreferredSize();
  const int line_width = std::min(line.width(), text_width);
  line_->SetBounds(cx - line_width / 2, bottom - line.height(), line_width,
                   line.height());
  bottom = line_->y() - kLineGap;
  const gfx::Size title = title_->GetPreferredSize();
  const int title_width = std::min(title.width(), text_width);
  title_->SetBounds(cx - title_width / 2, bottom - title.height(),
                    title_width, title.height());
  bottom = title_->y() - kGap;
  icon_->SetBounds(cx - kIcon / 2, bottom - kIcon, kIcon, kIcon);
}

BEGIN_METADATA(ArclaPlaceholderView)
END_METADATA
