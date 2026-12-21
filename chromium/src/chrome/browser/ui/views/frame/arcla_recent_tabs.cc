// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_recent_tabs.h"

#include <algorithm>
#include <tuple>

#include "base/auto_reset.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "content/public/browser/web_contents.h"
#include "ui/events/event.h"
#include "ui/events/keycodes/keyboard_codes.h"

#if BUILDFLAG(IS_MAC)
#include "ui/views/event_monitor.h"
#endif

ArclaRecentTabs::ArclaRecentTabs(TabStripModel* model, int window_id)
    : model_(model), window_id_(window_id) {
  model_->AddObserver(this);
  NoteUsed(model_->GetActiveTab());
}

ArclaRecentTabs::~ArclaRecentTabs() = default;

bool ArclaRecentTabs::HandleKey(bool down,
                                int key_code,
                                bool ctrl,
                                bool shift,
                                bool alt) {
  if (!model_) {
    return false;
  }
  if (down && key_code == ui::VKEY_TAB && ctrl && !alt) {
    Step(/*back=*/!shift);
    return true;
  }
  if (!down && key_code == ui::VKEY_CONTROL) {
    End();
  }
  return false;
}

std::vector<tabs::TabInterface*> ArclaRecentTabs::InOrder() {
  std::vector<tabs::TabInterface*> tabs;
  const std::string space = arcla::ActiveSpace(window_id_);
  for (int i = 0; i < model_->count(); ++i) {
    content::WebContents* contents = model_->GetWebContentsAt(i);
    if (!arcla::TabData::IsHolder(contents) &&
        (space.empty() || model_->IsTabPinned(i) ||
         arcla::TabData::Get(contents, arcla::kSpaceKey) == space)) {
      tabs.push_back(model_->GetTabAtIndex(i));
    }
  }
  auto key = [this](tabs::TabInterface* tab) {
    auto it = used_.find(tab->GetHandle());
    return std::make_tuple(it == used_.end() ? 0 : it->second,
                           tab->GetContents()->GetLastActiveTimeTicks());
  };
  std::stable_sort(tabs.begin(), tabs.end(),
                   [&](tabs::TabInterface* a, tabs::TabInterface* b) {
                     return key(a) > key(b);
                   });
  return tabs;
}

tabs::TabInterface* ArclaRecentTabs::UsedLast(tabs::TabInterface* except) {
  for (tabs::TabInterface* tab : InOrder()) {
    if (tab != except) {
      return tab;
    }
  }
  return nullptr;
}

void ArclaRecentTabs::Step(bool back) {
  if (!at_) {
    // The order now (InOrder).
    std::vector<tabs::TabInterface*> tabs = InOrder();
    // The tab on screen is first, whatever the counts say.
    tabs::TabInterface* active = model_->GetActiveTab();
    auto it = std::find(tabs.begin(), tabs.end(), active);
    if (it != tabs.end()) {
      std::rotate(tabs.begin(), it, it + 1);
    }
    cycle_.clear();
    for (tabs::TabInterface* tab : tabs) {
      cycle_.push_back(tab->GetHandle());
    }
    at_ = 0;
  }
  const size_t n = cycle_.size();
  if (n < 2) {
    return;
  }
  // One further back (or forward), past tabs closed meanwhile.
  for (size_t tries = 0; tries < n; ++tries) {
    at_ = (*at_ + (back ? 1 : n - 1)) % n;
    if (tabs::TabInterface* tab = cycle_[*at_].Get()) {
      const int index = model_->GetIndexOfTab(tab);
      // All the way round is back to the tab the walk began on.
      if (index != TabStripModel::kNoTab) {
        base::AutoReset<bool> stepping(&stepping_, true);
        model_->ActivateTabAt(index);
        return;
      }
    }
  }
}

void ArclaRecentTabs::End() {
  if (!at_) {
    return;
  }
  at_.reset();
  cycle_.clear();
  NoteUsed(model_->GetActiveTab());
}

void ArclaRecentTabs::NoteUsed(tabs::TabInterface* tab) {
  // Closed tabs are forgotten.
  std::erase_if(used_, [](const auto& entry) { return !entry.first.Get(); });
  if (tab) {
    used_[tab->GetHandle()] = ++clock_;
  }
}

void ArclaRecentTabs::OnKeyEvent(ui::KeyEvent* event) {
  if (model_ && event->type() == ui::EventType::kKeyReleased &&
      event->key_code() == ui::VKEY_CONTROL) {
    End();
  }
}

#if BUILDFLAG(IS_MAC)
void ArclaRecentTabs::Watch(gfx::NativeWindow window) {
  monitor_ = views::EventMonitor::CreateWindowMonitor(
      this, window, {ui::EventType::kKeyReleased});
}

void ArclaRecentTabs::StopWatching() {
  monitor_.reset();
}

void ArclaRecentTabs::OnEvent(const ui::Event& event) {
  if (model_ && event.type() == ui::EventType::kKeyReleased &&
      event.AsKeyEvent()->key_code() == ui::VKEY_CONTROL) {
    End();
  }
}
#endif

void ArclaRecentTabs::OnTabStripModelDestroyed(TabStripModel* model) {
  model_ = nullptr;
}

void ArclaRecentTabs::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (!selection.active_tab_changed() || stepping_) {
    return;
  }
  // Another tab came on screen some other way (a click, a link): the walk
  // is over, and that tab is the one used last.
  at_.reset();
  cycle_.clear();
  NoteUsed(model_->GetActiveTab());
}
