// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/shortcuts.h"

#include <algorithm>
#include <utility>

#include "base/no_destructor.h"
#include "build/build_config.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_split.h"
#include "base/strings/string_util.h"
#include "chrome/app/chrome_command_ids.h"
#include "components/prefs/pref_registry_simple.h"
#include "components/prefs/pref_service.h"
#include "components/prefs/scoped_user_pref_update.h"

namespace arcla {

namespace {

bool Has(const std::string& modifiers, std::string_view one) {
  for (std::string_view m : base::SplitStringPiece(
           modifiers, ",", base::TRIM_WHITESPACE, base::SPLIT_WANT_NONEMPTY)) {
    if (m == one) {
      return true;
    }
  }
  return false;
}

// Keys that are not letters or digits, by the name the Firefox build gives
// them.
struct NamedKey {
  const char* name;
  ui::KeyboardCode code;
};
#if BUILDFLAG(IS_MAC)
constexpr bool kMac = true;
#else
constexpr bool kMac = false;
#endif

constexpr NamedKey kKeycodes[] = {
    {"VK_LEFT", ui::VKEY_LEFT},       {"VK_RIGHT", ui::VKEY_RIGHT},
    {"VK_UP", ui::VKEY_UP},           {"VK_DOWN", ui::VKEY_DOWN},
    {"VK_RETURN", ui::VKEY_RETURN},   {"VK_ESCAPE", ui::VKEY_ESCAPE},
    {"VK_TAB", ui::VKEY_TAB},         {"VK_SPACE", ui::VKEY_SPACE},
    {"VK_HOME", ui::VKEY_HOME},       {"VK_END", ui::VKEY_END},
    {"VK_PAGE_UP", ui::VKEY_PRIOR},   {"VK_PAGE_DOWN", ui::VKEY_NEXT},
    {"VK_INSERT", ui::VKEY_INSERT},   {"VK_DELETE", ui::VKEY_DELETE},
};
// Signs, on the key that types them on a US keyboard.
constexpr NamedKey kSigns[] = {
    {",", ui::VKEY_OEM_COMMA}, {".", ui::VKEY_OEM_PERIOD},
    {"/", ui::VKEY_OEM_2},     {";", ui::VKEY_OEM_1},
    {"'", ui::VKEY_OEM_7},     {"[", ui::VKEY_OEM_4},
    {"]", ui::VKEY_OEM_6},     {"\\", ui::VKEY_OEM_5},
    {"-", ui::VKEY_OEM_MINUS}, {"=", ui::VKEY_OEM_PLUS},
    {"`", ui::VKEY_OEM_3},
};

// F1 to F24: its number, or 0.
int FunctionKey(std::string_view keycode) {
  int n = 0;
  if (!keycode.starts_with("VK_F") ||
      !base::StringToInt(keycode.substr(4), &n) || n < 1 || n > 24 ||
      base::NumberToString(n) != keycode.substr(4)) {
    return 0;
  }
  return n;
}

Shortcut Arcla(const char* id,
               const char* label,
               const char* modifiers,
               const char* key,
               const char* keycode = "") {
  return {.id = id,
          .label = label,
          .keys = {.modifiers = modifiers, .key = key, .keycode = keycode}};
}

Shortcut Browser(const char* id,
                 const char* label,
                 int command,
                 const char* modifiers,
                 const char* key,
                 const char* keycode = "") {
  Shortcut shortcut = Arcla(id, label, modifiers, key, keycode);
  shortcut.command = command;
  return shortcut;
}

std::vector<Shortcut> MakeShortcuts() {
  std::vector<Shortcut> list = {
      Arcla("pin", "Pin or unpin a tab", "accel", "D"),
      Arcla("sidebar", "Hide or show the sidebar", "accel", "S"),
      Arcla("nextSpace", "Next space", "accel,alt", "", "VK_RIGHT"),
      Arcla("previousSpace", "Previous space", "accel,alt", "", "VK_LEFT"),
      {.id = "space",
       .label = "Go to space 1 to 9",
       .keys = {.modifiers = "accel", .digits = true}},
      Arcla("copyLink", "Copy the page's link, without tracking parameters",
            "accel,shift", "C"),
      // (On a Mac as in the Firefox build: Control+X.)
      Arcla("ai", "Open or close the AI panel",
            kMac ? "control" : "accel,alt", "X"),
      Arcla("littleArc", "A Little Arcla for a quick search", "accel,alt",
            "N"),
  };
  // Arc's Capture key (1.2).
  Shortcut capture =
      Arcla("capture", "Capture a part of the page", "accel,shift", "2");
  capture.added = true;
  list.insert(list.begin() + 6, capture);
  // Arc's split view keys (Arc's MainMenu.nib): Control+Shift+= adds a page
  // to the split, Control+Shift+- closes the page in use in it. Elsewhere
  // Control is the main key and Ctrl+Shift+= is Chrome's zoom in: Ctrl+Alt
  // there, as for the AI panel.
  const char* split_mods = kMac ? "control,shift" : "accel,alt";
  Shortcut add_split = Arcla("addSplit", "Add a page to the split view",
                             split_mods, "=");
  add_split.added = true;
  list.insert(list.begin() + 7, add_split);
  Shortcut close_pane = Arcla("closeSplitPane",
                              "Close the page in use in the split view",
                              split_mods, "-");
  close_pane.added = true;
  list.insert(list.begin() + 8, close_pane);
  Shortcut peek_close = Arcla("peekClose", "In a Peek: close it", "", "",
                              "VK_ESCAPE");
  peek_close.peek = true;
  list.push_back(peek_close);
  Shortcut peek_keep = Arcla("peekKeep", "In a Peek: keep it as a tab",
                             "accel", "", "VK_RETURN");
  peek_keep.peek = true;
  list.push_back(peek_keep);
  Shortcut recent = Arcla("recentTab", "The tab used last, and back",
                          kMac ? "control" : "accel", "", "VK_TAB");
  recent.fixed = true;
  list.push_back(recent);

  // The browser's own, by the first key each has. A second key for the same
  // thing (F5 for Reload, Alt+D for the address) stays as it is.
  const Shortcut browser[] = {
      Browser("browser.newTab", "New tab", IDC_NEW_TAB, "accel", "T"),
      Browser("browser.closeTab", "Close tab", IDC_CLOSE_TAB, "accel", "W"),
      Browser("browser.reopenTab", "Reopen the closed tab", IDC_RESTORE_TAB,
              "accel,shift", "T"),
      Browser("browser.address", "Edit the address", IDC_FOCUS_LOCATION,
              "accel", "L"),
      Browser("browser.find", "Find in page", IDC_FIND, "accel", "F"),
      Browser("browser.reload", "Reload", IDC_RELOAD, "accel", "R"),
#if BUILDFLAG(IS_MAC)
      // The main menu's keys (chrome/browser/ui/cocoa/accelerators_cocoa.mm).
      Browser("browser.back", "Back", IDC_BACK, "accel", "["),
      Browser("browser.forward", "Forward", IDC_FORWARD, "accel", "]"),
#else
      Browser("browser.back", "Back", IDC_BACK, "alt", "", "VK_LEFT"),
      Browser("browser.forward", "Forward", IDC_FORWARD, "alt", "",
              "VK_RIGHT"),
#endif
      Browser("browser.newWindow", "New window", IDC_NEW_WINDOW, "accel", "N"),
      Browser("browser.privateWindow", "New private window",
              IDC_NEW_INCOGNITO_WINDOW, "accel,shift", "N"),
#if BUILDFLAG(IS_MAC)
      Browser("browser.bookmarks", "Bookmarks", IDC_SHOW_BOOKMARK_MANAGER,
              "accel,alt", "B"),
      Browser("browser.history", "History", IDC_SHOW_HISTORY, "accel", "Y"),
      Browser("browser.downloads", "Downloads", IDC_SHOW_DOWNLOADS,
              "accel,shift", "J"),
#else
      Browser("browser.bookmarks", "Bookmarks", IDC_SHOW_BOOKMARK_MANAGER,
              "accel,shift", "O"),
      Browser("browser.history", "History", IDC_SHOW_HISTORY, "accel", "H"),
      Browser("browser.downloads", "Downloads", IDC_SHOW_DOWNLOADS, "accel",
              "J"),
#endif
  };
  list.insert(list.end(), std::begin(browser), std::end(browser));
  return list;
}

}  // namespace

bool Keys::ctrl() const {
  return Has(modifiers, "control") || (!kMac && Has(modifiers, "accel"));
}

bool Keys::alt() const {
  return Has(modifiers, "alt");
}

bool Keys::shift() const {
  return Has(modifiers, "shift");
}

bool Keys::meta() const {
  return Has(modifiers, "meta") || (kMac && Has(modifiers, "accel"));
}

const std::vector<Shortcut>& Shortcuts() {
  static const base::NoDestructor<std::vector<Shortcut>> list(MakeShortcuts());
  return *list;
}

const Shortcut* FindShortcut(std::string_view id) {
  for (const Shortcut& shortcut : Shortcuts()) {
    if (id == shortcut.id) {
      return &shortcut;
    }
  }
  return nullptr;
}

ui::KeyboardCode KeyCodeOf(const Keys& keys) {
  if (keys.digits) {
    return ui::VKEY_UNKNOWN;
  }
  if (keys.key.size() == 1) {
    const char c = keys.key[0];
    if (c >= 'A' && c <= 'Z') {
      return static_cast<ui::KeyboardCode>(ui::VKEY_A + (c - 'A'));
    }
    if (c >= '0' && c <= '9') {
      return static_cast<ui::KeyboardCode>(ui::VKEY_0 + (c - '0'));
    }
    for (const NamedKey& sign : kSigns) {
      if (keys.key == sign.name) {
        return sign.code;
      }
    }
    return ui::VKEY_UNKNOWN;
  }
  if (const int f = FunctionKey(keys.keycode)) {
    return static_cast<ui::KeyboardCode>(ui::VKEY_F1 + (f - 1));
  }
  for (const NamedKey& named : kKeycodes) {
    if (keys.keycode == named.name) {
      return named.code;
    }
  }
  return ui::VKEY_UNKNOWN;
}

std::optional<Keys> KeysOf(ui::KeyboardCode code,
                           bool ctrl,
                           bool alt,
                           bool shift,
                           bool meta) {
  Keys keys;
  if (meta && !kMac) {
    return std::nullopt;
  }
  // (In the order they sort in.)
  std::vector<std::string_view> mods;
  if (kMac ? meta : ctrl) {
    mods.push_back("accel");
  }
  if (alt) {
    mods.push_back("alt");
  }
  if (kMac && ctrl) {
    mods.push_back("control");
  }
  if (shift) {
    mods.push_back("shift");
  }
  keys.modifiers = base::JoinString(mods, ",");
  if (code >= ui::VKEY_A && code <= ui::VKEY_Z) {
    keys.key = std::string(1, static_cast<char>('A' + (code - ui::VKEY_A)));
    return keys;
  }
  if (code >= ui::VKEY_0 && code <= ui::VKEY_9) {
    keys.key = std::string(1, static_cast<char>('0' + (code - ui::VKEY_0)));
    return keys;
  }
  if (code >= ui::VKEY_F1 && code <= ui::VKEY_F24) {
    keys.keycode = "VK_F" + base::NumberToString(code - ui::VKEY_F1 + 1);
    return keys;
  }
  for (const NamedKey& sign : kSigns) {
    if (code == sign.code) {
      keys.key = sign.name;
      return keys;
    }
  }
  for (const NamedKey& named : kKeycodes) {
    if (code == named.code) {
      keys.keycode = named.name;
      return keys;
    }
  }
  return std::nullopt;
}

base::DictValue KeysToValue(const Keys& keys) {
  base::DictValue value;
  if (!keys.modifiers.empty()) {
    value.Set("modifiers", keys.modifiers);
  }
  if (keys.digits) {
    value.Set("digits", true);
  } else if (!keys.key.empty()) {
    value.Set("key", keys.key);
  } else {
    value.Set("keycode", keys.keycode);
  }
  return value;
}

std::optional<Keys> CleanKeys(const base::Value* value,
                              const Shortcut& shortcut) {
  const base::DictValue* dict = value ? value->GetIfDict() : nullptr;
  if (!dict || shortcut.fixed) {
    return std::nullopt;
  }
  std::vector<std::string> mods;
  if (const std::string* text = dict->FindString("modifiers")) {
    mods = base::SplitString(*text, ",", base::TRIM_WHITESPACE,
                             base::SPLIT_WANT_NONEMPTY);
  }
  std::ranges::sort(mods);
  if (std::ranges::adjacent_find(mods) != mods.end()) {
    return std::nullopt;
  }
  for (std::string& m : mods) {
    // On a Mac Command is "accel" and Control a key of its own. Elsewhere
    // Ctrl is "accel", and the Windows key is never a shortcut.
    if (m == (kMac ? "meta" : "control")) {
      m = "accel";
    }
    if (m != "accel" && m != "alt" && m != "shift" &&
        !(kMac && m == "control")) {
      return std::nullopt;
    }
  }
  std::ranges::sort(mods);
  if (std::ranges::adjacent_find(mods) != mods.end()) {
    return std::nullopt;
  }
  Keys keys;
  keys.modifiers = base::JoinString(mods, ",");
  if (shortcut.keys.digits) {
    if (!dict->FindBool("digits").value_or(false) || mods.empty()) {
      return std::nullopt;
    }
    keys.digits = true;
    return keys;
  }
  const std::string* key = dict->FindString("key");
  const std::string* keycode = dict->FindString("keycode");
  if (key && !key->empty() && !keycode) {
    keys.key = base::ToUpperASCII(*key);
  } else if (keycode && !keycode->empty() && !key) {
    keys.keycode = *keycode;
  } else {
    return std::nullopt;
  }
  if (KeyCodeOf(keys) == ui::VKEY_UNKNOWN ||
      keys.keycode == "VK_BACK") {
    return std::nullopt;
  }
  // The editor's rule: a letter, digit or arrow alone is for typing, not a
  // shortcut. F1 to F24 alone are fine, and Peek's close may be Esc alone.
  const bool has_command =
      keys.ctrl() || keys.alt() || (kMac && keys.meta());
  if (!has_command && !FunctionKey(keys.keycode) &&
      !(shortcut.peek && keys.keycode == "VK_ESCAPE" &&
        keys.modifiers.empty())) {
    return std::nullopt;
  }
  return keys;
}

// The same press: the same keys, or a number key with the modifiers of
// "Go to space 1 to 9".
bool SamePress(const Keys& a, const Keys& b) {
  if (a == b) {
    return true;
  }
  const auto digit = [](const Keys& keys) {
    return keys.key.size() == 1 && keys.key[0] >= '0' && keys.key[0] <= '9';
  };
  return a.modifiers == b.modifiers &&
         ((a.digits && digit(b)) || (b.digits && digit(a)));
}

Keys KeysFor(PrefService* prefs, std::string_view id) {
  const Shortcut* shortcut = FindShortcut(id);
  if (!shortcut) {
    return Keys();
  }
  const base::DictValue& saved = prefs->GetDict(kShortcutsPref);
  if (std::optional<Keys> keys = CleanKeys(saved.Find(id), *shortcut)) {
    return *keys;
  }
  // A default that came in an update, that another shortcut was given
  // before (a key the person chose): theirs stays, and this one has no keys
  // until they give it some. (Otherwise two rows may share keys, as in the
  // Firefox build: the editor says so.)
  if (!shortcut->added) {
    return shortcut->keys;
  }
  for (const auto [other_id, value] : saved) {
    const Shortcut* other = other_id == id ? nullptr : FindShortcut(other_id);
    if (!other) {
      continue;
    }
    if (std::optional<Keys> keys = CleanKeys(&value, *other);
        keys && SamePress(*keys, shortcut->keys)) {
      return Keys();
    }
  }
  return shortcut->keys;
}

bool IsChanged(PrefService* prefs, std::string_view id) {
  const Shortcut* shortcut = FindShortcut(id);
  return shortcut && KeysFor(prefs, id) != shortcut->keys;
}

bool SetShortcut(PrefService* prefs,
                 std::string_view id,
                 const std::optional<Keys>& keys) {
  const Shortcut* shortcut = FindShortcut(id);
  if (!shortcut || shortcut->fixed) {
    return false;
  }
  if (!keys || *keys == shortcut->keys) {
    if (prefs->GetDict(kShortcutsPref).contains(id)) {
      ScopedDictPrefUpdate(prefs, kShortcutsPref)->Remove(id);
    }
    return true;
  }
  const base::Value value(KeysToValue(*keys));
  const std::optional<Keys> clean = CleanKeys(&value, *shortcut);
  if (!clean) {
    return false;
  }
  ScopedDictPrefUpdate(prefs, kShortcutsPref)->Set(id, KeysToValue(*clean));
  return true;
}

void ResetShortcuts(PrefService* prefs) {
  prefs->ClearPref(kShortcutsPref);
}

int Matches(const Keys& keys, const KeyPress& press) {
  // (On a Mac there is no AltGr: Option is "alt".)
  if ((!kMac && (press.altgr || press.meta || keys.meta())) ||
      press.meta != keys.meta() || press.ctrl != keys.ctrl() || press.alt != keys.alt() ||
      press.shift != keys.shift()) {
    return 0;
  }
  if (keys.digits) {
    if (press.key_code >= ui::VKEY_1 && press.key_code <= ui::VKEY_9) {
      return press.key_code - ui::VKEY_0;
    }
    if (press.key_code >= ui::VKEY_NUMPAD1 &&
        press.key_code <= ui::VKEY_NUMPAD9) {
      return press.key_code - ui::VKEY_NUMPAD0;
    }
    return 0;
  }
  const ui::KeyboardCode code = KeyCodeOf(keys);
  return code != ui::VKEY_UNKNOWN && code == press.key_code ? 1 : 0;
}

std::optional<Hit> MatchShortcut(PrefService* prefs,
                                 const KeyPress& press,
                                 bool peek) {
  for (const Shortcut& shortcut : Shortcuts()) {
    if (shortcut.fixed || shortcut.command || shortcut.peek != peek) {
      continue;
    }
    if (const int hit = Matches(KeysFor(prefs, shortcut.id), press)) {
      return Hit{.id = shortcut.id, .digit = shortcut.keys.digits ? hit : 0};
    }
  }
  return std::nullopt;
}

void RegisterShortcutPrefs(PrefRegistrySimple* registry) {
  registry->RegisterDictionaryPref(kShortcutsPref);
}

}  // namespace arcla
