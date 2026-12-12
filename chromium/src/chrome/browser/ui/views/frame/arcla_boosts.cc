// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_boosts.h"

#include <memory>
#include <string>
#include <utility>

#include "base/functional/bind.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/boosts.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface_iterator.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_peek_view.h"
#include "chrome/browser/ui/views/frame/arcla_zap_script.h"
#include "chrome/common/chrome_isolated_world_ids.h"
#include "chrome/common/chrome_render_frame.mojom.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/navigation_throttle_registry.h"
#include "content/public/browser/render_frame_host.h"
#include "content/public/browser/web_contents.h"
#include "mojo/public/cpp/bindings/associated_remote.h"
#include "third_party/blink/public/common/associated_interfaces/associated_interface_provider.h"
#include "url/gurl.h"

namespace {

void Send(content::RenderFrameHost* frame,
          const GURL& url,
          const std::string& css,
          bool now) {
  mojo::AssociatedRemote<chrome::mojom::ChromeRenderFrame> remote;
  frame->GetRemoteAssociatedInterfaces()->GetInterface(&remote);
  remote->SetArclaBoost(arcla::BoostOriginOf(url), css, now);
}

// How often the browser asks the page what was picked.
constexpr base::TimeDelta kZapTake = base::Milliseconds(120);
// (A page's process says what was picked: no more than this at a time.)
constexpr size_t kZapMaxPicks = 50;

PrefService* PrefsOf(content::WebContents* contents) {
  // A private window's pages get the Boosts made in normal windows: its
  // profile reads the same preferences.
  return Profile::FromBrowserContext(contents->GetBrowserContext())
      ->GetPrefs();
}

}  // namespace

// static
void ArclaBoostsThrottle::MaybeCreateAndAdd(
    content::NavigationThrottleRegistry& registry) {
  content::NavigationHandle& handle = registry.GetNavigationHandle();
  if (!handle.IsSameDocument() &&
      !arcla::BoostOriginOf(handle.GetURL()).empty()) {
    registry.AddThrottle(std::make_unique<ArclaBoostsThrottle>(registry));
  }
}

ArclaBoostsThrottle::ArclaBoostsThrottle(
    content::NavigationThrottleRegistry& registry)
    : content::NavigationThrottle(registry) {}

ArclaBoostsThrottle::~ArclaBoostsThrottle() = default;

content::NavigationThrottle::ThrottleCheckResult
ArclaBoostsThrottle::WillProcessResponse() {
  content::NavigationHandle* handle = navigation_handle();
  content::RenderFrameHost* frame = handle->GetRenderFrameHost();
  // (After redirects: the address the page will have.)
  const std::string css = frame && handle->GetWebContents()
                              ? arcla::BoostSheetFor(
                                    PrefsOf(handle->GetWebContents()),
                                    handle->GetURL())
                              : std::string();
  if (!css.empty()) {
    // For the document about to be made in the frame, not the one shown.
    Send(frame, handle->GetURL(), css, /*now=*/false);
  }
  return PROCEED;
}

const char* ArclaBoostsThrottle::GetNameForLogging() {
  return "ArclaBoostsThrottle";
}

ArclaZap::ArclaZap(content::WebContents* contents, Picked picked, Ended ended)
    : contents_(contents->GetWeakPtr()),
      picked_(std::move(picked)),
      ended_(std::move(ended)) {
  contents->GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
      kArclaZapStart, base::NullCallback(), ISOLATED_WORLD_ID_CHROME_INTERNAL);
  timer_.Start(FROM_HERE, kZapTake,
               base::BindRepeating(&ArclaZap::Take, base::Unretained(this)));
}

ArclaZap::~ArclaZap() {
  if (contents_ && contents_->GetPrimaryMainFrame()->IsRenderFrameLive()) {
    contents_->GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
        kArclaZapEnd, base::NullCallback(), ISOLATED_WORLD_ID_CHROME_INTERNAL);
  }
}

void ArclaZap::Take() {
  if (!contents_ || !contents_->GetPrimaryMainFrame()->IsRenderFrameLive()) {
    timer_.Stop();
    if (ended_) {
      std::move(ended_).Run(false);
    }
    return;
  }
  contents_->GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
      kArclaZapTake,
      base::BindOnce(&ArclaZap::Took, weak_factory_.GetWeakPtr()),
      ISOLATED_WORLD_ID_CHROME_INTERNAL);
}

void ArclaZap::Took(base::Value result) {
  if (!ended_) {
    return;
  }
  const base::DictValue* dict = result.GetIfDict();
  if (!dict) {
    // Not in this document any more.
    timer_.Stop();
    std::move(ended_).Run(false);
    return;
  }
  // (`this` may be destroyed by either callback.)
  base::WeakPtr<ArclaZap> alive = weak_factory_.GetWeakPtr();
  if (const base::ListValue* picks = dict->FindList("picks")) {
    size_t taken = 0;
    for (const base::Value& pick : *picks) {
      if (!pick.is_string() || ++taken > kZapMaxPicks) {
        break;
      }
      picked_.Run(pick.GetString());
      if (!alive) {
        return;
      }
    }
  }
  if (dict->FindBool("ended").value_or(false)) {
    timer_.Stop();
    std::move(ended_).Run(true);
  }
}

namespace arcla_boosts {

void Refresh(content::WebContents* contents) {
  if (!contents) {
    return;
  }
  PrefService* prefs = PrefsOf(contents);
  contents->ForEachRenderFrameHost([prefs](content::RenderFrameHost* frame) {
    if (frame->IsRenderFrameLive() && frame->IsActive()) {
      const GURL& url = frame->GetLastCommittedURL();
      Send(frame, url, arcla::BoostSheetFor(prefs, url), /*now=*/true);
    }
  });
}

void Refresh(Profile* profile) {
  Profile* original = profile->GetOriginalProfile();
  ForEachCurrentBrowserWindowInterfaceOrderedByActivation(
      [original](BrowserWindowInterface* browser) {
        if (browser->GetProfile()->GetOriginalProfile() != original) {
          return true;
        }
        TabStripModel* model = browser->GetTabStripModel();
        for (int i = 0; i < model->count(); ++i) {
          Refresh(model->GetWebContentsAt(i));
        }
        if (ArclaPeekView* peek = ArclaPeekView::For(browser);
            peek && peek->IsOpen()) {
          Refresh(peek->contents());
        }
        return true;
      });
}

}  // namespace arcla_boosts
