// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_TOAST_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_TOAST_H_

#include <string>

#include "base/memory/raw_ptr.h"
#include "base/timer/timer.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/views/view.h"

namespace views {
class ImageView;
class Label;
}  // namespace views

// A small note in the top corner of the page that goes away by itself (the
// Firefox build's #arcla-toast: "Copied link"). It takes no clicks and no
// focus. Dark on a light window, light on a dark one; 10 from the page's top
// and its end; in over 150 ms from 6 above, gone after 1.6 s.
namespace gfx {
struct VectorIcon;
}  // namespace gfx

class ArclaToast : public views::View {
  METADATA_HEADER(ArclaToast, views::View)

 public:
  ArclaToast();
  ArclaToast(const ArclaToast&) = delete;
  ArclaToast& operator=(const ArclaToast&) = delete;
  ~ArclaToast() override;

  // `dark`: the window's colours are dark. `icon`: before the words (the
  // link's by default).
  void Show(const std::u16string& text,
            bool dark,
            const gfx::VectorIcon* icon = nullptr);
  // What it says while it is shown; empty otherwise.
  std::u16string shown_text() const;

  // views::View:
  void Layout(PassKey) override;

 private:
  void Hide();
  gfx::Rect PillBounds() const;

  raw_ptr<views::View> pill_ = nullptr;
  raw_ptr<views::ImageView> icon_ = nullptr;
  raw_ptr<views::Label> label_ = nullptr;
  base::OneShotTimer timer_;
  bool shown_ = false;
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_TOAST_H_
