// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PLACEHOLDER_VIEW_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PLACEHOLDER_VIEW_H_

#include <string>

#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/base/models/image_model.h"
#include "ui/views/view.h"

namespace views {
class ImageView;
class Label;
class MdTextButton;
}  // namespace views

// Over the page, as Arc's window content placeholder: the tab on screen is
// open in another window (the same rows are in every window,
// ui/webui/arcla/arcla_windows.h). The row's icon and title, a line that it
// is open in another window, and a button, its middle at the middle of the
// page, that brings it here.
class ArclaPlaceholderView : public views::View {
  METADATA_HEADER(ArclaPlaceholderView, views::View)

 public:
  ArclaPlaceholderView();
  ArclaPlaceholderView(const ArclaPlaceholderView&) = delete;
  ArclaPlaceholderView& operator=(const ArclaPlaceholderView&) = delete;
  ~ArclaPlaceholderView() override;

  void Show(const ui::ImageModel& icon,
            const std::u16string& title,
            base::RepeatingClosure bring_here);
  void Hide();
  bool shown() const { return GetVisible(); }

  // views::View:
  void Layout(PassKey) override;
  void OnPaint(gfx::Canvas* canvas) override;
  void OnThemeChanged() override;

 private:
  void OnBring();
  // Light or dark as the window's colours are (the space's Appearance).
  void UpdateColors();

  raw_ptr<views::ImageView> icon_ = nullptr;
  raw_ptr<views::Label> title_ = nullptr;
  raw_ptr<views::Label> line_ = nullptr;
  raw_ptr<views::MdTextButton> button_ = nullptr;
  base::RepeatingClosure bring_here_;
  bool dark_ = false;
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PLACEHOLDER_VIEW_H_
