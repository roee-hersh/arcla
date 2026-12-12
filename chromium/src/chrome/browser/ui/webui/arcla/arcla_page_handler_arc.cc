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

// "12 December", in local time.
std::string DayAndMonth(double ms) {
  static constexpr std::array<const char*, 12> kMonths = {
      "January", "February", "March",     "April",   "May",      "June",
      "July",    "August",   "September", "October", "November", "December"};
  base::Time::Exploded day;
  base::Time::FromMillisecondsSinceUnixEpoch(static_cast<int64_t>(ms))
      .LocalExplode(&day);
  if (!day.HasValidValues()) {
    return std::string();
  }
  return base::NumberToString(day.day_of_month) + " " +
         kMonths[static_cast<size_t>(day.month - 1)];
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
  }
  return read;
}

void ArclaPageHandler::FindArcSoon(bool offer) {
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce([] { return arcla::FindArc().has_value(); }),
      base::BindOnce(&ArclaPageHandler::OnArcFound, weak_factory_.GetWeakPtr(),
                     offer));
}

void ArclaPageHandler::OnArcFound(bool offer, bool found) {
  arc_found_ = found;
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  if (offer && found && prefs->GetBoolean(arcla::kArcOfferPref)) {
    prefs->SetBoolean(arcla::kArcOfferPref, false);
    ShowArcOffer();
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
  // (Arc's browser data, history, passwords and cookies, is not read by
  // this build yet.)
  const bool has_data = false;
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
  } else if (arc_->read->state) {
    const double date = arc_->read->state->date;
    content.title =
        date > 0
            ? "Arc was imported on " + DayAndMonth(date)
            : std::string("Arc was imported before");
    content.paragraphs = {
        "Import again to bring over what is new in Arc since then:"};
    content.bullets = {
        {.text = "new spaces, and new pinned tabs, folders, splits and "
                 "favourites in the spaces you have"},
        {.text = "tabs you closed or moved in Arcla stay closed or moved",
         .minus = true}};
    content.buttons = {{.id = "cancel", .label = "Cancel"},
                       {.id = "arc-choose",
                        .label = "Choose what to import\u2026",
                        .primary = true}};
    content.cancel = "cancel";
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
  const std::set<std::string>& ids = arc_->state.ids;
  const bool again = arc_->read->state.has_value();
  const std::vector<arcla::Space> spaces = Spaces();
  ArclaSheet::Content content;
  content.title = "Import from Arc";
  if (plan.readable) {
    bool first = true;
    for (size_t i = 0; i < plan.spaces.size(); ++i) {
      const arcla::ArcSpace& space = plan.spaces[i];
      // A space imported before and since deleted here stays deleted; one
      // still here gets what is new.
      const auto mine = arc_->state.spaces.find(space.arc_id);
      if (ids.contains(space.arc_id) &&
          (mine == arc_->state.spaces.end() ||
           !std::ranges::contains(spaces, mine->second, &arcla::Space::id))) {
        continue;
      }
      const arcla::FileCounts n =
          arcla::CountArcItems(arcla::ArcNew(space.pinned, ids));
      std::string count = base::NumberToString(n.tabs) + " pinned";
      if (n.folders) {
        count += " \u00B7 " + Count(n.folders, "folder");
      }
      if (n.splits) {
        count += " \u00B7 " + Count(n.splits, "split");
      }
      if (again && ids.contains(space.arc_id)) {
        count += " new";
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
    for (const arcla::ArcItem& favorite : plan.favorites) {
      favorites += ids.contains(favorite.arc_id) ? 0 : 1;
    }
    int unpinned = 0;
    for (const arcla::ArcSpace& space : plan.spaces) {
      unpinned +=
          arcla::CountArcItems(arcla::ArcNew(space.unpinned, ids)).tabs;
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
    const std::set<std::string>& ids = arc_->state.ids;
    for (const std::string& pick : sheet->picked()) {
      size_t index = 0;
      if (pick == "favorites") {
        for (const arcla::ArcItem& favorite : plan.favorites) {
          if (!ids.contains(favorite.arc_id)) {
            arc_->favorites.push_back(favorite);
          }
        }
      } else if (pick == "unpinned") {
        arc_->unpinned = true;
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
  arc_->tabs_step = !arc_->spaces.empty() || !arc_->favorites.empty();
  if (!arc_->tabs_step) {
    arc_.reset();
    if (sheet) {
      sheet->Close();
    }
    return;
  }
  arc_->running = true;
  ShowArcProgress();
  base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
      FROM_HERE, base::BindOnce(&ArclaPageHandler::ImportNextArcSpace,
                                weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ShowArcProgress() {
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    return;
  }
  ArclaSheet::Content content;
  content.title = "Importing from Arc\u2026";
  content.percent = 0;
  content.steps = {{.kind = "now", .text = "Spaces and tabs"}};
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
      if (folder_name.empty()) {
        AddArcFolder(item, space, item.title);
      } else {
        later.push_back(&item);
      }
      continue;
    }
    if (ids.contains(item.arc_id) ||
        std::ranges::any_of(item.items, [&ids](const arcla::ArcItem& tab) {
          return ids.contains(tab.arc_id);
        })) {
      continue;
    }
    AddImportedRow(ToFile(item), space, group, arc_->made,
                   /*loose=*/!pinned);
    ids.insert(item.arc_id);
    for (const arcla::ArcItem& tab : item.items) {
      ids.insert(tab.arc_id);
    }
  }
  for (const arcla::ArcItem* sub : later) {
    AddArcFolder(*sub, space,
                 Clip(folder_name + " \u203A " + sub->title, 200));
  }
}

void ArclaPageHandler::AddArcFolder(const arcla::ArcItem& folder,
                                    const std::string& space,
                                    const std::string& label) {
  TabStripModel* model = browser_->GetTabStripModel();
  arcla::ArcState& state = arc_->state;
  // One imported before: what is new in it goes into it, if it is still
  // here (and above the line when it is not).
  if (state.ids.contains(folder.arc_id)) {
    const auto known = state.folders.find(folder.arc_id);
    PlaceArcRows(folder.items, space, /*pinned=*/true,
                 GroupOf(model, known == state.folders.end()
                                    ? std::string()
                                    : known->second),
                 label);
    return;
  }
  state.ids.insert(folder.arc_id);
  arcla::FileItem file;
  file.type = arcla::FileItem::Type::kFolder;
  file.name = label;
  file.color = "grey";
  file.collapsed = false;
  const std::optional<tab_groups::TabGroupId> group =
      AddImportedFolder(file, space, arc_->made);
  if (!group) {
    return;
  }
  state.folders[folder.arc_id] = group->ToString();
  PlaceArcRows(folder.items, space, /*pinned=*/true, group, label);
  // As tidy as Arc keeps them: closed until opened.
  if (model->group_model() && model->group_model()->ContainsTabGroup(*group)) {
    model->ChangeTabGroupVisuals(
        *group, tab_groups::TabGroupVisualData(
                    base::UTF8ToUTF16(label), tab_groups::TabGroupColorId::kGrey,
                    /*is_collapsed=*/true));
  }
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
  // Spaces imported before (and still here) get only what is new.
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
  // Favourites are shared by every space. One already there is not added
  // again.
  std::set<std::string> have;
  for (int i = 0; i < model->IndexOfFirstNonPinnedTab(); ++i) {
    have.insert(model->GetWebContentsAt(i)->GetVisibleURL().spec());
  }
  for (const arcla::ArcItem& favorite : arc_->favorites) {
    if (arc_->stop) {
      break;
    }
    arc_->state.ids.insert(favorite.arc_id);
    if (!have.insert(GURL(favorite.url).spec()).second) {
      continue;
    }
    if (AddImportedTab(ToFile(favorite), Active(),
                       model->IndexOfFirstNonPinnedTab(),
                       /*pinned_row=*/false, std::nullopt,
                       /*favorite=*/true)) {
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
      base::BindOnce([](base::WeakPtr<ArclaPageHandler> self, bool saved) {
        if (self) {
          self->ShowArcResult();
        }
      }, weak_factory_.GetWeakPtr()));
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
  ArclaSheet::Content content;
  content.title = "Arc is in Arcla";
  content.steps = {{.kind = "ok", .text = std::move(made)}};
  if (const int left = arc_->read->plan.left) {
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
