// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SPLIT_DROP_VIEW_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SPLIT_DROP_VIEW_H_

#include <array>
#include <string>
#include <vector>

#include "base/memory/raw_ptr.h"
#include "third_party/skia/include/core/SkColor.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/views/view.h"

namespace views {
class Label;
}  // namespace views

// A tab dragged from the sidebar over the page (docs/firefox-design.md,
// "Split view", "On the page"): the split it would make there. The half under
// the pointer is filled softly in the space's accent (20%, in over 160 ms,
// across to the other half in 200 ms), and each half names its tab. Over a
// split of two or three, the split it would join: a pane for each tab, side
// by side or stacked as the split is, the dragged tab's lit. Over the page,
// under nothing that takes the pointer.
class ArclaSplitDropView : public views::View {
  METADATA_HEADER(ArclaSplitDropView, views::View)

 public:
  ArclaSplitDropView();
  ArclaSplitDropView(const ArclaSplitDropView&) = delete;
  ArclaSplitDropView& operator=(const ArclaSplitDropView&) = delete;
  ~ArclaSplitDropView() override;

  // `names`: each pane's tab, in order (two to four); `side`: the pane lit
  // (the dragged tab's). `stacked`: the panes one above another.
  void Show(int side,
            const std::vector<std::u16string>& names,
            bool stacked,
            SkColor accent,
            SkColor text);
  void Hide();
  // The pane lit, or -1.
  int side() const { return side_; }

  // views::View:
  void Layout(PassKey) override;

 private:
  gfx::Rect Half(int side) const;

  raw_ptr<views::View> fill_ = nullptr;
  std::array<raw_ptr<views::Label>, 4> labels_ = {nullptr, nullptr, nullptr,
                                                  nullptr};
  int side_ = -1;
  int count_ = 2;
  bool stacked_ = false;
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SPLIT_DROP_VIEW_H_
