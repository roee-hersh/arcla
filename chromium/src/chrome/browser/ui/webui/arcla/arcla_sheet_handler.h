// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SHEET_HANDLER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SHEET_HANDLER_H_

#include <string>

#include "base/memory/raw_ptr.h"
#include "chrome/browser/ui/views/frame/arcla_sheet.h"  // nogncheck
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "components/prefs/pref_change_registrar.h"
#include "mojo/public/cpp/bindings/pending_receiver.h"
#include "mojo/public/cpp/bindings/pending_remote.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"

class BrowserWindowInterface;
class PrefService;

// Browser side of a sheet's page (chrome://arcla/sheet.html): hands it what
// the window's ArclaSheet shows, in the colours of the window's space, and
// takes the button chosen.
class ArclaSheetHandler : public arcla::mojom::SheetHandler,
                          public ArclaSheet::Client {
 public:
  ArclaSheetHandler(mojo::PendingReceiver<arcla::mojom::SheetHandler> receiver,
                    mojo::PendingRemote<arcla::mojom::SheetPage> page,
                    BrowserWindowInterface* browser,
                    ArclaSheet* sheet);
  ArclaSheetHandler(const ArclaSheetHandler&) = delete;
  ArclaSheetHandler& operator=(const ArclaSheetHandler&) = delete;
  ~ArclaSheetHandler() override;

  // arcla::mojom::SheetHandler:
  void Choose(const std::string& id,
              const std::vector<std::string>& picked) override;
  void GetShortcuts(GetShortcutsCallback callback) override;
  void SetShortcut(const std::string& id,
                   arcla::mojom::ShortcutKeysPtr keys,
                   SetShortcutCallback callback) override;
  void SwapShortcuts(const std::string& first,
                     arcla::mojom::ShortcutKeysPtr first_keys,
                     const std::string& second,
                     arcla::mojom::ShortcutKeysPtr second_keys,
                     SwapShortcutsCallback callback) override;
  void ResetShortcuts(ResetShortcutsCallback callback) override;
  void CloseShortcuts() override;

  // ArclaSheet::Client:
  void ShowSheet(const ArclaSheet::Content& content) override;
  void ShowShortcuts() override;
  void SheetDestroying() override;

 private:
  mojo::Receiver<arcla::mojom::SheetHandler> receiver_;
  mojo::Remote<arcla::mojom::SheetPage> page_;
  const raw_ptr<BrowserWindowInterface> browser_;
  raw_ptr<ArclaSheet> sheet_;
  // Shortcuts are the profile's, also from a private window.
  raw_ptr<PrefService> prefs_;
  PrefChangeRegistrar registrar_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_SHEET_HANDLER_H_
