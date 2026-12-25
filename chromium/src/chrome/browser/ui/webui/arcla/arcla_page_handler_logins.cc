// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// Logins per space (docs/firefox-design.md, "Logins per space"; the Firefox
// build's "Logins" part of arcla.js): the sidebar's side of it. What a set
// of logins is, and how a tab gets one as it is made, is in
// chrome/browser/arcla/logins.h.

#include <algorithm>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "base/functional/bind.h"
#include "base/functional/callback_helpers.h"
#include "base/location.h"
#include "base/task/sequenced_task_runner.h"
#include "base/strings/string_number_conversions.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/logins.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_tabrestore.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "components/sessions/content/content_serialized_navigation_builder.h"
#include "components/sessions/core/serialized_navigation_entry.h"
#include "components/sessions/core/serialized_user_agent_override.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/browser/navigation_entry.h"
#include "content/public/browser/web_contents.h"
#include "ui/base/page_transition_types.h"
#include "url/gurl.h"
#include "url/url_constants.h"

namespace {

std::string HandleId(tabs::TabInterface* tab) {
  return base::NumberToString(tab->GetHandle().raw_value());
}

// The value kept with a tab in the session: the id, or this for the
// profile's own logins (no value at all is a tab from before, or one made
// for a space: it has its space's).
std::string Saved(const std::string& logins) {
  return logins.empty() ? std::string(arcla::kOwnLoginsValue) : logins;
}

}  // namespace

std::string ArclaPageHandler::LoginsOfSpace(const std::string& space_id) const {
  return arcla::SpaceLogins(browser_->GetProfile(), space_id);
}

void ArclaPageHandler::MarkLogins() {
  if (browser_->GetProfile()->IsOffTheRecord()) {
    return;
  }
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    // (A placeholder keeps its page's: it never loads.)
    if (arcla::TabData::IsPlaceholder(contents)) {
      continue;
    }
    const std::string saved = Saved(arcla::LoginsOf(contents));
    if (arcla::TabData::Get(contents, arcla::kLoginsKey) != saved) {
      MarkValue(i, arcla::kLoginsKey, saved);
    }
  }
}

tabs::TabInterface* ArclaPageHandler::Reopen(tabs::TabInterface* tab,
                                             const std::string& logins) {
  TabStripModel* model = browser_->GetTabStripModel();
  int index = model->GetIndexOfTab(tab);
  if (index < 0 || browser_->GetProfile()->IsOffTheRecord()) {
    return nullptr;
  }
  content::WebContents* old = tab->GetContents();
  if (arcla::LoginsOf(old) == logins) {
    return tab;
  }
  // Its address and its way back.
  content::NavigationController& controller = old->GetController();
  std::vector<sessions::SerializedNavigationEntry> navs;
  int selected = 0;
  for (int i = 0; i < controller.GetEntryCount(); ++i) {
    content::NavigationEntry* entry = controller.GetEntryAtIndex(i);
    if (entry->IsInitialEntry()) {
      continue;
    }
    if (i == controller.GetCurrentEntryIndex()) {
      selected = static_cast<int>(navs.size());
    }
    navs.push_back(
        sessions::ContentSerializedNavigationBuilder::FromNavigationEntry(
            static_cast<int>(navs.size()), entry));
  }
  if (navs.empty()) {
    // Nothing loaded in it yet: where it was going, or a blank page.
    const GURL url = old->GetVisibleURL();
    navs.emplace_back();
    navs[0].set_index(0);
    navs[0].set_virtual_url(url.is_valid() ? url : GURL(url::kAboutBlankURL));
    navs[0].set_transition_type(ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
    navs[0].set_timestamp(base::Time::Now());
  }
  std::map<std::string, std::string> extra = arcla::TabData::All(old);
  extra[arcla::kLoginsKey] = Saved(logins);

  const std::string id = HandleId(tab);
  // A half of a split: the split is taken apart round it and put together
  // again with the new tab in its half.
  std::optional<HeldSplit> held = HoldSplit(id);
  index = model->GetIndexOfTab(tab);
  const bool on_screen = index == model->active_index();
  const bool favorite = model->IsTabPinned(index);
  const std::optional<tab_groups::TabGroupId> group =
      model->GetTabGroupForTab(index);

  content::WebContents* made = chrome::AddRestoredTab(
      browser_, navs, index + 1, selected, /*extension_app_id=*/std::string(),
      group, /*select=*/on_screen, /*pin=*/favorite, base::TimeTicks::Now(),
      base::Time::Now(), /*storage_namespace=*/nullptr,
      sessions::SerializedUserAgentOverride(), extra,
      /*from_session_restore=*/false, /*is_active_browser=*/std::nullopt);
  tabs::TabInterface* fresh =
      made ? tabs::TabInterface::GetFromContents(made) : nullptr;
  if (!fresh || model->GetIndexOfTab(fresh) < 0) {
    if (held) {
      Rejoin(*held);
    }
    return nullptr;
  }
  // The values it had are the new tab's, in this run and in the session.
  const int at = model->GetIndexOfTab(fresh);
  for (const auto& [key, value] : extra) {
    MarkValue(at, key.c_str(), value);
  }
  for (auto& [space, last] : last_tab_) {
    if (last == tab->GetHandle()) {
      last = fresh->GetHandle();
    }
  }
  const tabs::TabHandle old_handle = tab->GetHandle();
  index = model->GetIndexOfTab(tab);
  if (index >= 0) {
    model->CloseWebContentsAt(index, TabCloseTypes::CLOSE_NONE);
  }
  if (held) {
    if (held->moved == old_handle) {
      held->moved = fresh->GetHandle();
    }
    for (tabs::TabHandle& handle : held->tabs) {
      if (handle == old_handle) {
        handle = fresh->GetHandle();
      }
    }
    Rejoin(*held);
  }
  return fresh;
}

void ArclaPageHandler::QueueEnforceLogins() {
  if (logins_queued_ || browser_->GetProfile()->IsOffTheRecord()) {
    return;
  }
  logins_queued_ = true;
  // (The model takes no changes while it tells of one.)
  base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
      FROM_HERE,
      base::BindOnce(base::IgnoreResult(&ArclaPageHandler::EnforceLogins),
                     weak_factory_.GetWeakPtr()));
}

int ArclaPageHandler::EnforceLogins() {
  logins_queued_ = false;
  if (browser_->GetProfile()->IsOffTheRecord()) {
    return 0;
  }
  const std::vector<arcla::Space> spaces = Spaces();
  const auto kept = [&](const std::string& logins) {
    return logins.empty() ||
           std::ranges::any_of(spaces, [&](const arcla::Space& sp) {
             return sp.logins == logins || sp.own == logins;
           });
  };
  const auto space_of = [&](const std::string& id) -> const arcla::Space* {
    for (const arcla::Space& sp : spaces) {
      if (sp.id == id) {
        return &sp;
      }
    }
    return nullptr;
  };
  const arcla::Space* here = space_of(Active());
  TabStripModel* model = browser_->GetTabStripModel();
  // (By their handles: opening one again moves the others.)
  std::vector<std::pair<tabs::TabHandle, std::string>> moves;
  int rows = 0;
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    const tabs::TabHandle handle = model->GetTabAtIndex(i)->GetHandle();
    if (arcla::TabData::IsHolder(contents) ||
        arcla::TabData::IsPlaceholder(contents) ||
        logins_failed_.contains(handle.raw_value())) {
      continue;
    }
    const std::string had = arcla::LoginsOf(contents);
    if (model->IsTabPinned(i)) {
      // A favorite belongs to its logins, and waits with them while no
      // space on screen has them. One whose logins are gone (deleted with
      // their space) joins the space on screen.
      if (!kept(had) && here) {
        moves.emplace_back(handle, here->logins);
      }
      continue;
    }
    // Every other tab has its space's.
    const arcla::Space* space = space_of(SpaceOf(contents));
    if (space && space->logins != had) {
      moves.emplace_back(handle, space->logins);
      ++rows;
    }
  }
  for (const auto& [handle, logins] : moves) {
    tabs::TabInterface* tab = handle.Get();
    if (!tab) {
      continue;
    }
    tabs::TabInterface* fresh = Reopen(tab, logins);
    if (!fresh || arcla::LoginsOf(fresh->GetContents()) != logins) {
      // (Not again and again.)
      logins_failed_.insert((fresh ? fresh : tab)->GetHandle().raw_value());
    }
  }
  if (!moves.empty()) {
    SendPinnedRows();
  }
  return rows;
}

void ArclaPageHandler::SetSpaceLogins(const std::string& space_id,
                                      const std::string& like_space_id,
                                      SetSpaceLoginsCallback callback) {
  Profile* profile = browser_->GetProfile();
  std::vector<arcla::Space> spaces = Spaces();
  arcla::Space* space = nullptr;
  const arcla::Space* like = nullptr;
  for (arcla::Space& sp : spaces) {
    if (sp.id == space_id) {
      space = &sp;
    }
    if (!like_space_id.empty() && sp.id == like_space_id) {
      like = &sp;
    }
  }
  if (!space || (!like_space_id.empty() && (!like || like == space))) {
    std::move(callback).Run(0);
    return;
  }
  const std::string before = space->logins;
  const auto shared_by_others = [&](const std::string& logins) {
    return std::ranges::any_of(spaces, [&](const arcla::Space& sp) {
      return &sp != space && sp.logins == logins;
    });
  };
  if (like) {
    // (Its own are kept for going back to Own.)
    if (!shared_by_others(space->logins) && space->own.empty()) {
      space->own = space->logins;
    }
    space->logins = like->logins;
  } else if (shared_by_others(space->logins)) {
    // Own: the ones it had before it shared, if nobody else has them now;
    // else new ones, signed out everywhere. (Never the profile's own while
    // another space has them.)
    if (space->own.empty() || shared_by_others(space->own)) {
      space->own = arcla::NewLoginsId();
    }
    space->logins = space->own;
  }
  if (space->logins == before) {
    std::move(callback).Run(0);
    return;
  }
  reopened_ = 0;
  // (Saving tells every window, this one too: OnSpacesPrefChanged, which
  // opens the space's tabs again.)
  arcla::SaveSpaces(profile->GetPrefs(), spaces);
  std::move(callback).Run(reopened_);
}
