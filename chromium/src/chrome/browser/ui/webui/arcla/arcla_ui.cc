// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_ui.h"

#include <memory>
#include <utility>

#include "build/build_config.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_api/tab_strip_service_feature.h"
#include "chrome/browser/ui/views/frame/arcla_ai_panel.h"
#include "chrome/browser/ui/views/frame/arcla_command_bar.h"
#include "chrome/browser/ui/webui/arcla/arcla_ai_handler.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/arcla_ai_selection.h"
#include "chrome/browser/ui/views/frame/arcla_sheet.h"
#include "chrome/browser/ui/webui/arcla/arcla_command_handler.h"
#include "chrome/browser/ui/webui/arcla/arcla_sheet_handler.h"
#include "chrome/browser/ui/webui/arcla/arcla_sel_handler.h"
#include "chrome/browser/ui/views/frame/arcla_little.h"
#include "chrome/browser/ui/webui/arcla/arcla_little_handler.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "chrome/browser/ui/webui/arcla/arcla_test_hooks.h"
#include "chrome/browser/ui/webui/favicon_source.h"
#include "chrome/browser/ui/webui/fileicon_source.h"
#include "components/favicon_base/favicon_url_parser.h"
#include "services/network/public/mojom/content_security_policy.mojom.h"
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
  // The command bar's rows show the icons the browser keeps for pages.
  content::URLDataSource::Add(
      profile, std::make_unique<FaviconSource>(
                   profile, chrome::FaviconUrlFormat::kFavicon2));

  // The Downloads' files show their own icons.
  content::URLDataSource::Add(profile, std::make_unique<FileIconSource>());

  content::WebUIDataSource* source = content::WebUIDataSource::CreateAndAdd(
      profile, chrome::kChromeUIArclaHost);
  webui::SetupWebUIDataSource(source, kArclaResources, IDR_ARCLA_ARCLA_HTML);
  // The shared tabs_api bindings, served from /tab_strip_api/.
  source->AddResourcePaths(kTabStripApiResources);
#if BUILDFLAG(IS_MAC)
  arcla_test_hooks::AddTo(source);
#endif
  // A GitHub folder reads the site's older list, a page of HTML, in a
  // document that is never shown (resources/arcla/github.ts).
  source->OverrideContentSecurityPolicy(
      network::mojom::CSPDirectiveName::TrustedTypes,
      base::StrCat({webui::kDefaultTrustedTypesPolicies, " arcla-github;"}));
  source->OverrideContentSecurityPolicy(
      network::mojom::CSPDirectiveName::ImgSrc,
      "img-src chrome://resources chrome://theme chrome://favicon2 "
      "chrome://fileicon 'self' "
      "data:;");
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

void ArclaUI::CreateCommandHandler(
    mojo::PendingRemote<arcla::mojom::CommandPage> page,
    mojo::PendingReceiver<arcla::mojom::CommandHandler> handler) {
  // Only the command bar of a window: the page opened in a tab has none.
  BrowserWindowInterface* browser =
      webui::GetBrowserWindowInterface(web_ui()->GetWebContents());
  BrowserView* view =
      browser ? BrowserView::GetBrowserViewForBrowser(browser) : nullptr;
  if (!view || !view->arcla_command_bar() ||
      view->arcla_command_bar()->GetWebContents() !=
          web_ui()->GetWebContents()) {
    return;
  }
  command_handler_.reset();
  command_handler_ = std::make_unique<ArclaCommandHandler>(
      std::move(handler), std::move(page), browser, view->arcla_command_bar());
}

void ArclaUI::CreateSelHandler(
    mojo::PendingRemote<arcla::mojom::SelPage> page,
    mojo::PendingReceiver<arcla::mojom::SelHandler> handler) {
  // Only the popup of a window: the page opened in a tab has none.
  BrowserWindowInterface* browser =
      webui::GetBrowserWindowInterface(web_ui()->GetWebContents());
  BrowserView* view =
      browser ? BrowserView::GetBrowserViewForBrowser(browser) : nullptr;
  ArclaAiSelection* selection = view ? view->arcla_ai_selection() : nullptr;
  if (!selection ||
      selection->GetWebContents() != web_ui()->GetWebContents()) {
    return;
  }
  sel_handler_.reset();
  sel_handler_ = std::make_unique<ArclaSelHandler>(
      std::move(handler), std::move(page), browser, selection);
}

void ArclaUI::CreateSheetHandler(
    mojo::PendingRemote<arcla::mojom::SheetPage> page,
    mojo::PendingReceiver<arcla::mojom::SheetHandler> handler) {
  // Only the sheet of a window: the page opened in a tab has none.
  BrowserWindowInterface* browser =
      webui::GetBrowserWindowInterface(web_ui()->GetWebContents());
  BrowserView* view =
      browser ? BrowserView::GetBrowserViewForBrowser(browser) : nullptr;
  ArclaSheet* sheet = view ? view->arcla_sheet() : nullptr;
  if (!sheet || sheet->GetWebContents() != web_ui()->GetWebContents()) {
    return;
  }
  sheet_handler_.reset();
  sheet_handler_ = std::make_unique<ArclaSheetHandler>(
      std::move(handler), std::move(page), browser, sheet);
}

void ArclaUI::CreateLittleHandler(
    mojo::PendingRemote<arcla::mojom::LittlePage> page,
    mojo::PendingReceiver<arcla::mojom::LittleHandler> handler) {
  // Only the bar of a Little Arcla: the page opened in a tab has none.
  BrowserWindowInterface* browser =
      webui::GetBrowserWindowInterface(web_ui()->GetWebContents());
  BrowserView* view =
      browser ? BrowserView::GetBrowserViewForBrowser(browser) : nullptr;
  ArclaLittleBar* bar = view ? view->arcla_little_bar() : nullptr;
  if (!bar || bar->GetWebContents() != web_ui()->GetWebContents()) {
    return;
  }
  little_handler_.reset();
  little_handler_ = std::make_unique<ArclaLittleHandler>(
      std::move(handler), std::move(page), browser, bar);
}

void ArclaUI::CreateAiHandler(
    mojo::PendingRemote<arcla::mojom::AiPage> page,
    mojo::PendingReceiver<arcla::mojom::AiHandler> handler) {
  // Only the AI panel of a window: the page opened in a tab has none.
  BrowserWindowInterface* browser =
      webui::GetBrowserWindowInterface(web_ui()->GetWebContents());
  BrowserView* view =
      browser ? BrowserView::GetBrowserViewForBrowser(browser) : nullptr;
  ArclaAiPanel* panel = view ? view->arcla_ai_panel_if_made() : nullptr;
  if (!panel || panel->ui_contents() != web_ui()->GetWebContents()) {
    return;
  }
  ai_handler_.reset();
  ai_handler_ = std::make_unique<ArclaAiHandler>(std::move(handler),
                                                 std::move(page), panel);
}

WEB_UI_CONTROLLER_TYPE_IMPL(ArclaUI)
