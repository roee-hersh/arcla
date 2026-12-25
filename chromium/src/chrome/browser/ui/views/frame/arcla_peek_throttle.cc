// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_peek_throttle.h"

#include <memory>

#include "base/functional/bind.h"
#include "base/task/sequenced_task_runner.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_peek_view.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/navigation_throttle_registry.h"
#include "content/public/browser/web_contents.h"
#include "ui/base/page_transition_types.h"

// static
void ArclaPeekThrottle::MaybeCreateAndAdd(
    content::NavigationThrottleRegistry& registry) {
  content::NavigationHandle& handle = registry.GetNavigationHandle();
  if (handle.IsInPrimaryMainFrame() && handle.IsRendererInitiated() &&
      handle.HasUserGesture() && !handle.IsSameDocument()) {
    registry.AddThrottle(std::make_unique<ArclaPeekThrottle>(registry));
  }
}

ArclaPeekThrottle::ArclaPeekThrottle(
    content::NavigationThrottleRegistry& registry)
    : content::NavigationThrottle(registry) {}

ArclaPeekThrottle::~ArclaPeekThrottle() = default;

content::NavigationThrottle::ThrottleCheckResult
ArclaPeekThrottle::WillStartRequest() {
  content::NavigationHandle* handle = navigation_handle();
  content::WebContents* contents = handle->GetWebContents();
  if (!ui::PageTransitionCoreTypeIs(handle->GetPageTransition(),
                                    ui::PAGE_TRANSITION_LINK) ||
      handle->IsPost() || !ArclaPeekView::WantsInPlace(contents,
                                                       handle->GetURL())) {
    return PROCEED;
  }
  // The tab stays where it is; the link opens in Peek over it.
  tabs::TabInterface* from = tabs::TabInterface::MaybeGetFromContents(contents);
  BrowserWindowInterface* browser =
      from ? from->GetBrowserWindowInterface() : nullptr;
  if (browser) {
    tabs::TabHandle tab = from->GetHandle();
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE,
        base::BindOnce(
            [](base::WeakPtr<BrowserWindowInterface> browser, tabs::TabHandle tab, GURL url,
               content::Referrer referrer) {
              ArclaPeekView* peek = browser ? ArclaPeekView::For(browser.get())
                                            : nullptr;
              if (peek && tab.Get()) {
                peek->Open(url, tab.Get(), referrer);
              }
            },
            browser->GetWeakPtr(), tab, handle->GetURL(),
            content::Referrer(handle->GetReferrer())));
    return CANCEL_AND_IGNORE;
  }
  return PROCEED;
}

const char* ArclaPeekThrottle::GetNameForLogging() {
  return "ArclaPeekThrottle";
}

// static
void ArclaPlaceholderThrottle::MaybeCreateAndAdd(
    content::NavigationThrottleRegistry& registry) {
  content::NavigationHandle& handle = registry.GetNavigationHandle();
  if (handle.IsInPrimaryMainFrame() &&
      arcla::TabData::IsPlaceholder(handle.GetWebContents())) {
    registry.AddThrottle(std::make_unique<ArclaPlaceholderThrottle>(registry));
  }
}

ArclaPlaceholderThrottle::ArclaPlaceholderThrottle(
    content::NavigationThrottleRegistry& registry)
    : content::NavigationThrottle(registry) {}

ArclaPlaceholderThrottle::~ArclaPlaceholderThrottle() = default;

content::NavigationThrottle::ThrottleCheckResult
ArclaPlaceholderThrottle::WillStartRequest() {
  // (Checked again: it may have become the row's page meanwhile.)
  return arcla::TabData::IsPlaceholder(navigation_handle()->GetWebContents())
             ? CANCEL_AND_IGNORE
             : PROCEED;
}

const char* ArclaPlaceholderThrottle::GetNameForLogging() {
  return "ArclaPlaceholderThrottle";
}
