// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_ai_handler.h"

#include <utility>
#include <vector>

#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/arcla/ai.h"
#include "chrome/browser/profiles/profile.h"
#include "content/public/browser/web_contents.h"
#include "ui/gfx/geometry/point.h"
#include "url/gurl.h"

ArclaAiHandler::ArclaAiHandler(
    mojo::PendingReceiver<arcla::mojom::AiHandler> receiver,
    mojo::PendingRemote<arcla::mojom::AiPage> page,
    ArclaAiPanel* panel)
    : receiver_(this, std::move(receiver)),
      page_(std::move(page)),
      panel_(panel) {
  panel_->SetClient(this);
}

ArclaAiHandler::~ArclaAiHandler() {
  if (panel_) {
    panel_->SetClient(nullptr);
  }
}

void ArclaAiHandler::Choose(const std::string& provider) {
  if (panel_) {
    panel_->Choose(provider);
  }
}

void ArclaAiHandler::Ask(const std::string& kind,
                         const std::string& question) {
  // What the start offers; "explain" comes from the page's own menu.
  if (panel_ && (kind == "summarize" || kind == "page" ||
                 kind == "selection" || kind == "question")) {
    panel_->Ask(kind, base::UTF8ToUTF16(question));
  }
}

void ArclaAiHandler::NewChat() {
  if (panel_) {
    panel_->NewChat();
  }
}

void ArclaAiHandler::OpenInTab() {
  if (panel_) {
    panel_->OpenInTab();
  }
}

void ArclaAiHandler::Close() {
  if (panel_) {
    panel_->SetOpen(false);
  }
}

void ArclaAiHandler::ShowProviderMenu(int32_t x, int32_t y) {
  if (panel_) {
    panel_->ShowProviderMenu(gfx::Point(x, y));
  }
}

void ArclaAiHandler::SetHeadHeight(int32_t height) {
  if (panel_) {
    panel_->SetHeadHeight(height);
  }
}

void ArclaAiHandler::Refresh() {
  if (panel_) {
    panel_->Refresh();
  }
}

void ArclaAiHandler::StateChanged() {
  if (!panel_) {
    return;
  }
  const ArclaAiPanel::State state = panel_->GetState();
  auto out = arcla::mojom::AiState::New();
  if (state.provider) {
    out->provider = state.provider->id;
    out->provider_name = state.provider->name;
  }
  out->space_name = state.space_name;
  out->color = state.color;
  out->welcome = state.welcome;
  out->can_ask = state.can_ask;
  out->title = base::UTF16ToUTF8(state.title);
  out->has_selection = state.has_selection;
  out->where = state.where;
  out->where_secure = state.where_secure;
  PrefService* prefs =
      Profile::FromBrowserContext(panel_->ui_contents()->GetBrowserContext())
          ->GetPrefs();
  for (const arcla::AiProvider& provider : arcla::AiProviders()) {
    auto one = arcla::mojom::AiProvider::New();
    one->id = provider.id;
    one->name = provider.name;
    const GURL url = arcla::AiUrl(prefs, provider);
    one->host = std::string(url.host());
    if (url.has_port()) {
      one->host += ":" + std::string(url.port());
    }
    out->providers.push_back(std::move(one));
  }
  page_->StateChanged(std::move(out));
}

void ArclaAiHandler::FocusInput() {
  page_->FocusInput();
}

void ArclaAiHandler::PanelDestroying() {
  panel_ = nullptr;
}
