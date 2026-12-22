// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_UI_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_UI_H_

#include <memory>

#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "chrome/common/webui_url_constants.h"
#include "components/browser_apis/tab_strip/tab_strip_api.mojom.h"
#include "content/public/browser/webui_config.h"
#include "content/public/common/url_constants.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "ui/webui/mojo_web_ui_controller.h"

class ArclaAiHandler;
class ArclaCommandHandler;
class ArclaSheetHandler;
class ArclaLittleHandler;
class ArclaSelHandler;
class ArclaPageHandler;
class ArclaUI;

class ArclaUIConfig : public content::DefaultWebUIConfig<ArclaUI> {
 public:
  ArclaUIConfig()
      : DefaultWebUIConfig(content::kChromeUIScheme,
                           chrome::kChromeUIArclaHost) {}
};

// WebUIController for chrome://arcla/, Arcla's sidebar. The page is shown by
// ArclaSidebarView at the left edge of a browser window and talks to that
// window's tab strip through tabs_api::mojom::TabStripService.
class ArclaUI : public ui::MojoWebUIController,
                public arcla::mojom::PageHandlerFactory {
 public:
  explicit ArclaUI(content::WebUI* web_ui);
  ArclaUI(const ArclaUI&) = delete;
  ArclaUI& operator=(const ArclaUI&) = delete;
  ~ArclaUI() override;

  void BindInterface(
      mojo::PendingReceiver<tabs_api::mojom::TabStripService> receiver);
  void BindInterface(
      mojo::PendingReceiver<arcla::mojom::PageHandlerFactory> receiver);

 private:
  // arcla::mojom::PageHandlerFactory:
  void CreatePageHandler(
      mojo::PendingRemote<arcla::mojom::Page> page,
      mojo::PendingReceiver<arcla::mojom::PageHandler> handler) override;
  void CreateCommandHandler(
      mojo::PendingRemote<arcla::mojom::CommandPage> page,
      mojo::PendingReceiver<arcla::mojom::CommandHandler> handler) override;
  void CreateSheetHandler(
      mojo::PendingRemote<arcla::mojom::SheetPage> page,
      mojo::PendingReceiver<arcla::mojom::SheetHandler> handler) override;

  void CreateSelHandler(
      mojo::PendingRemote<arcla::mojom::SelPage> page,
      mojo::PendingReceiver<arcla::mojom::SelHandler> handler) override;
  void CreateLittleHandler(
      mojo::PendingRemote<arcla::mojom::LittlePage> page,
      mojo::PendingReceiver<arcla::mojom::LittleHandler> handler) override;
  void CreateAiHandler(
      mojo::PendingRemote<arcla::mojom::AiPage> page,
      mojo::PendingReceiver<arcla::mojom::AiHandler> handler) override;

  mojo::Receiver<arcla::mojom::PageHandlerFactory> factory_receiver_{this};
  std::unique_ptr<ArclaPageHandler> page_handler_;
  std::unique_ptr<ArclaCommandHandler> command_handler_;
  std::unique_ptr<ArclaAiHandler> ai_handler_;
  std::unique_ptr<ArclaSelHandler> sel_handler_;
  std::unique_ptr<ArclaLittleHandler> little_handler_;
  std::unique_ptr<ArclaSheetHandler> sheet_handler_;

  WEB_UI_CONTROLLER_TYPE_DECL();
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_UI_H_
