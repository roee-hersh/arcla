// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_LITTLE_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_LITTLE_H_

#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/views/controls/webview/webview.h"

class BrowserView;
class BrowserWindowInterface;
class GURL;
class Profile;

// Little Arcla (docs/firefox-design.md, "Little Arcla and links from other
// apps"): a small window of its own, without the sidebar, for a link another
// app hands to Arcla. It is one of the browser's popup windows (so the
// browser keeps it out of tab moves and sends its new tabs to a main window)
// with a bar of Arcla's own in place of the popup's address line.

// The bar: the page's icon and address, and the button that moves the page
// into a space (chrome://arcla/little.html).
class ArclaLittleBar : public views::WebView {
  METADATA_HEADER(ArclaLittleBar, views::WebView)

 public:
  static constexpr int kHeight = 36;

  explicit ArclaLittleBar(BrowserView* browser_view);
  ArclaLittleBar(const ArclaLittleBar&) = delete;
  ArclaLittleBar& operator=(const ArclaLittleBar&) = delete;
  ~ArclaLittleBar() override;
};

namespace arcla_little {

// Opens a Little Arcla on `url`; empty, with its address box ready (the
// quick search).
BrowserWindowInterface* Open(Profile* profile, const GURL& url);

// Makes a popup window a Little Arcla (a new one, or one put back with the
// session).
void Mark(BrowserWindowInterface* browser, bool quick);

// The main window a Little Arcla belongs to: the one used last. Null with
// none open.
BrowserWindowInterface* MainWindow(Profile* profile);

// For arcla::SetLittleOpener: a Little Arcla for the main window with this
// session id.
void OpenFromMain(int main_window_id, const GURL& url);

}  // namespace arcla_little

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_LITTLE_H_
