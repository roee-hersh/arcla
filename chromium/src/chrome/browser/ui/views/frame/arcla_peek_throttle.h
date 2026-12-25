// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PEEK_THROTTLE_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PEEK_THROTTLE_H_

#include "content/public/browser/navigation_throttle.h"

namespace content {
class NavigationThrottleRegistry;
}  // namespace content

// Peek (docs/firefox-design.md, "Peek"): in a favorite, a pinned row or a
// row in a folder, a plain click on a link to another site opens it in Peek
// over that tab instead of leaving the tab's site (while the setting says
// Peek). A link to the same site opens in place, as before.
class ArclaPeekThrottle : public content::NavigationThrottle {
 public:
  static void MaybeCreateAndAdd(content::NavigationThrottleRegistry& registry);

  explicit ArclaPeekThrottle(content::NavigationThrottleRegistry& registry);
  ArclaPeekThrottle(const ArclaPeekThrottle&) = delete;
  ArclaPeekThrottle& operator=(const ArclaPeekThrottle&) = delete;
  ~ArclaPeekThrottle() override;

  // content::NavigationThrottle:
  ThrottleCheckResult WillStartRequest() override;
  const char* GetNameForLogging() override;
};

// The same rows in every window (ui/webui/arcla/arcla_windows.h): a row's
// placeholder, a tab whose page is open in another window, never loads. Its
// page is brought over instead when it is chosen.
class ArclaPlaceholderThrottle : public content::NavigationThrottle {
 public:
  static void MaybeCreateAndAdd(content::NavigationThrottleRegistry& registry);

  explicit ArclaPlaceholderThrottle(
      content::NavigationThrottleRegistry& registry);
  ArclaPlaceholderThrottle(const ArclaPlaceholderThrottle&) = delete;
  ArclaPlaceholderThrottle& operator=(const ArclaPlaceholderThrottle&) = delete;
  ~ArclaPlaceholderThrottle() override;

  // content::NavigationThrottle:
  ThrottleCheckResult WillStartRequest() override;
  const char* GetNameForLogging() override;
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PEEK_THROTTLE_H_
