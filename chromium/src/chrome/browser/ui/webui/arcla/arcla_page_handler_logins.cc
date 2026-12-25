// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// Logins per space and Profiles, as in Arc (docs/firefox-design.md, "Logins
// per space"; the Firefox build's "Logins" part of arcla.js): the sidebar's
// side of it. What a set of logins is, and how a tab gets one as it is made,
// is in chrome/browser/arcla/logins.h; the list of Profiles in
// chrome/browser/arcla/spaces.h.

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
#include "base/strings/string_util.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/logins.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_tabrestore.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_sheet.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "chrome/browser/ui/webui/arcla/arcla_space_history.h"
#include "components/prefs/pref_service.h"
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
  const std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(browser_->GetProfile()->GetPrefs());
  const auto kept = [&](const std::string& logins) {
    return arcla::ProfileOf(profiles, logins) ||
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
      // A favorite belongs to its Profile, and waits with it while no
      // space on screen has it. One whose Profile is gone (deleted) goes to
      // Default, as the Profile's spaces did.
      if (!kept(had)) {
        moves.emplace_back(handle, std::string());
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

std::string ArclaPageHandler::ProfileNameError(const std::string& name,
                                               const std::string& except) const {
  const std::string clean = arcla::CleanProfileName(name);
  if (clean.empty()) {
    return "Give the Profile a name.";
  }
  const std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(browser_->GetProfile()->GetPrefs());
  const arcla::SpaceProfile* taken = arcla::ProfileNamed(profiles, clean);
  if (taken && (taken->id != except || except.empty())) {
    return "A Profile with that name already exists.";
  }
  return std::string();
}

void ArclaPageHandler::MoveSpaceToProfile(const std::string& space_id,
                                          const std::string& profile_id) {
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord() ||
      !arcla::ProfileOf(arcla::LoadProfiles(profile->GetPrefs()), profile_id)) {
    return;
  }
  std::vector<arcla::Space> spaces = Spaces();
  bool changed = false;
  for (arcla::Space& space : spaces) {
    if (space.id == space_id && space.logins != profile_id) {
      space.logins = profile_id;
      changed = true;
    }
  }
  if (changed) {
    // (Saving tells every window, this one too: OnSpacesPrefChanged, which
    // opens the space's tabs again.)
    arcla::SaveSpaces(profile->GetPrefs(), spaces);
  }
}

void ArclaPageHandler::SetSpaceProfile(const std::string& space_id,
                                       const std::string& profile_id) {
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord()) {
    return;
  }
  const std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(profile->GetPrefs());
  const arcla::SpaceProfile* to = arcla::ProfileOf(profiles, profile_id);
  const std::vector<arcla::Space> spaces = Spaces();
  const auto space = std::ranges::find(spaces, space_id, &arcla::Space::id);
  if (!to || space == spaces.end() || space->logins == profile_id) {
    return;
  }
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    MoveSpaceToProfile(space_id, profile_id);
    return;
  }
  // Asked first, in Arc's words (less what Arcla does not keep apart:
  // extensions are shared).
  ArclaSheet::Content content;
  content.title =
      "Move \u201c" + space->name + "\u201d to \u201c" + to->name + "\u201d?";
  content.paragraphs = {
      "Each Profile has different browser data, so your " + space->name +
          " Space might look a little different!",
      "For example, you might get logged out of some websites, see "
      "different Favorites up top, or see different pages suggested as you "
      "type."};
  content.buttons = {{"cancel", "Cancel", false}, {"move", "Move Space", true}};
  content.cancel = "cancel";
  sheet->Show(std::move(content),
              base::BindRepeating(
                  [](base::WeakPtr<ArclaPageHandler> self,
                     const std::string& moved, const std::string& onto,
                     const std::string& id) {
                    if (!self) {
                      return;
                    }
                    if (ArclaSheet* shown = self->Sheet()) {
                      shown->Close();
                    }
                    if (id == "move") {
                      self->MoveSpaceToProfile(moved, onto);
                    }
                  },
                  weak_factory_.GetWeakPtr(), space_id, profile_id));
}

void ArclaPageHandler::NewProfile(const std::string& name,
                                  const std::string& space_id,
                                  NewProfileCallback callback) {
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord()) {
    std::move(callback).Run("A private window has no Profiles.");
    return;
  }
  if (std::string error = ProfileNameError(name, std::string());
      !error.empty()) {
    std::move(callback).Run(std::move(error));
    return;
  }
  std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(profile->GetPrefs());
  const std::string id = arcla::NewLoginsId();
  profiles.push_back({.id = id, .name = arcla::CleanProfileName(name)});
  arcla::SaveProfiles(profile->GetPrefs(), profiles);
  // A new Profile starts fresh: the space has nothing there to lose.
  if (!space_id.empty()) {
    MoveSpaceToProfile(space_id, id);
  }
  std::move(callback).Run(std::string());
}

void ArclaPageHandler::RenameProfile(const std::string& profile_id,
                                     const std::string& name,
                                     RenameProfileCallback callback) {
  Profile* profile = browser_->GetProfile();
  std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(profile->GetPrefs());
  const auto it =
      std::ranges::find(profiles, profile_id, &arcla::SpaceProfile::id);
  if (profile->IsOffTheRecord() || profile_id.empty() ||
      it == profiles.end()) {
    std::move(callback).Run(std::string());
    return;
  }
  if (std::string error = ProfileNameError(name, profile_id); !error.empty()) {
    std::move(callback).Run(std::move(error));
    return;
  }
  it->name = arcla::CleanProfileName(name);
  arcla::SaveProfiles(profile->GetPrefs(), profiles);
  std::move(callback).Run(std::string());
}

void ArclaPageHandler::DeleteProfile(const std::string& profile_id) {
  Profile* profile = browser_->GetProfile();
  const std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(profile->GetPrefs());
  const arcla::SpaceProfile* gone = arcla::ProfileOf(profiles, profile_id);
  if (profile->IsOffTheRecord() || profile_id.empty() || !gone) {
    return;
  }
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    return;
  }
  std::vector<std::string> users;
  for (const arcla::Space& space : Spaces()) {
    if (space.logins == profile_id) {
      users.push_back(space.name);
    }
  }
  ArclaSheet::Content content;
  content.title = "Delete \u201c" + gone->name + "\u201d?";
  content.paragraphs = {"Deleting \u201c" + gone->name +
                        "\u201d will permanently remove any cookies, history, "
                        "and logins that belong to this Profile."};
  if (!users.empty()) {
    content.paragraphs.push_back(
        (users.size() == 1 ? "The Space " : "The Spaces ") +
        base::JoinString(users, ", ") + (users.size() == 1 ? " moves" : " move") +
        " to " + arcla::kDefaultProfileName + ".");
  }
  content.paragraphs.push_back("This action cannot be undone.");
  content.buttons = {{"cancel", "Cancel", false},
                     {"delete", "Delete Profile", true}};
  content.cancel = "cancel";
  sheet->Show(std::move(content),
              base::BindRepeating(
                  [](base::WeakPtr<ArclaPageHandler> self,
                     const std::string& deleted, const std::string& id) {
                    if (!self) {
                      return;
                    }
                    if (ArclaSheet* shown = self->Sheet()) {
                      shown->Close();
                    }
                    if (id == "delete") {
                      self->DeleteProfilesNow({deleted});
                    }
                  },
                  weak_factory_.GetWeakPtr(), profile_id));
}

void ArclaPageHandler::DeleteUnusedProfiles() {
  Profile* profile = browser_->GetProfile();
  ArclaSheet* sheet = Sheet();
  if (profile->IsOffTheRecord() || !sheet) {
    return;
  }
  const std::vector<arcla::Space> spaces = Spaces();
  std::vector<std::string> ids;
  std::vector<std::string> names;
  for (const arcla::SpaceProfile& each :
       arcla::LoadProfiles(profile->GetPrefs())) {
    if (!each.id.empty() &&
        !std::ranges::contains(spaces, each.id, &arcla::Space::logins)) {
      ids.push_back(each.id);
      names.push_back(each.name);
    }
  }
  if (ids.empty()) {
    return;
  }
  ArclaSheet::Content content;
  content.title = "Delete unused Profiles?";
  content.paragraphs = {
      "Deleting unused Profiles will permanently remove any cookies, history, "
      "and logins that belong to those Profiles.",
      "The unused Profiles to be deleted are: " + base::JoinString(names, ", ") +
          ".",
      "This action cannot be undone."};
  content.buttons = {{"cancel", "Cancel", false},
                     {"delete", "Delete Profiles", true}};
  content.cancel = "cancel";
  sheet->Show(std::move(content),
              base::BindRepeating(
                  [](base::WeakPtr<ArclaPageHandler> self,
                     const std::vector<std::string>& unused,
                     const std::string& id) {
                    if (!self) {
                      return;
                    }
                    if (ArclaSheet* shown = self->Sheet()) {
                      shown->Close();
                    }
                    if (id != "delete") {
                      return;
                    }
                    // (Only those still unused: a space may have been put
                    // on one while this was asked.)
                    const std::vector<arcla::Space> now = self->Spaces();
                    std::vector<std::string> still;
                    for (const std::string& each : unused) {
                      if (!std::ranges::contains(now, each,
                                                 &arcla::Space::logins)) {
                        still.push_back(each);
                      }
                    }
                    self->DeleteProfilesNow(still);
                  },
                  weak_factory_.GetWeakPtr(), std::move(ids)));
}

void ArclaPageHandler::DeleteProfilesNow(const std::vector<std::string>& ids) {
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord()) {
    return;
  }
  PrefService* prefs = profile->GetPrefs();
  // Their spaces go to Default first (their tabs open again with its logins
  // in every window), then their history, then the Profiles (their favorites
  // follow: Default's), then their cookies and site storage.
  std::vector<arcla::Space> spaces = Spaces();
  bool moved = false;
  for (arcla::Space& space : spaces) {
    if (!space.logins.empty() && std::ranges::contains(ids, space.logins)) {
      space.logins.clear();
      moved = true;
    }
  }
  if (moved) {
    arcla::SaveSpaces(prefs, spaces);
  }
  // Their history: the pages visited only in them leave the browser's too.
  arcla::SpaceHistory* history = arcla::SpaceHistory::For(profile);
  if (history) {
    for (const std::string& id : ids) {
      history->ForgetProfile(id);
    }
  }
  std::vector<arcla::SpaceProfile> profiles = arcla::LoadProfiles(prefs);
  std::erase_if(profiles, [&](const arcla::SpaceProfile& each) {
    return !each.id.empty() && std::ranges::contains(ids, each.id);
  });
  arcla::SaveProfiles(prefs, profiles);
  EnforceLogins();
  for (const std::string& id : ids) {
    if (!id.empty()) {
      arcla::DeleteLogins(profile, id);
    }
  }
  if (history) {
    history->Tidy();
  }
}

std::string ArclaPageHandler::ProfileForImport(const std::string& name) {
  Profile* profile = browser_->GetProfile();
  const std::string clean = arcla::CleanProfileName(name);
  if (profile->IsOffTheRecord() || clean.empty()) {
    return std::string();
  }
  std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(profile->GetPrefs());
  if (const arcla::SpaceProfile* known = arcla::ProfileNamed(profiles, clean)) {
    return known->id;
  }
  const std::string id = arcla::NewLoginsId();
  profiles.push_back({.id = id, .name = clean});
  arcla::SaveProfiles(profile->GetPrefs(), profiles);
  return id;
}
