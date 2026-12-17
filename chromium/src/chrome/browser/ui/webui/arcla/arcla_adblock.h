// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ADBLOCK_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ADBLOCK_H_

#include "base/memory/raw_ptr.h"

class BrowserWindowInterface;

// The ad blocker that comes with Arcla, in one window
// (docs/firefox-design.md, "Ad blocker"): the line "Block Ads and Trackers"
// of the sidebar's menu, which turns the extension off and on as its switch
// on the Extensions page does. As in Arc it has no button of its own: its
// panel is in the extensions menu, like any extension's.
class ArclaAdblock {
 public:
  // What the sidebar's menu says.
  enum class Presence {
    kNone,     // this build has none and the profile never had one: no line
    kOn,       // ticked
    kOff,      // not ticked
    kRemoved,  // "(uBlock Origin Lite was removed)", greyed
  };

  explicit ArclaAdblock(BrowserWindowInterface* browser);
  ArclaAdblock(const ArclaAdblock&) = delete;
  ArclaAdblock& operator=(const ArclaAdblock&) = delete;
  ~ArclaAdblock();

  Presence presence() const;
  // The menu's line: off, or on again.
  void SetOn(bool on);

 private:
  raw_ptr<BrowserWindowInterface> browser_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ADBLOCK_H_
