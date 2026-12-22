// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SEL_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SEL_HANDLER_H_

#include "base/memory/raw_ptr.h"
#include "chrome/browser/ui/views/frame/arcla_ai_selection.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"

class BrowserWindowInterface;

// The browser side of the popup over selected text
// (chrome://arcla/sel.html); what is clicked in it goes to the window's
// ArclaAiSelection.
class ArclaSelHandler : public arcla::mojom::SelHandler,
                        public ArclaAiSelection::Client {
 public:
  ArclaSelHandler(mojo::PendingReceiver<arcla::mojom::SelHandler> receiver,
                  mojo::PendingRemote<arcla::mojom::SelPage> page,
                  BrowserWindowInterface* browser,
                  ArclaAiSelection* selection);
  ArclaSelHandler(const ArclaSelHandler&) = delete;
  ArclaSelHandler& operator=(const ArclaSelHandler&) = delete;
  ~ArclaSelHandler() override;

  // arcla::mojom::SelHandler:
  void Explain() override;
  void Ask() override;
  void Copy() override;
  void DontShow() override;
  void Dismiss() override;
  void SetBoxSize(int32_t width, int32_t height) override;

  // ArclaAiSelection::Client:
  void Open() override;
  void Place(int x, int y) override;
  void SelectionDestroying() override;

 private:
  mojo::Receiver<arcla::mojom::SelHandler> receiver_;
  mojo::Remote<arcla::mojom::SelPage> page_;
  const raw_ptr<BrowserWindowInterface> browser_;
  raw_ptr<ArclaAiSelection> selection_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SEL_HANDLER_H_
