// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_sheet_handler.h"

#include <utility>
#include <vector>

#include "base/functional/bind.h"
#include "build/build_config.h"
#include "chrome/app/chrome_command_ids.h"
#include "chrome/browser/arcla/shortcuts.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/ui/accelerator_table.h"
#include "chrome/browser/ui/views/frame/arcla_keys.h"
#include "ui/events/event_constants.h"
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
      sheet_(sheet),
      prefs_(browser->GetProfile()->GetOriginalProfile()->GetPrefs()) {
  registrar_.Init(prefs_);
  registrar_.Add(arcla::kShortcutsPref,
                 base::BindRepeating(&arcla::mojom::SheetPage::ShortcutsChanged,
                                     base::Unretained(page_.get())));
  if (sheet_) {
    sheet_->SetClient(this);
  }
}

ArclaSheetHandler::~ArclaSheetHandler() {
  if (sheet_) {
    sheet_->SetClient(nullptr);
  }
}

void ArclaSheetHandler::Choose(const std::string& id,
                               const std::vector<std::string>& picked) {
  if (sheet_) {
    sheet_->Choose(id, picked);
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
    sheet->items.push_back(arcla::mojom::SheetItem::New(
        item.swatch, item.name, item.count, item.rgb, item.pick, item.checked,
        item.disabled, item.section));
  }
  sheet->logo = content.logo;
  for (const ArclaSheet::Bullet& bullet : content.bullets) {
    sheet->bullets.push_back(
        arcla::mojom::SheetBullet::New(bullet.text, bullet.minus));
  }
  for (const ArclaSheet::Step& step : content.steps) {
    sheet->steps.push_back(
        arcla::mojom::SheetStep::New(step.kind, step.text, step.note));
  }
  sheet->percent = content.percent;
  sheet->needs_pick = content.needs_pick;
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

namespace {

arcla::mojom::ShortcutKeysPtr ToMojo(const arcla::Keys& keys) {
  return arcla::mojom::ShortcutKeys::New(keys.modifiers, keys.key,
                                         keys.keycode, keys.digits);
}

arcla::Keys FromMojo(const arcla::mojom::ShortcutKeys& keys) {
  return {.modifiers = keys.modifiers,
          .key = keys.key,
          .keycode = keys.keycode,
          .digits = keys.digits};
}

}  // namespace

void ArclaSheetHandler::GetShortcuts(GetShortcutsCallback callback) {
  std::vector<arcla::mojom::ShortcutRowPtr> rows;
  for (const arcla::Shortcut& shortcut : arcla::Shortcuts()) {
    auto row = arcla::mojom::ShortcutRow::New();
    row->id = shortcut.id;
    row->label = shortcut.label;
    row->browser = shortcut.command != 0;
    row->command = shortcut.command;
    row->fixed = shortcut.fixed;
    row->peek = shortcut.peek;
    const arcla::Keys keys = arcla::KeysFor(prefs_, shortcut.id);
    row->keys = ToMojo(keys);
    row->defaults = ToMojo(shortcut.keys);
    row->custom = keys != shortcut.keys;
    rows.push_back(std::move(row));
  }
  // The browser's keys for everything else. (The sidebar's and the spaces'
  // keys are Arcla's rows above.)
  std::vector<arcla::mojom::TakenKeyPtr> taken;
  std::vector<AcceleratorMapping> browser_keys = GetAcceleratorList();
#if BUILDFLAG(IS_MAC)
  // A Mac's are mostly the menu bar's.
  for (const auto& [key, command] : arcla_keys::MenuBarKeys()) {
    browser_keys.push_back({key.key_code(), key.modifiers(), command});
  }
#endif
  for (const AcceleratorMapping& entry : browser_keys) {
    if (entry.command_id == IDC_TOGGLE_VERTICAL_TABS_COLLAPSE ||
        entry.command_id == IDC_SELECT_LAST_TAB ||
        (entry.command_id >= IDC_SELECT_TAB_0 &&
         entry.command_id <= IDC_SELECT_TAB_7)) {
      continue;
    }
    if (const std::optional<arcla::Keys> keys = arcla::KeysOf(
            entry.keycode, entry.modifiers & ui::EF_CONTROL_DOWN,
            entry.modifiers & ui::EF_ALT_DOWN,
            entry.modifiers & ui::EF_SHIFT_DOWN,
            entry.modifiers & ui::EF_COMMAND_DOWN)) {
      taken.push_back(
          arcla::mojom::TakenKey::New(ToMojo(*keys), entry.command_id));
    }
  }
  std::move(callback).Run(std::move(rows), std::move(taken));
}

void ArclaSheetHandler::SetShortcut(const std::string& id,
                                    arcla::mojom::ShortcutKeysPtr keys,
                                    SetShortcutCallback callback) {
  std::move(callback).Run(arcla::SetShortcut(
      prefs_, id,
      keys ? std::optional<arcla::Keys>(FromMojo(*keys)) : std::nullopt));
}

void ArclaSheetHandler::SwapShortcuts(
    const std::string& first,
    arcla::mojom::ShortcutKeysPtr first_keys,
    const std::string& second,
    arcla::mojom::ShortcutKeysPtr second_keys,
    SwapShortcutsCallback callback) {
  arcla::SetShortcut(prefs_, first, FromMojo(*first_keys));
  arcla::SetShortcut(prefs_, second, FromMojo(*second_keys));
  std::move(callback).Run();
}

void ArclaSheetHandler::ResetShortcuts(ResetShortcutsCallback callback) {
  arcla::ResetShortcuts(prefs_);
  std::move(callback).Run();
}

void ArclaSheetHandler::CloseShortcuts() {
  if (sheet_ && sheet_->shortcuts_open()) {
    sheet_->Close();
  }
}

void ArclaSheetHandler::ShowShortcuts() {
  page_->ShowShortcuts();
}

void ArclaSheetHandler::SheetDestroying() {
  sheet_ = nullptr;
}
