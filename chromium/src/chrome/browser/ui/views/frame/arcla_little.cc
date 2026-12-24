// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_little.h"

#include <algorithm>
#include <string>

#include "base/functional/bind.h"
#include "base/task/single_thread_task_runner.h"
#include "chrome/browser/arcla/links.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/sessions/session_service.h"
#include "chrome/browser/sessions/session_service_factory.h"
#include "chrome/browser/ui/browser_tabstrip.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface_iterator.h"
#include "chrome/browser/ui/browser_window/public/create_browser_window.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/webui/webui_embedding_context.h"
#include "chrome/common/webui_url_constants.h"
#include "content/public/browser/web_contents.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/display/display.h"
#include "ui/display/screen.h"
#include "ui/gfx/geometry/rect.h"
#include "ui/views/widget/widget.h"
#include "url/gurl.h"

namespace {

// The window, centred on the screen of the main window.
constexpr int kWidth = 900;
constexpr int kHeightOfWindow = 640;

}  // namespace

ArclaLittleBar::ArclaLittleBar(BrowserView* browser_view)
    : views::WebView(browser_view->browser()->GetProfile()) {
  webui::SetBrowserWindowInterface(GetWebContents(), browser_view->browser());
  LoadInitialURL(GURL(chrome::kChromeUIArclaLittleURL));
}

ArclaLittleBar::~ArclaLittleBar() = default;

BEGIN_METADATA(ArclaLittleBar)
END_METADATA

namespace arcla_little {

BrowserWindowInterface* MainWindow(Profile* profile) {
  BrowserWindowInterface* found = nullptr;
  ForEachCurrentBrowserWindowInterfaceOrderedByActivation(
      [&](BrowserWindowInterface* browser) {
        if (browser->GetType() == BrowserWindowInterface::Type::TYPE_NORMAL &&
            browser->GetProfile() == profile) {
          found = browser;
          return false;
        }
        return true;
      });
  return found;
}

void Mark(BrowserWindowInterface* browser, bool quick) {
  const SessionID id = browser->GetSessionID();
  arcla::SetLittle(id.id(), quick);
  if (SessionService* session =
          SessionServiceFactory::GetForProfile(browser->GetProfile())) {
    session->AddWindowExtraData(id, arcla::kLittleKey, "1");
  }
  if (BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser)) {
    view->arcla_little_bar();
  }
}

BrowserWindowInterface* Open(Profile* profile, const GURL& url) {
  BrowserWindowInterface* main = MainWindow(profile);
  display::Screen* screen = display::Screen::Get();
  const display::Display display =
      main && main->GetWindow() && main->GetWindow()->GetNativeWindow()
          ? screen->GetDisplayNearestWindow(
                main->GetWindow()->GetNativeWindow())
          : screen->GetPrimaryDisplay();
  const gfx::Rect area = display.work_area();
  const int width = std::min(kWidth, area.width());
  const int height = std::min(kHeightOfWindow, area.height());

  BrowserWindowCreateParams params(BrowserWindowInterface::Type::TYPE_POPUP,
                                   profile, /*from_user_gesture=*/true);
  params.initial_bounds =
      gfx::Rect(area.x() + (area.width() - width) / 2,
                area.y() + (area.height() - height) / 2, width, height);
  BrowserWindowInterface* browser = CreateBrowserWindow(std::move(params));
  if (!browser) {
    return nullptr;
  }
  Mark(browser, /*quick=*/url.is_empty());
  chrome::AddTabAt(browser,
                   url.is_empty() ? GURL(chrome::kChromeUIArclaBlankURL) : url,
                   -1, true);
  browser->GetWindow()->Show();
  return browser;
}

void OpenFromMain(int main_window_id, const GURL& url) {
  Profile* profile = nullptr;
  ForEachCurrentBrowserWindowInterfaceOrderedByActivation(
      [&](BrowserWindowInterface* browser) {
        if (browser->GetSessionID().id() == main_window_id) {
          profile = browser->GetProfile();
          return false;
        }
        return true;
      });
  if (!profile) {
    return;
  }
  BrowserWindowInterface* little = Open(profile, url);
  if (!little) {
    return;
  }
  // The link's window comes to the front: the main window it was handed to is
  // shown after its links went their ways (StartupBrowserCreatorImpl), which
  // would otherwise leave the Little Arcla behind it.
  base::SingleThreadTaskRunner::GetCurrentDefault()->PostTask(
      FROM_HERE, base::BindOnce(
                     [](SessionID::id_type id) {
                       ForEachCurrentBrowserWindowInterfaceOrderedByActivation(
                           [&](BrowserWindowInterface* browser) {
                             if (browser->GetSessionID().id() != id) {
                               return true;
                             }
                             browser->GetWindow()->Activate();
                             return false;
                           });
                     },
                     little->GetSessionID().id()));
}

}  // namespace arcla_little
