// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_ARC_IMPORT_H_
#define CHROME_BROWSER_ARCLA_ARC_IMPORT_H_

#include <array>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <vector>

#include "base/files/file_path.h"
#include "base/values.h"
#include "chrome/browser/arcla/spaces_file.h"

namespace arcla {

// Import from Arc: reading Arc's data (docs/firefox-design.md, "Import from
// Arc"; the Firefox build's arcla-arc.sys.mjs). The window's code asks this
// what Arc has and builds the spaces itself.
//
// Arc keeps its sidebar in StorableSidebar.json beside a Chromium "User
// Data" folder:
//   Windows  %LOCALAPPDATA%\Packages\TheBrowserCompany.Arc_<hash>\
//            LocalCache\Local\Arc
//   macOS    ~/Library/Application Support/Arc
// The way the sidebar file is read follows Firefox's ArcMigrationUtils
// (MPL-2.0, like this file). Arc's files are only ever read.

// Another folder laid out like Arc's (tests use it).
inline constexpr char kArcFolderSwitch[] = "arcla-arc-folder";
// Whether a new Arcla still offers the import (once).
inline constexpr char kArcOfferPref[] = "arcla.arc.offer";
// What was imported before, in the profile folder.
inline constexpr base::FilePath::CharType kArcStateFile[] =
    FILE_PATH_LITERAL("arcla-arc-import.json");

// Arc's folder; a path is empty when that part is missing.
struct ArcFolders {
  base::FilePath root;
  base::FilePath sidebar;
  base::FilePath user_data;
};
// Blocking. Nothing when there is no Arc.
std::optional<ArcFolders> FindArc();

// A row of Arc's sidebar, as Arcla will build it.
struct ArcItem {
  enum class Type { kTab, kSplit, kFolder };

  ArcItem();
  ArcItem(const ArcItem&);
  ArcItem(ArcItem&&);
  ArcItem& operator=(const ArcItem&);
  ArcItem& operator=(ArcItem&&);
  ~ArcItem();

  Type type = Type::kTab;
  std::string arc_id;
  // A tab: its address (http or https) and name.
  std::string url;
  // A tab's or a folder's name.
  std::string title;
  // A split's tabs (two to four), or a folder's rows.
  std::vector<ArcItem> items;
  // A favourite: the Arc profile it is in.
  std::string profile;
  // A folder that was Arc's live GitHub folder: "pulls" (Arc's lists your
  // pull requests); it becomes Arcla's GitHub folder.
  std::string github;
};

struct ArcSpace {
  ArcSpace();
  ArcSpace(const ArcSpace&);
  ArcSpace(ArcSpace&&);
  ArcSpace& operator=(const ArcSpace&);
  ArcSpace& operator=(ArcSpace&&);
  ~ArcSpace();

  std::string arc_id;
  std::string title;
  std::string icon;
  // Arc's colour (0-255 each), when it has one.
  std::optional<std::array<int, 3>> rgb;
  bool dark = false;
  // The Chromium profile folder of Arc this space uses.
  std::string profile;
  std::vector<ArcItem> pinned;
  std::vector<ArcItem> unpinned;
};

struct ArcPlan {
  ArcPlan();
  ArcPlan(const ArcPlan&);
  ArcPlan(ArcPlan&&);
  ArcPlan& operator=(const ArcPlan&);
  ArcPlan& operator=(ArcPlan&&);
  ~ArcPlan();

  // The sidebar file was understood.
  bool readable = false;
  std::vector<ArcSpace> spaces;
  // Of every Arc profile: an address once in each.
  std::vector<ArcItem> favorites;
  // What cannot come over (easels, notes, arc:// pages).
  int left = 0;
};

// What Arc's sidebar file holds.
ArcPlan ParseArcSidebar(const base::Value& json);
// Blocking. An unreadable plan when the file cannot be read.
ArcPlan ReadArcSidebar(const base::FilePath& path);

// A list's tabs (a split's counted), folders and splits.
FileCounts CountArcItems(const std::vector<ArcItem>& items);
// The rows of a list that are not in `ids`: what is new since the last
// import. A folder already imported gives its new rows' folder all the same
// (the builder puts them into the one here).
std::vector<ArcItem> ArcNew(const std::vector<ArcItem>& items,
                            const std::set<std::string>& ids);

// The colour among Arcla's eight nearest to Arc's: the nearest hue, or
// graphite for one that is nearly grey; lavender for none.
std::string NearestColour(const std::optional<std::array<int, 3>>& rgb);

// Blocking. The Arc profiles that hold browser data: their folder names.
std::vector<std::string> ArcProfiles(const base::FilePath& user_data);

// Import from Chrome: Google Chrome's "User Data" folder, laid out as Arc's
// (%LOCALAPPDATA%\Google\Chrome\User Data; on a Mac ~/Library/Application
// Support/Google/Chrome). Chrome's files are only ever read.
inline constexpr char kChromeFolderSwitch[] = "arcla-chrome-folder";
// Whether Arcla still offers to bring Chrome over (once, at a start; an
// Arcla made before the offer existed offers it too).
inline constexpr char kChromeOfferPref[] = "arcla.chrome.offer";
// Blocking. Empty when there is no Chrome.
base::FilePath FindChrome();
// Blocking. Chrome's profiles: folder and the name Chrome shows, first the
// folder "Default".
struct ChromeProfile {
  std::string folder;
  std::string name;
};
std::vector<ChromeProfile> ChromeProfiles(const base::FilePath& user_data);

// What was imported before: the Arc ids brought over (or chosen to leave),
// and what Arc's spaces and folders became here.
struct ArcState {
  ArcState();
  ArcState(const ArcState&);
  ArcState(ArcState&&);
  ArcState& operator=(const ArcState&);
  ArcState& operator=(ArcState&&);
  ~ArcState();

  // Milliseconds since 1970.
  double date = 0;
  std::set<std::string> ids;
  // Arc space id: Arcla space id.
  std::map<std::string, std::string> spaces;
  // Arc folder id: tab group id.
  std::map<std::string, std::string> folders;
};
// Blocking.
std::optional<ArcState> LoadArcState(const base::FilePath& profile_dir);
bool SaveArcState(const base::FilePath& profile_dir, const ArcState& state);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_ARC_IMPORT_H_
