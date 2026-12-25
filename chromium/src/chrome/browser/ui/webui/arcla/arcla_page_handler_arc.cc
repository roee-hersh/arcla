// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// Import from Arc (docs/firefox-design.md, "Import from Arc"; the Firefox
// build's setUpArcImport ... buildFromArc): the sheets, and building the
// spaces from what chrome/browser/arcla/arc_import.h read.

#include <algorithm>
#include <array>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "base/functional/bind.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/sequenced_task_runner.h"
#include "base/task/thread_pool.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/arc_import.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/spaces_file.h"
#include "chrome/browser/arcla/logins.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_group_model.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_sheet.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "components/prefs/pref_service.h"
#include "components/tab_groups/tab_group_color.h"
#include "components/tab_groups/tab_group_id.h"
#include "components/tab_groups/tab_group_visual_data.h"
#include "build/build_config.h"
#include "components/favicon/content/content_favicon_driver.h"
#include "components/tabs/public/tab_group.h"
#include "content/public/browser/web_contents.h"
#include "url/gurl.h"

namespace {

// "1 space", "2 spaces".
std::string Count(int n, const char* one, const char* many = nullptr) {
  return base::NumberToString(n) + " " +
         (n == 1 ? std::string(one)
                 : many ? std::string(many) : std::string(one) + "s");
}

arcla::FileItem ToFile(const arcla::ArcItem& item) {
  arcla::FileItem file;
  if (item.type == arcla::ArcItem::Type::kSplit) {
    file.type = arcla::FileItem::Type::kSplit;
    for (const arcla::ArcItem& tab : item.items) {
      file.items.push_back(ToFile(tab));
    }
  } else {
    file.url = item.url;
    file.title = item.title;
  }
  return file;
}

// At most `units` UTF-16 units, never half a character.
std::string Clip(const std::string& text, size_t units) {
  std::u16string wide = base::UTF8ToUTF16(text);
  if (wide.size() <= units) {
    return text;
  }
  wide.resize(units);
  if (wide.back() >= 0xD800 && wide.back() <= 0xDBFF) {
    wide.pop_back();
  }
  return base::UTF16ToUTF8(wide);
}

std::optional<tab_groups::TabGroupId> GroupOf(TabStripModel* model,
                                              const std::string& id) {
  if (id.empty() || !model->group_model()) {
    return std::nullopt;
  }
  for (const tab_groups::TabGroupId& group :
       model->group_model()->ListTabGroups()) {
    if (group.ToString() == id) {
      return group;
    }
  }
  return std::nullopt;
}

ArclaSheet::Button Close() {
  return {.id = "close", .label = "Close", .primary = true};
}

}  // namespace

ArclaPageHandler::ArcRead::ArcRead() = default;
ArclaPageHandler::ArcRead::~ArcRead() = default;
ArclaPageHandler::ArcImport::ArcImport() = default;
ArclaPageHandler::ArcImport::~ArcImport() = default;

// static
std::unique_ptr<ArclaPageHandler::ArcRead> ArclaPageHandler::ReadArc(
    const base::FilePath& profile_dir) {
  auto read = std::make_unique<ArcRead>();
  read->found = arcla::FindArc();
  if (!read->found) {
    return read;
  }
  if (!read->found->sidebar.empty()) {
    read->plan = arcla::ReadArcSidebar(read->found->sidebar);
  }
  read->state = arcla::LoadArcState(profile_dir);
  if (!read->found->user_data.empty()) {
    read->profiles = arcla::ArcProfiles(read->found->user_data);
    for (const arcla::ChromeProfile& profile :
         arcla::ChromeProfiles(read->found->user_data)) {
      read->profile_names[profile.folder] = profile.name;
    }
  }
  return read;
}

void ArclaPageHandler::FindArcSoon(bool offer, bool chrome_next) {
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce([] { return arcla::FindArc().has_value(); }),
      base::BindOnce(&ArclaPageHandler::OnArcFound, weak_factory_.GetWeakPtr(),
                     offer, chrome_next));
}

void ArclaPageHandler::OnArcFound(bool offer, bool chrome_next, bool found) {
  arc_found_ = found;
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  if (offer && found && prefs->GetBoolean(arcla::kArcOfferPref)) {
    prefs->SetBoolean(arcla::kArcOfferPref, false);
    ShowArcOffer();
    return;  // Chrome waits for the next start.
  }
  if (chrome_next) {
    FindChromeSoon();
  }
}

// 1: the offer on a new Arcla's first window.
void ArclaPageHandler::ShowArcOffer() {
  ArclaSheet* sheet = Sheet();
  if (!sheet || sheet->IsOpen() || arc_ || import_) {
    return;
  }
  ArclaSheet::Content content;
  content.logo = true;
  content.title = "Moving from Arc?";
  content.paragraphs = {
      "Bring everything over in one step: your spaces with their names, "
      "colours and icons, pinned tabs, folders, favourites and split views, "
      "plus history, saved passwords and sign-ins.",
      "Arc stays as it is. Nothing is changed or deleted there."};
  content.buttons = {
      {.id = "arc-later", .label = "Not now"},
      {.id = "arc-start", .label = "Import from Arc\u2026", .primary = true}};
  content.cancel = "arc-later";
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnArcSheet,
                                  weak_factory_.GetWeakPtr()));
}

// From the menu or the offer: read what Arc has, then let the person choose
// (3), after telling them about an earlier import (7) or a sidebar file that
// could not be read (8).
void ArclaPageHandler::ImportFromArc() {
  // One import at a time: a second one would bring the same tabs again.
  if (browser_->GetProfile()->IsOffTheRecord() || import_ ||
      (arc_ && arc_->running)) {
    return;
  }
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce(&ArclaPageHandler::ReadArc,
                     browser_->GetProfile()->GetPath()),
      base::BindOnce(&ArclaPageHandler::OnArcRead,
                     weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnArcRead(std::unique_ptr<ArcRead> read) {
  ArclaSheet* sheet = Sheet();
  if (!sheet || import_ || (arc_ && arc_->running)) {
    return;
  }
  const auto chosen = base::BindRepeating(&ArclaPageHandler::OnArcSheet,
                                          weak_factory_.GetWeakPtr());
  arc_found_ = read->found.has_value();
  arc_.reset();
  ArclaSheet::Content content;
  content.cancel = "close";
  if (!read->found) {
    content.title = "Arc was not found";
    content.paragraphs = {"Arcla looks for Arc where it installs itself. "
                          "Arc's data is not on this computer."};
    content.buttons = {Close()};
    sheet->Show(std::move(content), chosen);
    return;
  }
  arc_ = std::make_unique<ArcImport>();
  if (read->state) {
    arc_->state = *read->state;
  }
  arc_->read = std::move(read);
  const arcla::ArcPlan& plan = arc_->read->plan;
  const bool has_data = !arc_->read->profiles.empty();
  if (!plan.readable && has_data) {
    content.title = "Arc's sidebar could not be read";
    content.paragraphs = {
        "This Arc saves its spaces in a way Arcla does not know yet. "
        "History, passwords and sign-ins can still be imported.",
        "Please report it with the version of Arc in Arc \u203A About Arc."};
    content.buttons = {
        {.id = "cancel", .label = "Cancel"},
        {.id = "arc-choose", .label = "Import the rest", .primary = true}};
    content.cancel = "cancel";
    sheet->Show(std::move(content), chosen);
  } else if (!plan.readable) {
    content.title = "Nothing to import";
    content.paragraphs = {"Arc's folder is there, but neither its sidebar nor "
                          "its browser data could be read."};
    content.buttons = {Close()};
    sheet->Show(std::move(content), chosen);
  } else {
    ShowArcChooser();
  }
}

// 3: choose what comes over.
void ArclaPageHandler::ShowArcChooser() {
  ArclaSheet* sheet = Sheet();
  if (!sheet || !arc_ || arc_->running) {
    return;
  }
  const arcla::ArcPlan& plan = arc_->read->plan;
  const std::vector<arcla::Space> spaces = Spaces();
  ArclaSheet::Content content;
  content.title = "Import from Arc";
  if (plan.readable) {
    bool first = true;
    for (size_t i = 0; i < plan.spaces.size(); ++i) {
      const arcla::ArcSpace& space = plan.spaces[i];
      // Every space, each to be imported again if ticked: one still here
      // gets what it does not have, one deleted here is made again.
      const auto mine = arc_->state.spaces.find(space.arc_id);
      const bool here =
          mine != arc_->state.spaces.end() &&
          std::ranges::contains(spaces, mine->second, &arcla::Space::id);
      const arcla::FileCounts n = arcla::CountArcItems(space.pinned);
      std::string count = base::NumberToString(n.tabs) + " pinned";
      if (n.folders) {
        count += " \u00B7 " + Count(n.folders, "folder");
      }
      if (n.splits) {
        count += " \u00B7 " + Count(n.splits, "split");
      }
      if (here) {
        count += " \u00B7 into the one here";
      }
      ArclaSheet::Item item;
      item.swatch = "none";
      if (space.rgb) {
        item.rgb = base::NumberToString((*space.rgb)[0]) + "," +
                   base::NumberToString((*space.rgb)[1]) + "," +
                   base::NumberToString((*space.rgb)[2]);
      }
      item.name = (space.icon.empty() ? "" : space.icon + " ") + space.title;
      item.count = std::move(count);
      item.pick = "space:" + base::NumberToString(i);
      item.checked = true;
      if (first) {
        item.section = "Spaces";
        first = false;
      }
      content.items.push_back(std::move(item));
    }
    int favorites = 0;
    favorites = static_cast<int>(plan.favorites.size());
    int unpinned = 0;
    for (const arcla::ArcSpace& space : plan.spaces) {
      unpinned += arcla::CountArcItems(space.unpinned).tabs;
    }
    ArclaSheet::Item favorite;
    favorite.name = "Favourites";
    favorite.count = base::NumberToString(favorites);
    favorite.pick = "favorites";
    favorite.checked = favorites > 0;
    favorite.disabled = favorites == 0;
    if (first) {
      favorite.section = "Spaces";
    }
    content.items.push_back(std::move(favorite));
    ArclaSheet::Item today;
    today.name = "Today's unpinned tabs";
    today.count = base::NumberToString(unpinned);
    today.pick = "unpinned";
    today.disabled = unpinned == 0;
    content.items.push_back(std::move(today));
  }
  if (!arc_->read->profiles.empty()) {
    ArclaSheet::Item history;
    history.section = "From Arc's browser data";
    history.name = "History";
    history.pick = "history";
    history.checked = true;
    content.items.push_back(std::move(history));
    ArclaSheet::Item autofill;
    autofill.name = "Form fill: what you typed into forms, saved addresses";
    autofill.pick = "autofill";
    autofill.checked = true;
    content.items.push_back(std::move(autofill));
#if BUILDFLAG(IS_WIN)
    // (Arc's passwords can be read where its key can: on Windows.)
    ArclaSheet::Item passwords;
    passwords.name = "Saved passwords";
    passwords.pick = "passwords";
    passwords.checked = true;
    content.items.push_back(std::move(passwords));
#endif
#if !BUILDFLAG(IS_MAC)
    // (On a Mac the key is in the Keychain, which is not read yet.)
    ArclaSheet::Item cookies;
    cookies.name = "Stay signed in to sites (cookies)";
    cookies.pick = "cookies";
    cookies.checked = true;
    content.items.push_back(std::move(cookies));
#endif
  }
  content.needs_pick = true;
  content.buttons = {{.id = "cancel", .label = "Cancel"},
                     {.id = "arc-import", .label = "Import", .primary = true}};
  content.cancel = "cancel";
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnArcSheet,
                                  weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnArcSheet(const std::string& button) {
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    return;
  }
  if (button == "arc-start") {
    ImportFromArc();
    return;
  }
  if (arc_ && arc_->running) {
    if (button == "arc-stop") {
      arc_->stop = true;
    }
    return;
  }
  if (button == "arc-choose" && arc_) {
    ShowArcChooser();
    return;
  }
  if (button == "arc-import" && arc_ && !arc_->done) {
    const arcla::ArcPlan& plan = arc_->read->plan;
    for (const std::string& pick : sheet->picked()) {
      size_t index = 0;
      if (pick == "favorites") {
        // (One already a favourite here is not added twice:
        // FinishArcImport.)
        for (const arcla::ArcItem& favorite : plan.favorites) {
          arc_->favorites.push_back(favorite);
        }
      } else if (pick == "unpinned") {
        arc_->unpinned = true;
      } else if (pick == "history") {
        arc_->history = true;
      } else if (pick == "autofill") {
        arc_->autofill = true;
      } else if (pick == "passwords") {
        arc_->passwords = true;
      } else if (pick == "cookies") {
        arc_->cookies = true;
      } else if (pick.starts_with("space:") &&
                 base::StringToSizeT(pick.substr(6), &index) &&
                 index < plan.spaces.size()) {
        arc_->spaces.push_back(plan.spaces[index]);
      }
    }
    RunArcImport();
    return;
  }
  // Not now, Cancel, Close, Esc, Show my spaces. (The space first: closing
  // the sheet gives the focus to the page on screen.)
  const std::string first =
      button == "arc-show" && arc_ ? arc_->first_space : std::string();
  arc_.reset();
  if (!first.empty() &&
      std::ranges::contains(Spaces(), first, &arcla::Space::id)) {
    SwitchSpace(first);
  }
  sheet->Close();
}

// 4 and 5: import, a step at a time, then say what came over and what did
// not.
void ArclaPageHandler::RunArcImport() {
  ArclaSheet* sheet = Sheet();
  const auto step = [this](const char* label) {
    arc_->steps.push_back({.kind = "wait", .text = label, .note = ""});
    return static_cast<int>(arc_->steps.size()) - 1;
  };
  const bool has_data = !arc_->read->profiles.empty();
  if (!arc_->spaces.empty() || !arc_->favorites.empty()) {
    arc_->tabs_step = step("Spaces and tabs");
  }
  if (arc_->history && has_data) {
    arc_->history_step = step("History");
  }
  if (arc_->autofill && has_data) {
    arc_->autofill_step = step("Form fill");
  }
  if (arc_->passwords && has_data) {
    arc_->passwords_step = step("Passwords");
  }
  if (arc_->cookies && has_data) {
    arc_->cookies_step = step("Cookies");
  }
  if (arc_->steps.empty()) {
    arc_.reset();
    if (sheet) {
      sheet->Close();
    }
    return;
  }
  // Browser data comes from every Arc profile a chosen space uses (all of
  // them when no space was chosen).
  std::set<std::string> used;
  for (const arcla::ArcSpace& space : arc_->spaces) {
    used.insert(space.profile);
  }
  for (const arcla::ArcItem& favorite : arc_->favorites) {
    used.insert(favorite.profile);
  }
  std::vector<std::string> profiles;
  for (const std::string& profile : arc_->read->profiles) {
    if (used.empty() || used.contains(profile)) {
      profiles.push_back(profile);
    }
  }
  if (has_data) {
    arc_->data = std::make_unique<ArclaArcData>(
        browser_->GetProfile(), arc_->read->found->user_data,
        std::move(profiles));
  }
  arc_->running = true;
  ShowArcProgress();
  if (arc_->tabs_step < 0) {
    ArcHistoryStep();
    return;
  }
  StartArcStep(arc_->tabs_step);
  // Site icons, so the tabs, which come over unloaded, do not all show the
  // same letter.
  const auto gather = [this](const auto& self,
                             const std::vector<arcla::ArcItem>& items) -> void {
    for (const arcla::ArcItem& item : items) {
      if (item.type == arcla::ArcItem::Type::kTab) {
        arc_->urls.insert(item.url);
      } else {
        self(self, item.items);
      }
    }
  };
  for (const arcla::ArcSpace& space : arc_->spaces) {
    gather(gather, space.pinned);
    if (arc_->unpinned) {
      gather(gather, space.unpinned);
    }
  }
  gather(gather, arc_->favorites);
  if (arc_->data) {
    arc_->data->ImportIcons(
        std::vector<std::string>(arc_->urls.begin(), arc_->urls.end()),
        base::BindOnce(&ArclaPageHandler::OnArcIcons,
                       weak_factory_.GetWeakPtr()));
  } else {
    OnArcIcons(0);
  }
}

void ArclaPageHandler::OnArcIcons(int found) {
  base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
      FROM_HERE, base::BindOnce(&ArclaPageHandler::ImportNextArcSpace,
                                weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::StartArcStep(int step) {
  if (!arc_ || step < 0) {
    return;
  }
  arc_->steps[static_cast<size_t>(step)].kind = "now";
  ShowArcProgress();
}

void ArclaPageHandler::FinishArcStep(int step,
                                     bool ok,
                                     std::string text,
                                     std::string note) {
  if (!arc_ || step < 0) {
    return;
  }
  ArcImport::Step& done = arc_->steps[static_cast<size_t>(step)];
  done.kind = ok ? "ok" : "warn";
  done.text = std::move(text);
  done.note = std::move(note);
  ShowArcProgress();
}

void ArclaPageHandler::ShowArcProgress() {
  ArclaSheet* sheet = Sheet();
  if (!sheet || !arc_) {
    return;
  }
  ArclaSheet::Content content;
  content.title = "Importing from Arc\u2026";
  int done = 0;
  for (const ArcImport::Step& step : arc_->steps) {
    content.steps.push_back(
        {.kind = step.kind, .text = step.text, .note = step.note});
    done += step.kind == "ok" || step.kind == "warn" ? 1 : 0;
  }
  content.percent = 100 * done / static_cast<int>(arc_->steps.size());
  content.buttons = {{.id = "arc-stop", .label = "Stop"}};
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnArcSheet,
                                  weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::PlaceArcRows(
    const std::vector<arcla::ArcItem>& items,
    const std::string& space,
    bool pinned,
    std::optional<tab_groups::TabGroupId> group,
    const std::string& folder_name) {
  std::set<std::string>& ids = arc_->state.ids;
  // Folders inside this folder: their own folder, right after.
  std::vector<const arcla::ArcItem*> later;
  for (const arcla::ArcItem& item : items) {
    if (arc_->stop) {
      break;
    }
    if (item.type == arcla::ArcItem::Type::kFolder) {
      if (!group) {
        AddArcFolder(item, space, item.title, std::nullopt);
      } else {
        later.push_back(&item);
      }
      continue;
    }
    // Already in this space (by its address): not again. Anything else of
    // Arc's comes, though imported before and closed here since.
    // (A split's own row has no address: its tabs do.)
    std::set<std::string>& here = arc_->space_urls;
    const auto known = [&here](const std::string& url) {
      return !url.empty() && here.contains(GURL(url).spec());
    };
    if (known(item.url) ||
        std::ranges::any_of(item.items, [&known](const arcla::ArcItem& tab) {
          return known(tab.url);
        })) {
      continue;
    }
    if (!item.url.empty()) {
      here.insert(GURL(item.url).spec());
    }
    for (const arcla::ArcItem& tab : item.items) {
      if (!tab.url.empty()) {
        here.insert(GURL(tab.url).spec());
      }
    }
    AddImportedRow(ToFile(item), space, group, arc_->made,
                   /*loose=*/!pinned);
    ids.insert(item.arc_id);
    for (const arcla::ArcItem& tab : item.items) {
      ids.insert(tab.arc_id);
    }
  }
  for (const arcla::ArcItem* sub : later) {
    // A folder inside a folder, as in Arc.
    AddArcFolder(*sub, space, Clip(sub->title, 200), group);
  }
}

void ArclaPageHandler::AddArcFolder(
    const arcla::ArcItem& folder,
    const std::string& space,
    const std::string& label,
    std::optional<tab_groups::TabGroupId> parent) {
  TabStripModel* model = browser_->GetTabStripModel();
  arcla::ArcState& state = arc_->state;
  // One imported before and still here: what it does not have goes into
  // it. Gone since, it is made again. (A folder's id is new after a
  // restart: then it is the one of that name in the space.)
  std::optional<tab_groups::TabGroupId> here;
  if (const auto known = state.folders.find(folder.arc_id);
      known != state.folders.end()) {
    here = GroupOf(model, known->second);
  }
  if (!here && state.ids.contains(folder.arc_id) && model->group_model()) {
    for (const tab_groups::TabGroupId& group :
         model->group_model()->ListTabGroups()) {
      const TabGroup* found = model->group_model()->GetTabGroup(group);
      const gfx::Range tabs = found->ListTabs();
      if (base::UTF16ToUTF8(found->visual_data()->title()) == label &&
          !tabs.is_empty() &&
          SpaceOf(model->GetWebContentsAt(static_cast<int>(tabs.start()))) ==
              space) {
        here = group;
        break;
      }
    }
  }
  if (here) {
    state.folders[folder.arc_id] = here->ToString();
    PlaceArcRows(folder.items, space, /*pinned=*/true, here, label);
    if (!folder.github.empty() && !IsGithubFolder(*here)) {
      MakeGithubFolderOf(*here, folder.github);
    }
    return;
  }
  state.ids.insert(folder.arc_id);
  arcla::FileItem file;
  file.type = arcla::FileItem::Type::kFolder;
  file.name = label;
  file.color = "grey";
  file.collapsed = false;
  const std::optional<tab_groups::TabGroupId> group =
      AddImportedFolder(file, space, arc_->made, parent);
  if (!group) {
    return;
  }
  state.folders[folder.arc_id] = group->ToString();
  PlaceArcRows(folder.items, space, /*pinned=*/true, group, label);
  // Arc's live GitHub folder is Arcla's: its rows that are pull requests it
  // lists stay as its rows.
  if (!folder.github.empty()) {
    MakeGithubFolderOf(*group, folder.github);
  }
  // As tidy as Arc keeps them: closed until opened.
  if (model->group_model() && model->group_model()->ContainsTabGroup(*group)) {
    model->ChangeTabGroupVisuals(
        *group, tab_groups::TabGroupVisualData(
                    base::UTF8ToUTF16(label), tab_groups::TabGroupColorId::kGrey,
                    /*is_collapsed=*/true));
  }
}

std::string ArclaPageHandler::ArcProfileLogins(const std::string& folder) {
  if (folder.empty() || folder == "Default" || !arc_ || !arc_->read) {
    return std::string();
  }
  const auto named = arc_->read->profile_names.find(folder);
  return ProfileForImport(named != arc_->read->profile_names.end()
                              ? named->second
                              : folder);
}

std::optional<std::string> ArclaPageHandler::ArcProfileFound(
    const std::string& folder) const {
  if (folder.empty() || folder == "Default" || !arc_ || !arc_->read) {
    return std::string();
  }
  const auto named = arc_->read->profile_names.find(folder);
  const std::vector<arcla::SpaceProfile> profiles =
      arcla::LoadProfiles(browser_->GetProfile()->GetPrefs());
  if (const arcla::SpaceProfile* found = arcla::ProfileNamed(
          profiles, named != arc_->read->profile_names.end() ? named->second
                                                            : folder)) {
    return found->id;
  }
  return std::nullopt;
}

void ArclaPageHandler::ImportNextArcSpace() {
  if (!arc_ || !arc_->running) {
    return;
  }
  if (arc_->stop || arc_->next >= arc_->spaces.size()) {
    FinishArcImport();
    return;
  }
  const arcla::ArcSpace& from = arc_->spaces[arc_->next++];
  // A space imported before and still here gets what it does not have; one
  // deleted here since is made again.
  std::vector<arcla::Space> spaces = Spaces();
  std::string id;
  const auto known = arc_->state.spaces.find(from.arc_id);
  if (known != arc_->state.spaces.end() &&
      std::ranges::contains(spaces, known->second, &arcla::Space::id)) {
    id = known->second;
  } else {
    arcla::Space space{.id = arcla::NewSpaceId(),
                       .name = from.title,
                       .icon = from.icon,
                       .color = arcla::NearestColour(from.rgb),
                       .mode = from.dark ? "dark" : "auto",
                       .archive_after = 12,
                       .ai = ""};
    // Its Profile, as in Arc: the spaces of one Arc profile share one.
    space.logins = ArcProfileLogins(from.profile);
    id = space.id;
    spaces.push_back(std::move(space));
    arcla::SaveSpaces(browser_->GetProfile()->GetPrefs(), spaces);
    arc_->state.spaces[from.arc_id] = id;
    ++arc_->made.spaces;
  }
  arc_->state.ids.insert(from.arc_id);
  if (arc_->first_space.empty()) {
    arc_->first_space = id;
  }
  arc_->space_urls.clear();
  TabStripModel* tabs = browser_->GetTabStripModel();
  for (int i = 0; i < tabs->count(); ++i) {
    content::WebContents* tab = tabs->GetWebContentsAt(i);
    if (SpaceOf(tab) == id) {
      arc_->space_urls.insert(tab->GetVisibleURL().spec());
    }
  }
  PlaceArcRows(from.pinned, id, /*pinned=*/true, std::nullopt, std::string());
  if (arc_->unpinned) {
    PlaceArcRows(from.unpinned, id, /*pinned=*/false, std::nullopt,
                 std::string());
  }
  SendPinnedRows();
  base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
      FROM_HERE, base::BindOnce(&ArclaPageHandler::ImportNextArcSpace,
                                weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::FinishArcImport() {
  TabStripModel* model = browser_->GetTabStripModel();
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  // Favourites are in every space of their Profile: each in its Arc
  // profile's, as Arc keeps them (made by its spaces, just before). One already there (in that Profile) is not
  // added again.
  std::set<std::string> have;
  for (int i = 0; i < model->IndexOfFirstNonPinnedTab(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    have.insert(arcla::LoginsOf(contents) + " " +
                contents->GetVisibleURL().spec());
  }
  for (const arcla::ArcItem& favorite : arc_->favorites) {
    if (arc_->stop) {
      break;
    }
    arc_->state.ids.insert(favorite.arc_id);
    // (An Arc profile none of whose spaces came over has no Profile here:
    // its favourites go in the space on screen's, where they can be seen.)
    const std::string logins =
        ArcProfileFound(favorite.profile).value_or(LoginsOfSpace(Active()));
    if (!have.insert(logins + " " + GURL(favorite.url).spec()).second) {
      continue;
    }
    if (AddImportedTab(ToFile(favorite), Active(),
                       model->IndexOfFirstNonPinnedTab(),
                       /*pinned_row=*/false, std::nullopt,
                       /*favorite=*/true, &logins)) {
      ++arc_->made.favorites;
    }
  }
  // A new Arcla's own empty starting space is not wanted beside the ones
  // from Arc.
  if (arc_->made.spaces) {
    DropEmptyStarter(arc_->first_space);
  }
  arcla::ForgetStarterSpace(prefs);
  SendPinnedRows();
  // What was made is recorded, so importing again does not double it.
  arc_->state.date = base::Time::Now().InMillisecondsFSinceUnixEpoch();
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce(&arcla::SaveArcState, browser_->GetProfile()->GetPath(),
                     arc_->state),
      base::BindOnce(&ArclaPageHandler::OnArcTabsSaved,
                     weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnArcTabsSaved(bool saved) {
  if (!arc_) {
    return;
  }
  // Arc's icons for the tabs brought over, which have not loaded.
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    favicon::ContentFaviconDriver* driver =
        favicon::ContentFaviconDriver::FromWebContents(contents);
    if (driver && !driver->FaviconIsValid() &&
        arc_->urls.contains(contents->GetVisibleURL().spec())) {
      driver->FetchFavicon(contents->GetVisibleURL(),
                           /*is_same_document=*/false);
    }
  }
  const arcla::FileCounts& n = arc_->made;
  std::string made = Count(n.spaces, "space") + ", " + Count(n.tabs, "tab");
  if (n.folders) {
    made += ", " + Count(n.folders, "folder");
  }
  if (n.splits) {
    made += ", " + Count(n.splits, "split view");
  }
  if (n.favorites) {
    made += ", " + Count(n.favorites, "favourite");
  }
  FinishArcStep(arc_->tabs_step, true, std::move(made));
  ArcHistoryStep();
}

void ArclaPageHandler::ArcHistoryStep() {
  if (!arc_ || arc_->history_step < 0 || arc_->stop) {
    ArcAutofillStep();
    return;
  }
  StartArcStep(arc_->history_step);
  arc_->data->ImportHistory(base::BindOnce(&ArclaPageHandler::OnArcHistory,
                                           weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnArcHistory(int pages, bool failed) {
  if (!arc_) {
    return;
  }
  FinishArcStep(arc_->history_step, !failed,
                failed ? "History: " + base::NumberToString(pages) +
                             " pages, some could not be read"
                       : base::NumberToString(pages) + " history pages");
  ArcAutofillStep();
}

void ArclaPageHandler::ArcAutofillStep() {
  if (!arc_ || arc_->autofill_step < 0 || arc_->stop) {
    ArcPasswordsStep();
    return;
  }
  StartArcStep(arc_->autofill_step);
  arc_->data->ImportAutofill(base::BindOnce(
      [](base::WeakPtr<ArclaPageHandler> self, ArclaArcData::Autofill done) {
        if (!self || !self->arc_) {
          return;
        }
        self->FinishArcStep(
            self->arc_->autofill_step, !done.failed,
            Count(done.entries, "form entry", "form entries") + ", " +
                Count(done.addresses, "address", "addresses") +
                (done.failed ? " (some could not be read)" : ""));
        self->ArcPasswordsStep();
      },
      weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ArcPasswordsStep() {
  if (!arc_ || arc_->passwords_step < 0 || arc_->stop) {
    ArcCookiesStep();
    return;
  }
  StartArcStep(arc_->passwords_step);
  arc_->data->ImportPasswords(base::BindOnce(
      &ArclaPageHandler::OnArcPasswords, weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnArcPasswords(int added, bool failed) {
  if (!arc_) {
    return;
  }
  const int locked = arc_->data->passwords_app_bound();
  if (locked && !added) {
    FinishArcStep(arc_->passwords_step, false,
                  "Passwords: Arc locks them to itself",
                  "Only Arc can read them. Arc can save them to a file "
                  "(Passwords, Export); import it at "
                  "chrome://password-manager/settings.");
  } else {
    FinishArcStep(
        arc_->passwords_step, !failed && !locked,
        (failed ? "Passwords: " + base::NumberToString(added) +
                      " imported, some could not be read"
                : Count(added, "password")) +
            (locked ? ", " + base::NumberToString(locked) + " locked by Arc"
                    : ""));
  }
  ArcCookiesStep();
}

void ArclaPageHandler::ArcCookiesStep() {
  if (!arc_ || arc_->cookies_step < 0 || arc_->stop) {
    ArcStepsDone();
    return;
  }
  StartArcStep(arc_->cookies_step);
  arc_->data->ImportCookies(base::BindOnce(&ArclaPageHandler::OnArcCookies,
                                           weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnArcCookies(ArclaArcData::Cookies cookies) {
  if (!arc_) {
    return;
  }
  if (cookies.busy && !cookies.added) {
    FinishArcStep(arc_->cookies_step, false, "Cookies: Arc is still open",
                  "Quit Arc and choose Import from Arc\u2026 again to stay "
                  "signed in. Everything else is done and will not be "
                  "doubled.");
  } else if (cookies.app_bound && !cookies.added) {
    FinishArcStep(arc_->cookies_step, false,
                  "Cookies: Arc locks them to itself",
                  "This Arc encrypts its cookies so that only Arc can read "
                  "them. Sign in to your sites again in Arcla.");
  } else {
    const int bad = cookies.unreadable + cookies.app_bound;
    FinishArcStep(
        arc_->cookies_step, !bad && !cookies.busy,
        Count(cookies.added, "cookie") +
            (bad ? ", " + base::NumberToString(bad) + " could not be read"
                 : "") +
            (cookies.busy
                 ? " (Arc is open: quit it and import again for the rest)"
                 : ""));
  }
  ArcStepsDone();
}

void ArclaPageHandler::ArcStepsDone() {
  if (!arc_) {
    return;
  }
  if (arc_->tabs_step >= 0) {
    // (Saved with the tabs.)
    ShowArcResult();
    return;
  }
  // An import of browser data alone is an import too: the next one says
  // when it was.
  if (arc_->state.date == 0) {
    arc_->state.date = base::Time::Now().InMillisecondsFSinceUnixEpoch();
  }
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce(&arcla::SaveArcState, browser_->GetProfile()->GetPath(),
                     arc_->state),
      base::BindOnce(
          [](base::WeakPtr<ArclaPageHandler> self, bool saved) {
            if (self) {
              self->ShowArcResult();
            }
          },
          weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ShowArcResult() {
  if (!arc_) {
    return;
  }
  arc_->running = false;
  arc_->done = true;
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    arc_.reset();
    return;
  }
  ArclaSheet::Content content;
  bool any = false;
  for (const ArcImport::Step& step : arc_->steps) {
    const bool ended = step.kind == "ok" || step.kind == "warn";
    any |= step.kind == "ok";
    content.steps.push_back({.kind = ended ? step.kind : "skip",
                             .text = step.text,
                             .note = step.note});
  }
  content.title = any ? "Arc is in Arcla" : "Import from Arc";
  if (const int left = arc_->tabs_step >= 0 ? arc_->read->plan.left : 0) {
    content.notes.push_back(
        Count(left, "thing") +
        " only Arc can open (easels, notes, arc:// pages) stayed in Arc.");
  }
  if (arc_->stop) {
    content.notes.push_back(
        "Stopped. What was imported is kept; import again for the rest.");
  }
  if (arc_->first_space.empty()) {
    content.buttons = {Close()};
  } else {
    content.buttons = {
        {.id = "arc-show", .label = "Show my spaces", .primary = true}};
  }
  content.cancel = "close";
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnArcSheet,
                                  weak_factory_.GetWeakPtr()));
}
