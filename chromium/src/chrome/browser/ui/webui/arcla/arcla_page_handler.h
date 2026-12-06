// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_

#include <stdint.h>

#include <memory>
#include <string>
#include <vector>

#include "base/memory/raw_ptr.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/web_contents_observer.h"
#include "ui/menus/simple_menu_model.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"

class BrowserWindowInterface;

namespace views {
class MenuRunner;
}

// The browser's end of the sidebar page, for one window: follows the tab on
// screen and tells the page its address and state; carries out the buttons.
class ArclaPageHandler : public arcla::mojom::PageHandler,
                         public TabStripModelObserver,
                         public content::WebContentsObserver,
                         public ui::SimpleMenuModel::Delegate {
 public:
  ArclaPageHandler(mojo::PendingReceiver<arcla::mojom::PageHandler> receiver,
                   mojo::PendingRemote<arcla::mojom::Page> page,
                   BrowserWindowInterface* browser);
  ArclaPageHandler(const ArclaPageHandler&) = delete;
  ArclaPageHandler& operator=(const ArclaPageHandler&) = delete;
  ~ArclaPageHandler() override;

  // arcla::mojom::PageHandler:
  void GoBack() override;
  void GoForward() override;
  void ReloadOrStop() override;
  void Open(const std::string& text, bool in_new_tab) override;
  void ResizeSidebar(int32_t amount, bool done) override;
  void SetPinnedRow(const std::string& tab_id, bool pinned) override;
  void SetFavorite(const std::string& tab_id, bool favorite) override;
  void ShowTabMenu(const std::string& tab_id, int32_t x, int32_t y) override;

  // ui::SimpleMenuModel::Delegate, for the tab's menu:
  void ExecuteCommand(int command_id, int event_flags) override;

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;

  // content::WebContentsObserver, for the tab on screen:
  void DidStartLoading() override;
  void DidStopLoading() override;
  void DidStartNavigation(content::NavigationHandle* handle) override;
  void DidFinishNavigation(content::NavigationHandle* handle) override;
  void NavigationEntriesDeleted() override;
  void DidChangeVisibleSecurityState() override;

 private:
  // Starts following the tab on screen and tells the page about it.
  void Follow();
  void Send();
  void SendPinnedRows();
  // The index of the window's tab with this tab service id, or -1.
  int IndexOf(const std::string& tab_id) const;
  // Marks a pinned row and saves the mark with the session.
  void MarkPinnedRow(int index, bool pinned);

  mojo::Receiver<arcla::mojom::PageHandler> receiver_;
  mojo::Remote<arcla::mojom::Page> page_;
  // The window outlives the sidebar's page, which is one of its views.
  const raw_ptr<BrowserWindowInterface> browser_;

  // The tab's menu while it is open, and the tab it is for.
  std::unique_ptr<ui::SimpleMenuModel> menu_model_;
  std::unique_ptr<views::MenuRunner> menu_runner_;
  tabs::TabHandle menu_tab_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_
