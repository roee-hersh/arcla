// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_

#include <stdint.h>

#include <string>

#include "base/memory/raw_ptr.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "content/public/browser/web_contents_observer.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"

class BrowserWindowInterface;

// The browser's end of the sidebar page, for one window: follows the tab on
// screen and tells the page its address and state; carries out the buttons.
class ArclaPageHandler : public arcla::mojom::PageHandler,
                         public TabStripModelObserver,
                         public content::WebContentsObserver {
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

  mojo::Receiver<arcla::mojom::PageHandler> receiver_;
  mojo::Remote<arcla::mojom::Page> page_;
  // The window outlives the sidebar's page, which is one of its views.
  const raw_ptr<BrowserWindowInterface> browser_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_PAGE_HANDLER_H_
