// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_AI_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_AI_HANDLER_H_

#include <string>

#include "base/memory/raw_ptr.h"
#include "chrome/browser/ui/views/frame/arcla_ai_panel.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"

// The browser side of the AI panel's own page (chrome://arcla/ai.html): its
// header and its start. What the page shows comes from the window's
// ArclaAiPanel, and what is clicked in it goes there.
class ArclaAiHandler : public arcla::mojom::AiHandler,
                       public ArclaAiPanel::Client {
 public:
  ArclaAiHandler(mojo::PendingReceiver<arcla::mojom::AiHandler> receiver,
                 mojo::PendingRemote<arcla::mojom::AiPage> page,
                 ArclaAiPanel* panel);
  ArclaAiHandler(const ArclaAiHandler&) = delete;
  ArclaAiHandler& operator=(const ArclaAiHandler&) = delete;
  ~ArclaAiHandler() override;

  // arcla::mojom::AiHandler:
  void Choose(const std::string& provider) override;
  void Ask(const std::string& kind, const std::string& question) override;
  void NewChat() override;
  void OpenInTab() override;
  void Close() override;
  void ShowProviderMenu(int32_t x, int32_t y) override;
  void SetHeadHeight(int32_t height) override;
  void Refresh() override;

  // ArclaAiPanel::Client:
  void StateChanged() override;
  void FocusInput() override;
  void PanelDestroying() override;

 private:
  mojo::Receiver<arcla::mojom::AiHandler> receiver_;
  mojo::Remote<arcla::mojom::AiPage> page_;
  raw_ptr<ArclaAiPanel> panel_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_AI_HANDLER_H_
