// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_ui.h"

#include <memory>
#include <utility>

#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_api/tab_strip_service_feature.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "chrome/browser/ui/webui/theme_source.h"
#include "chrome/browser/ui/webui/webui_embedding_context.h"
#include "chrome/common/webui_url_constants.h"
#include "chrome/grit/arcla_resources.h"
#include "chrome/grit/arcla_resources_map.h"
#include "chrome/grit/tab_strip_api_resources_map.h"
#include "content/public/browser/url_data_source.h"
#include "content/public/browser/web_contents.h"
#include "content/public/browser/web_ui.h"
#include "content/public/browser/web_ui_data_source.h"
#include "ui/webui/webui_util.h"

ArclaUI::ArclaUI(content::WebUI* web_ui)
    : ui::MojoWebUIController(web_ui, /*enable_chrome_send=*/false) {
  Profile* profile = Profile::FromWebUI(web_ui);
  content::URLDataSource::Add(profile, std::make_unique<ThemeSource>(profile));

  content::WebUIDataSource* source = content::WebUIDataSource::CreateAndAdd(
      profile, chrome::kChromeUIArclaHost);
  webui::SetupWebUIDataSource(source, kArclaResources, IDR_ARCLA_ARCLA_HTML);
  // The shared tabs_api bindings, served from /tab_strip_api/.
  source->AddResourcePaths(kTabStripApiResources);
}

ArclaUI::~ArclaUI() = default;

void ArclaUI::BindInterface(
    mojo::PendingReceiver<tabs_api::mojom::TabStripService> receiver) {
  // The sidebar's WebContents is tied to its window by ArclaSidebarView. The
  // page opened anywhere else (a tab) has no window and gets no service.
  BrowserWindowInterface* browser =
      webui::GetBrowserWindowInterface(web_ui()->GetWebContents());
  if (!browser) {
    return;
  }
  if (auto* feature = TabStripServiceFeature::From(browser)) {
    feature->Accept(std::move(receiver));
  }
}

void ArclaUI::BindInterface(
    mojo::PendingReceiver<arcla::mojom::PageHandlerFactory> receiver) {
  factory_receiver_.reset();
  factory_receiver_.Bind(std::move(receiver));
}

void ArclaUI::CreatePageHandler(
    mojo::PendingRemote<arcla::mojom::Page> page,
    mojo::PendingReceiver<arcla::mojom::PageHandler> handler) {
  // As for the tabs: only the sidebar of a window has a window to speak for.
  BrowserWindowInterface* browser =
      webui::GetBrowserWindowInterface(web_ui()->GetWebContents());
  if (!browser) {
    return;
  }
  page_handler_ = std::make_unique<ArclaPageHandler>(
      std::move(handler), std::move(page), browser);
}

WEB_UI_CONTROLLER_TYPE_IMPL(ArclaUI)
