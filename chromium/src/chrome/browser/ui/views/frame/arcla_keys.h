// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_KEYS_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_KEYS_H_

#include <map>
#include <utility>
#include <vector>

#include "build/build_config.h"
#include "chrome/browser/arcla/shortcuts.h"
#include "ui/base/accelerators/accelerator.h"

class BrowserView;

// A window's keys, from the one list of shortcuts
// (chrome/browser/arcla/shortcuts.h) and what the shortcut editor changed.
namespace arcla_keys {

struct Table {
  Table();
  Table(Table&&);
  Table& operator=(Table&&);
  ~Table();

  // Is this one of the browser's own accelerators that this window leaves
  // out: Arcla has the key, or the editor moved the command to other keys?
  bool Drops(const ui::Accelerator& accelerator, int command_id) const;

  // Arcla's own keys in this window. They are Arcla's even inside a page.
  std::map<ui::Accelerator, arcla::Hit> arcla;
  // The browser's commands the editor gave other keys: the key each had,
  // and the keys they have now.
  std::map<int, ui::Accelerator> moved_from;
  std::map<ui::Accelerator, int> moved_to;
  // The window has a sidebar: the sidebar's and the spaces' keys are
  // Arcla's, whatever keys they have.
  bool sidebar = false;
};

// The accelerator of `keys`; its key is VKEY_UNKNOWN for none.
ui::Accelerator AcceleratorOf(const arcla::Keys& keys);

Table Load(BrowserView* view);

// Does what one of Arcla's shortcuts does. False when it does nothing in
// this window: the key is then the browser's or the page's.
bool Run(BrowserView* view, const arcla::Hit& hit);

// Copies the address of the page on screen, cleaned (Ctrl+Shift+C), and
// says so. With `markdown`, as Arc's Copy URL as Markdown: [Title](address).
bool CopyLink(BrowserView* view, bool markdown = false);

#if BUILDFLAG(IS_MAC)
// The menu bar shows and uses the browser's keys as the shortcut editor left
// them, and none that Arcla has taken (Command+D, Command+S).
void ApplyToMenuBar(const Table& table);
// The browser's own keys on a Mac: the menu bar's and the hidden ones.
std::vector<std::pair<ui::Accelerator, int>> MenuBarKeys();
// Runs a command as the menu bar would for its key: before the page has the
// key only a command pages may not have. False if it was not run.
bool RunMenuBarCommand(BrowserView* view, int command, bool before_page);
#endif

}  // namespace arcla_keys

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_KEYS_H_
