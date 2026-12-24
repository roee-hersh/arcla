// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_COMMAND_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_COMMAND_HANDLER_H_

#include <memory>
#include <string>
#include <vector>

#include "base/memory/raw_ptr.h"
#include "chrome/browser/ui/views/frame/arcla_command_bar.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "components/omnibox/browser/autocomplete_controller.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"

class BrowserWindowInterface;

// The browser side of the command bar's page: what is typed goes to the same
// suggestions as Chromium's address bar (history, open tabs, the search
// engine), and the one chosen is opened.
class ArclaCommandHandler : public arcla::mojom::CommandHandler,
                            public ArclaCommandBar::Client,
                            public AutocompleteController::Observer {
 public:
  ArclaCommandHandler(
      mojo::PendingReceiver<arcla::mojom::CommandHandler> receiver,
      mojo::PendingRemote<arcla::mojom::CommandPage> page,
      BrowserWindowInterface* browser,
      ArclaCommandBar* bar);
  ArclaCommandHandler(const ArclaCommandHandler&) = delete;
  ArclaCommandHandler& operator=(const ArclaCommandHandler&) = delete;
  ~ArclaCommandHandler() override;

  // arcla::mojom::CommandHandler:
  void Query(const std::string& text) override;
  void Choose(const std::string& text,
              int32_t index,
              bool in_new_tab) override;
  void Dismiss(bool refocus_page) override;
  void SetBoxHeight(int32_t height) override;

  // ArclaCommandBar::Client:
  void Open(bool centered, const std::string& text) override;
  void Place(int x, int y, int width) override;
  void BarDestroying() override;

  // AutocompleteController::Observer:
  void OnResultChanged(AutocompleteController* controller,
                       bool default_match_changed) override;

 private:
  mojo::Receiver<arcla::mojom::CommandHandler> receiver_;
  mojo::Remote<arcla::mojom::CommandPage> page_;
  const raw_ptr<BrowserWindowInterface> browser_;
  raw_ptr<ArclaCommandBar> bar_;
  std::unique_ptr<AutocompleteController> controller_;
  // What the last list was for.
  std::u16string input_;
  // The last list's rows: a suggestion of the browser's (its place among
  // them), or one of the AI panel's (`ai_kind` as in arcla::AiRequest, with
  // the question for "question").
  struct Row {
    int match = -1;
    std::string ai_kind;
    std::u16string ai_text;
    // One of Arc's menu actions (kActions in the .cc), or -1.
    int action = -1;
  };
  // Runs action `index` of kActions in this window.
  void RunAction(int index);
  std::vector<Row> rows_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_COMMAND_HANDLER_H_
