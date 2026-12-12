// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_LITTLE_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_LITTLE_HANDLER_H_

#include <memory>
#include <string>
#include <vector>

#include "base/callback_list.h"
#include "base/memory/raw_ptr.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "components/prefs/pref_change_registrar.h"
#include "content/public/browser/web_contents_observer.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"
#include "ui/menus/simple_menu_model.h"

class ArclaLittleBar;
class BrowserWindowInterface;

namespace views {
class MenuRunner;
}

// The browser side of Little Arcla's bar (chrome://arcla/little.html): what
// the bar shows (the page's address, the space on screen in the main window
// and its colours), and what it does (go to an address, move the page into
// a space).
class ArclaLittleHandler : public arcla::mojom::LittleHandler,
                           public TabStripModelObserver,
                           public content::WebContentsObserver,
                           public ui::SimpleMenuModel::Delegate {
 public:
  ArclaLittleHandler(mojo::PendingReceiver<arcla::mojom::LittleHandler> receiver,
                     mojo::PendingRemote<arcla::mojom::LittlePage> page,
                     BrowserWindowInterface* browser,
                     ArclaLittleBar* bar);
  ArclaLittleHandler(const ArclaLittleHandler&) = delete;
  ArclaLittleHandler& operator=(const ArclaLittleHandler&) = delete;
  ~ArclaLittleHandler() override;

  // arcla::mojom::LittleHandler:
  void Go(const std::string& text) override;
  void OpenIn(const std::string& space) override;
  void ShowSpaces(int32_t x, int32_t y) override;
  void FocusPage() override;

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;

  // content::WebContentsObserver:
  void PrimaryPageChanged(content::Page& page) override;
  void DidFinishNavigation(content::NavigationHandle* handle) override;

  // ui::SimpleMenuModel::Delegate:
  void ExecuteCommand(int command_id, int event_flags) override;

 private:
  void Send();

  mojo::Receiver<arcla::mojom::LittleHandler> receiver_;
  mojo::Remote<arcla::mojom::LittlePage> page_;
  const raw_ptr<BrowserWindowInterface> browser_;
  const raw_ptr<ArclaLittleBar> bar_;
  PrefChangeRegistrar prefs_;
  base::CallbackListSubscription space_changed_;
  std::unique_ptr<ui::SimpleMenuModel> menu_model_;
  std::unique_ptr<views::MenuRunner> menu_runner_;
  std::vector<std::string> menu_spaces_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_LITTLE_HANDLER_H_
