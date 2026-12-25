// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_SHORTCUTS_H_
#define CHROME_BROWSER_ARCLA_SHORTCUTS_H_

#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "base/containers/span.h"
#include "base/values.h"
#include "ui/events/keycodes/keyboard_codes.h"

class PrefRegistrySimple;
class PrefService;

// Arcla's keyboard shortcuts (docs/firefox-design.md, "Keyboard shortcuts";
// SHORTCUTS in the Firefox build's arcla.js): the one list of them. The
// window's keys, Peek's keys and the editor all come from it. Keys are
// written as the Firefox build writes them, so a binding means the same in
// both: `modifiers` ("accel" is Ctrl, on a Mac Command; sorted, joined by commas) and a `key`
// (a letter, digit or sign) or a `keycode` ("VK_RIGHT").
namespace arcla {

// {id: keys}: only the shortcuts that were changed.
inline constexpr char kShortcutsPref[] = "arcla.shortcuts";

struct Keys {
  // Of "accel", "alt", "shift" (on a Mac also "control": the Control key),
  // sorted and joined by commas.
  std::string modifiers;
  std::string key;
  std::string keycode;
  // "Go to space 1 to 9": a number key with these modifiers.
  bool digits = false;

  bool operator==(const Keys&) const = default;
  bool ctrl() const;
  bool alt() const;
  bool shift() const;
  // Command on a Mac. The Windows key is never a shortcut.
  bool meta() const;
};

struct Shortcut {
  const char* id;
  const char* label;
  Keys keys;
  // Peek's own keys act only in a Peek.
  bool peek = false;
  // Shown in the editor, never changed (Ctrl+Tab).
  bool fixed = false;
  // One of the browser's own shortcuts: its command (IDC_...). 0 for
  // Arcla's.
  int command = 0;
  // Came in an update: its default keys give way to another shortcut a
  // person gave them before, and it has none until they give it some.
  bool added = false;
};

// Arcla's shortcuts, then the browser's that can be changed here.
const std::vector<Shortcut>& Shortcuts();
const Shortcut* FindShortcut(std::string_view id);

// The key of `keys` on this keyboard; VKEY_UNKNOWN for a digits shortcut or
// a key this build does not know.
ui::KeyboardCode KeyCodeOf(const Keys& keys);

// The keys of one of the browser's accelerators, for the editor to compare
// with; nothing for a key no shortcut here can name.
std::optional<Keys> KeysOf(ui::KeyboardCode code,
                           bool ctrl,
                           bool alt,
                           bool shift,
                           bool meta = false);

// Keys as kept in preferences, and back. What is not valid for `shortcut`
// (a letter with no Ctrl or Alt, an unknown key, the Windows key) is
// nothing: the default stays.
base::DictValue KeysToValue(const Keys& keys);
std::optional<Keys> CleanKeys(const base::Value* value,
                              const Shortcut& shortcut);

// The keys a shortcut has now.
Keys KeysFor(PrefService* prefs, std::string_view id);
bool IsChanged(PrefService* prefs, std::string_view id);
// Gives a shortcut other keys, or (nothing, or its default) its default
// back. False when the keys are not valid for it.
bool SetShortcut(PrefService* prefs,
                 std::string_view id,
                 const std::optional<Keys>& keys);
void ResetShortcuts(PrefService* prefs);

// A key going down.
struct KeyPress {
  ui::KeyboardCode key_code = ui::VKEY_UNKNOWN;
  bool ctrl = false;
  bool alt = false;
  bool shift = false;
  bool meta = false;
  // AltGr is typing, not a shortcut.
  bool altgr = false;
};
// 0: not these keys. 1: these keys. For a digits shortcut, the digit (1 to
// 9).
int Matches(const Keys& keys, const KeyPress& press);

// Which of Arcla's own shortcuts a key press is (not the browser's, not the
// fixed ones): its id and, for "space", the digit. Peek's keys only with
// `peek`, and then only those.
struct Hit {
  std::string id;
  int digit = 0;
};
std::optional<Hit> MatchShortcut(PrefService* prefs,
                                 const KeyPress& press,
                                 bool peek);

void RegisterShortcutPrefs(PrefRegistrySimple* registry);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_SHORTCUTS_H_
