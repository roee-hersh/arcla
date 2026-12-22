// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_keys.h"

#import <AppKit/AppKit.h>

#include <map>
#include <optional>

#include "base/no_destructor.h"
#include "chrome/app/chrome_command_ids.h"
#include "chrome/browser/global_keyboard_shortcuts_mac.h"
#include "chrome/browser/ui/cocoa/accelerators_cocoa.h"
#include "chrome/browser/ui/views/frame/browser_native_widget_mac.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/browser_widget.h"
#include "ui/base/mojom/window_open_disposition.mojom.h"
#include "ui/base/accelerators/platform_accelerator_cocoa.h"
#include "ui/events/event_constants.h"
#include "ui/events/keycodes/keyboard_code_conversion_mac.h"

namespace arcla_keys {

namespace {

// The key a command's menu item has now, as it was before Arcla changed any.
std::map<int, ui::Accelerator>& Originals() {
  static base::NoDestructor<std::map<int, ui::Accelerator>> originals;
  return *originals;
}

void SetKey(NSMenuItem* item, const std::optional<ui::Accelerator>& key) {
  if (!key) {
    item.keyEquivalent = @"";
    item.keyEquivalentModifierMask = 0;
    return;
  }
  KeyEquivalentAndModifierMask* equivalent =
      ui::GetKeyEquivalentAndModifierMaskFromAccelerator(*key);
  item.keyEquivalent = equivalent.keyEquivalent;
  item.keyEquivalentModifierMask = equivalent.modifierMask;
}

// The key a command should have, or nothing to leave it without one.
std::optional<ui::Accelerator> KeyFor(const Table& table,
                                      int command,
                                      const ui::Accelerator& original) {
  for (const auto& [key, moved] : table.moved_to) {
    if (moved == command) {
      return key;
    }
  }
  if (command == IDC_TOGGLE_VERTICAL_TABS_COLLAPSE) {
    for (const auto& [key, hit] : table.arcla) {
      if (hit.id == "sidebar") {
        return key;
      }
    }
  }
  if (table.Drops(original, command)) {
    return std::nullopt;
  }
  return original;
}

void Apply(const Table& table, NSMenu* menu) {
  for (NSMenuItem* item in menu.itemArray) {
    if (item.submenu) {
      Apply(table, item.submenu);
      continue;
    }
    if (item.action != @selector(commandDispatch:) || item.tag <= 0) {
      continue;
    }
    const int command = static_cast<int>(item.tag);
    const ui::Accelerator* original =
        AcceleratorsCocoa::GetInstance()->GetAcceleratorForCommand(command);
    // Only an item that had a key of its own (an alternate of one, or one
    // that shows none, is left as it is).
    if (!original ||
        (item.keyEquivalent.length == 0 && !Originals().contains(command))) {
      continue;
    }
    const std::optional<ui::Accelerator> key =
        KeyFor(table, command, *original);
    if (key == *original && !Originals().contains(command)) {
      continue;
    }
    Originals().try_emplace(command, *original);
    SetKey(item, key);
  }
}

}  // namespace

void ApplyToMenuBar(const Table& table) {
  Apply(table, NSApp.mainMenu);
}

std::vector<std::pair<ui::Accelerator, int>> MenuBarKeys() {
  std::vector<std::pair<ui::Accelerator, int>> keys;
  AcceleratorsCocoa* menu = AcceleratorsCocoa::GetInstance();
  for (auto it = menu->begin(); it != menu->end(); ++it) {
    keys.emplace_back(it->second, it->first);
  }
  for (const KeyboardShortcutData& key : GetShortcutsNotPresentInMainMenu()) {
    keys.emplace_back(
        ui::Accelerator(ui::KeyboardCodeFromKeyCode(key.vkey_code),
                        (key.command_key ? ui::EF_COMMAND_DOWN : 0) |
                            (key.shift_key ? ui::EF_SHIFT_DOWN : 0) |
                            (key.cntrl_key ? ui::EF_CONTROL_DOWN : 0) |
                            (key.opt_key ? ui::EF_ALT_DOWN : 0)),
        key.chrome_command);
  }
  return keys;
}

bool RunMenuBarCommand(BrowserView* view, int command, bool before_page) {
  // (Public in the class it comes from.)
  views::NativeWidgetMac* widget = static_cast<BrowserNativeWidgetMac*>(
      view->browser_widget()->browser_native_widget());
  return widget->ExecuteCommand(
      command, ui::mojom::WindowOpenDisposition::kCurrentTab, before_page);
}

}  // namespace arcla_keys
