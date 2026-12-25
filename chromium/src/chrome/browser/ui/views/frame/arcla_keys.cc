// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_keys.h"

#include <string>
#include <utility>

#include "base/command_line.h"
#include "base/files/file_path.h"
#include "base/files/file_util.h"
#include "base/functional/bind.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/thread_pool.h"
#include "build/build_config.h"
#include "chrome/app/chrome_command_ids.h"
#include "chrome/browser/arcla/clean_link.h"
#include "chrome/browser/arcla/links.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_commands.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/views/frame/arcla_ai_panel.h"
#include "chrome/browser/ui/views/frame/arcla_capture.h"
#include "chrome/browser/ui/views/frame/arcla_little.h"
#include "chrome/browser/ui/views/frame/arcla_toast.h"
#include "chrome/browser/ui/views/frame/arcla_window_background.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/multi_contents_view.h"
#include "chrome/common/webui_url_constants.h"
#include "components/sessions/core/session_id.h"
#include "content/public/browser/web_contents.h"
#include "ui/base/clipboard/clipboard_buffer.h"
#include "ui/base/clipboard/scoped_clipboard_writer.h"
#include "ui/events/event_constants.h"
#include "url/gurl.h"
#include "url/url_constants.h"

namespace arcla_keys {

namespace {

int FlagsOf(const arcla::Keys& keys) {
  return (keys.ctrl() ? ui::EF_CONTROL_DOWN : 0) |
#if BUILDFLAG(IS_MAC)
         (keys.meta() ? ui::EF_COMMAND_DOWN : 0) |
#endif
         (keys.alt() ? ui::EF_ALT_DOWN : 0) |
         (keys.shift() ? ui::EF_SHIFT_DOWN : 0);
}

bool WriteTo(const base::FilePath& path, const std::string& text) {
  return base::WriteFile(path, text);
}

}  // namespace

Table::Table() = default;
Table::Table(Table&&) = default;
Table& Table::operator=(Table&&) = default;
Table::~Table() = default;

bool Table::Drops(const ui::Accelerator& accelerator, int command_id) const {
  if (arcla.contains(accelerator) || moved_to.contains(accelerator)) {
    return true;
  }
  if (sidebar && (command_id == IDC_TOGGLE_VERTICAL_TABS_COLLAPSE ||
                  command_id == IDC_SELECT_LAST_TAB ||
                  (command_id >= IDC_SELECT_TAB_0 &&
                   command_id <= IDC_SELECT_TAB_7))) {
    return true;
  }
  const auto moved = moved_from.find(command_id);
  return moved != moved_from.end() && moved->second == accelerator;
}

ui::Accelerator AcceleratorOf(const arcla::Keys& keys) {
  return ui::Accelerator(arcla::KeyCodeOf(keys), FlagsOf(keys));
}

Table Load(BrowserView* view) {
  Table table;
  BrowserWindowInterface* browser = view->browser();
  PrefService* prefs = browser->GetProfile()->GetPrefs();
  const bool little = arcla::IsLittle(browser->GetSessionID().id());
  table.sidebar =
      browser->GetType() == BrowserWindowInterface::Type::TYPE_NORMAL;
  for (const arcla::Shortcut& shortcut : arcla::Shortcuts()) {
    const arcla::Keys keys = arcla::KeysFor(prefs, shortcut.id);
    if (shortcut.command) {
      const ui::Accelerator now = AcceleratorOf(keys);
      if (keys != shortcut.keys && now.key_code() != ui::VKEY_UNKNOWN) {
        table.moved_from[shortcut.command] = AcceleratorOf(shortcut.keys);
        table.moved_to[now] = shortcut.command;
      }
      continue;
    }
    // Peek's keys are Peek's (ArclaPeekView); Ctrl+Tab is the recent tabs'.
    if (shortcut.fixed || shortcut.peek) {
      continue;
    }
    // A Little Arcla has no sidebar and no spaces: only its own key.
    const std::string id = shortcut.id;
    if (!(table.sidebar || (little && id == "littleArc"))) {
      continue;
    }
    if (keys.digits) {
      for (int digit = 1; digit <= 9; ++digit) {
        for (ui::KeyboardCode zero : {ui::VKEY_0, ui::VKEY_NUMPAD0}) {
          table.arcla[ui::Accelerator(
              static_cast<ui::KeyboardCode>(zero + digit), FlagsOf(keys))] = {
              .id = id, .digit = digit};
        }
      }
      continue;
    }
    const ui::Accelerator accelerator = AcceleratorOf(keys);
    if (accelerator.key_code() != ui::VKEY_UNKNOWN) {
      table.arcla[accelerator] = {.id = id, .digit = 0};
    }
  }
  // (The editor lets no two shortcuts have the same keys; if a file was
  // changed by hand, Arcla's own key wins.)
  std::erase_if(table.moved_to, [&](const auto& moved) {
    return table.arcla.contains(moved.first);
  });
  return table;
}

bool Run(BrowserView* view, const arcla::Hit& hit) {
  BrowserWindowInterface* browser = view->browser();
  const int window = browser->GetSessionID().id();
  if (hit.id == "pin") {
    return arcla::RunKey(window, arcla::Key::kPin);
  }
  if (hit.id == "nextSpace") {
    return arcla::RunKey(window, arcla::Key::kNextSpace);
  }
  if (hit.id == "previousSpace") {
    return arcla::RunKey(window, arcla::Key::kPreviousSpace);
  }
  if (hit.id == "space") {
    return hit.digit >= 1 &&
           arcla::RunKey(window, arcla::Key::kSpace, hit.digit - 1);
  }
  if (hit.id == "sidebar") {
    return chrome::ExecuteCommand(browser,
                                  IDC_TOGGLE_VERTICAL_TABS_COLLAPSE);
  }
  if (hit.id == "copyLink") {
    return CopyLink(view);
  }
  if (hit.id == "capture") {
    return ArclaCapture::Start(view);
  }
  // Split view: the sidebar adds a page (or makes a split) and closes the
  // page in use in one.
  if (hit.id == "addSplit") {
    return arcla::RunAction(window, "newSplit");
  }
  if (hit.id == "closeSplitPane") {
    return arcla::RunAction(window, "closeSplitPane");
  }
  if (hit.id == "ai") {
    // (No panel in a private window: the key stays the page's.)
    ArclaAiPanel* panel = view->arcla_ai_panel();
    if (!panel) {
      return false;
    }
    panel->Toggle();
    return true;
  }
  if (hit.id == "littleArc") {
    // An empty Little Arcla for a quick search.
    if (browser->GetProfile()->IsOffTheRecord()) {
      return false;
    }
    arcla_little::Open(browser->GetProfile(), GURL());
    return true;
  }
  return false;
}

bool CopyLink(BrowserView* view, bool markdown) {
  content::WebContents* contents = view->GetActiveWebContents();
  const GURL url = contents ? contents->GetVisibleURL() : GURL();
  // Not an empty page.
  if (!url.is_valid() || url.IsAboutBlank() ||
      url == GURL(chrome::kChromeUIArclaBlankURL) ||
      url.host() == chrome::kChromeUINewTabHost ||
      url.host() == chrome::kChromeUINewTabPageHost) {
    return false;
  }
  // The encoded address, as the address bar copies it: a look-alike name
  // stays visible as xn--...
  std::string text = arcla::CleanLink(url).spec();
  if (markdown) {
    // The title's own brackets are escaped, so that the link stays one.
    std::string title = base::UTF16ToUTF8(contents->GetTitle());
    if (title.empty()) {
      title = text;
    }
    std::string escaped;
    for (char c : title) {
      if (c == '[' || c == ']' || c == '\\') {
        escaped += '\\';
      }
      escaped += c;
    }
    // A bracket in the address would end the link early.
    base::ReplaceSubstringsAfterOffset(&text, 0, "(", "%28");
    base::ReplaceSubstringsAfterOffset(&text, 0, ")", "%29");
    text = "[" + escaped + "](" + text + ")";
  }
  const base::CommandLine* command_line =
      base::CommandLine::ForCurrentProcess();
  if (command_line->HasSwitch(arcla::kTestClipboardSwitch)) {
    base::ThreadPool::PostTask(
        FROM_HERE, {base::MayBlock()},
        base::BindOnce(
            base::IgnoreResult(&WriteTo),
            command_line->GetSwitchValuePath(arcla::kTestClipboardSwitch),
            text));
  } else {
    ui::ScopedClipboardWriter writer(ui::ClipboardBuffer::kCopyPaste);
    writer.WriteText(base::UTF8ToUTF16(text));
    // A private window's copy is kept out of the system's clipboard history.
    if (view->browser()->GetProfile()->IsOffTheRecord()) {
      writer.MarkAsConfidential();
    }
  }
  if (MultiContentsView* pages = view->multi_contents_view()) {
    if (ArclaToast* toast = pages->arcla_toast()) {
      toast->Show(markdown ? u"Copied link as Markdown" : u"Copied link",
                  ArclaWindowLook::For(view->browser(), view->GetWidget())
                      .dark);
    }
  }
  return true;
}

}  // namespace arcla_keys
