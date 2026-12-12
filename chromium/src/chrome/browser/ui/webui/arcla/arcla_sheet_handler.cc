// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_sheet_handler.h"

#include <utility>

#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "components/sessions/core/session_id.h"

ArclaSheetHandler::ArclaSheetHandler(
    mojo::PendingReceiver<arcla::mojom::SheetHandler> receiver,
    mojo::PendingRemote<arcla::mojom::SheetPage> page,
    BrowserWindowInterface* browser,
    ArclaSheet* sheet)
    : receiver_(this, std::move(receiver)),
      page_(std::move(page)),
      browser_(browser),
      sheet_(sheet) {
  if (sheet_) {
    sheet_->SetClient(this);
  }
}

ArclaSheetHandler::~ArclaSheetHandler() {
  if (sheet_) {
    sheet_->SetClient(nullptr);
  }
}

void ArclaSheetHandler::Choose(const std::string& id) {
  if (sheet_) {
    sheet_->Choose(id);
  }
}

void ArclaSheetHandler::ShowSheet(const ArclaSheet::Content& content) {
  auto sheet = arcla::mojom::SheetContent::New();
  sheet->title = content.title;
  sheet->status_kind = content.status_kind;
  sheet->status_text = content.status_text;
  sheet->file = content.file;
  sheet->section = content.section;
  for (const ArclaSheet::Item& item : content.items) {
    sheet->items.push_back(
        arcla::mojom::SheetItem::New(item.swatch, item.name, item.count));
  }
  sheet->paragraphs = content.paragraphs;
  sheet->notes = content.notes;
  sheet->busy = content.busy;
  for (const ArclaSheet::Button& button : content.buttons) {
    sheet->buttons.push_back(arcla::mojom::SheetButton::New(
        button.id, button.label, button.primary));
  }
  // In the colours of the window's space.
  sheet->color = "lavender";
  for (const arcla::Space& space :
       arcla::LoadSpaces(browser_->GetProfile()->GetPrefs())) {
    if (space.id == arcla::ActiveSpace(browser_->GetSessionID().id())) {
      sheet->color = space.color;
    }
  }
  page_->Show(std::move(sheet));
}

void ArclaSheetHandler::SheetDestroying() {
  sheet_ = nullptr;
}
