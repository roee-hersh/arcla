// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_RECENT_TABS_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_RECENT_TABS_H_

#include <cstdint>
#include <map>
#include <optional>
#include <vector>

#include "base/memory/raw_ptr.h"
#include "build/build_config.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "components/tabs/public/tab_interface.h"
#include "ui/events/event_handler.h"

#if BUILDFLAG(IS_MAC)
#include <memory>

#include "ui/events/event_observer.h"
#include "ui/gfx/native_ui_types.h"

namespace views {
class EventMonitor;
}
#endif

class TabStripModel;

// Ctrl+Tab in Arcla (docs/firefox-status.md, "Ctrl+Tab in the order tabs were
// used"): the tab used last, and with Ctrl still held each further Tab goes
// one further back (Shift+Tab one forward); letting go of Ctrl makes the tab
// on screen the one used last. The tabs in between count as not used. Tabs
// the sidebar does not show (a folder's holder, another space's tabs) are
// never gone to; favorites are in every space.
class ArclaRecentTabs : public TabStripModelObserver,
#if BUILDFLAG(IS_MAC)
                        public ui::EventObserver,
#endif
                        public ui::EventHandler {
 public:
  // `window_id`: the window's session id, for its space on screen.
  ArclaRecentTabs(TabStripModel* model, int window_id);
  ArclaRecentTabs(const ArclaRecentTabs&) = delete;
  ArclaRecentTabs& operator=(const ArclaRecentTabs&) = delete;
  ~ArclaRecentTabs() override;

  // A key going down or up anywhere in the window. True when it was Ctrl+Tab
  // and is used up here.
  bool HandleKey(bool down, int key_code, bool ctrl, bool shift, bool alt);

  // The space's tab used last other than `except` (favorites count, a
  // folder's holder does not), or null.
  tabs::TabInterface* UsedLast(tabs::TabInterface* except);

  // ui::EventHandler, before the window's own parts see a key: letting go
  // of Ctrl ends the walk even when the page under it ignores the key (a page
  // takes no keys after one the browser used, until the next key is pressed).
  void OnKeyEvent(ui::KeyEvent* event) override;

#if BUILDFLAG(IS_MAC)
  // A Mac window has no event handlers of this kind: its events are watched
  // instead, from when it is there until it goes.
  void Watch(gfx::NativeWindow window);
  void StopWatching();
  // The menu's Ctrl+Tab and Ctrl+Shift+Tab, which the window takes before any
  // page or view sees the keys.
  void StepFromCommand(bool back) { Step(back); }

  // ui::EventObserver:
  void OnEvent(const ui::Event& event) override;
  // (Not hiding ui::EventHandler's of the same name.)
  using ui::EventHandler::OnEvent;
#endif

  // TabStripModelObserver:
  void OnTabStripModelChanged(TabStripModel* tab_strip_model,
                              const TabStripModelChange& change,
                              const TabStripSelectionChange& selection) override;
  void OnTabStripModelDestroyed(TabStripModel* model) override;

 private:
  // The space's tabs, used last first; tabs never used here (put back from
  // the last session) after them, the one shown last first.
  std::vector<tabs::TabInterface*> InOrder();
  void Step(bool back);
  void End();
  void NoteUsed(tabs::TabInterface* tab);

  raw_ptr<TabStripModel> model_;
  const int window_id_;
  // When each tab was last used, counted up.
  std::map<tabs::TabHandle, uint64_t> used_;
  uint64_t clock_ = 0;
  // While Ctrl is held: the tabs as they were ordered when it began, and
  // where in them the tab on screen is.
  std::vector<tabs::TabHandle> cycle_;
  std::optional<size_t> at_;
  bool stepping_ = false;
#if BUILDFLAG(IS_MAC)
  std::unique_ptr<views::EventMonitor> monitor_;
#endif
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_RECENT_TABS_H_
