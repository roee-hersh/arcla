// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_sel_handler.h"

#include <string>
#include <utility>

#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"

ArclaSelHandler::ArclaSelHandler(
    mojo::PendingReceiver<arcla::mojom::SelHandler> receiver,
    mojo::PendingRemote<arcla::mojom::SelPage> page,
    BrowserWindowInterface* browser,
    ArclaAiSelection* selection)
    : receiver_(this, std::move(receiver)),
      page_(std::move(page)),
      browser_(browser),
      selection_(selection) {
  if (selection_) {
    selection_->SetClient(this);
  }
}

ArclaSelHandler::~ArclaSelHandler() {
  if (selection_) {
    selection_->SetClient(nullptr);
  }
}

void ArclaSelHandler::Explain() {
  if (selection_) {
    selection_->Act("explain");
  }
}

void ArclaSelHandler::Ask() {
  if (selection_) {
    selection_->Act("selection");
  }
}

void ArclaSelHandler::Copy() {
  if (selection_) {
    selection_->Copy();
  }
}

void ArclaSelHandler::DontShow() {
  if (selection_) {
    selection_->DontShow();
  }
}

void ArclaSelHandler::Dismiss() {
  if (selection_) {
    selection_->Hide();
  }
}

void ArclaSelHandler::SetBoxSize(int32_t width, int32_t height) {
  if (selection_) {
    selection_->SetBoxSize(width, height);
  }
}

void ArclaSelHandler::Open() {
  // In the colour of the window's space.
  std::string color = "lavender";
  for (const arcla::Space& space :
       arcla::LoadSpaces(browser_->GetProfile()->GetPrefs())) {
    if (space.id == arcla::ActiveSpace(browser_->GetSessionID().id())) {
      color = space.color;
    }
  }
  page_->Open(color);
}

void ArclaSelHandler::Place(int x, int y) {
  page_->Place(x, y);
}

void ArclaSelHandler::SelectionDestroying() {
  selection_ = nullptr;
}
