// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_BOOSTS_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_BOOSTS_H_

#include <string>

#include "base/functional/callback.h"
#include "base/memory/weak_ptr.h"
#include "base/timer/timer.h"
#include "base/values.h"
#include "content/public/browser/navigation_throttle.h"

class Profile;

namespace content {
class NavigationThrottleRegistry;
class WebContents;
}  // namespace content

// Boosts (docs/firefox-design.md, "Boosts"; arcla/boosts.h): hands a page its
// site's Boosts, as a user stylesheet, with the response it is made from, so
// the page is never seen without them. Every frame gets those of its own
// origin, in every kind of window. Nothing is run in the page.
class ArclaBoostsThrottle : public content::NavigationThrottle {
 public:
  static void MaybeCreateAndAdd(content::NavigationThrottleRegistry& registry);

  explicit ArclaBoostsThrottle(content::NavigationThrottleRegistry& registry);
  ArclaBoostsThrottle(const ArclaBoostsThrottle&) = delete;
  ArclaBoostsThrottle& operator=(const ArclaBoostsThrottle&) = delete;
  ~ArclaBoostsThrottle() override;

  // content::NavigationThrottle:
  ThrottleCheckResult WillProcessResponse() override;
  const char* GetNameForLogging() override;
};

// Zap on one page, from when it is made until it is destroyed: an element
// clicked on the page is handed to `picked` as a selector, as the page's
// process gave it (to be checked before it is kept). `ended` is run once
// when Zap was ended on the page (Esc or Done there: true) or the page went
// elsewhere (false); nothing is run when this is destroyed first. Only the
// page's main document.
class ArclaZap {
 public:
  using Picked = base::RepeatingCallback<void(const std::string& selector)>;
  using Ended = base::OnceCallback<void(bool by_person)>;

  ArclaZap(content::WebContents* contents, Picked picked, Ended ended);
  ArclaZap(const ArclaZap&) = delete;
  ArclaZap& operator=(const ArclaZap&) = delete;
  ~ArclaZap();

  content::WebContents* contents() { return contents_.get(); }

 private:
  void Take();
  void Took(base::Value result);

  base::WeakPtr<content::WebContents> contents_;
  Picked picked_;
  Ended ended_;
  base::RepeatingTimer timer_;
  base::WeakPtrFactory<ArclaZap> weak_factory_{this};
};

namespace arcla_boosts {

// The Boosts changed: the pages open in the profile's windows (its private
// windows too) get their site's as they are now.
void Refresh(Profile* profile);
// The same for one page (and its frames).
void Refresh(content::WebContents* contents);

}  // namespace arcla_boosts

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_BOOSTS_H_
