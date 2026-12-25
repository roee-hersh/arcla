// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/arc_import.h"

#include <algorithm>
#include <cmath>
#include <string_view>
#include <unordered_map>
#include <utility>

#include "base/command_line.h"
#include "base/files/file_enumerator.h"
#include "base/files/file_util.h"
#include "base/files/important_file_writer.h"
#include "base/json/json_reader.h"
#include "base/json/json_writer.h"
#include "base/memory/raw_ref.h"
#include "base/path_service.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversion_utils.h"
#include "base/strings/utf_string_conversions.h"
#include "build/build_config.h"
#include "chrome/browser/arcla/spaces.h"
#include "url/gurl.h"

namespace arcla {

namespace {

constexpr int kMaxDepth = 32;
constexpr char kDefaultProfile[] = "Default";
// Arc's own hidden profile, not one the user made.
constexpr char kSystemProfile[] = "__ARC_SYSTEM_PROFILE";
// A file of tens of megabytes is far beyond any real sidebar.
constexpr size_t kMaxSidebarBytes = 64 * 1024 * 1024;

// Arc's built-in space icons, by name, as the nearest emoji.
constexpr struct {
  const char* name;
  const char* emoji;
} kIcons[] = {
    {"planet", "\U0001FA90"}, {"briefcase", "\U0001F4BC"},
    {"book", "\U0001F4D6"},   {"code", "\U0001F4BB"},
    {"star", "\u2B50"},       {"heart", "\u2764\uFE0F"},
    {"house", "\U0001F3E0"},  {"home", "\U0001F3E0"},
};

// Arc writes Swift dictionaries as flat lists: [key, value, key, value...].
using PairList = std::vector<std::pair<const base::Value*, const base::Value*>>;
PairList Pairs(const base::ListValue* list) {
  PairList out;
  if (list) {
    for (size_t i = 0; i + 1 < list->size(); i += 2) {
      out.emplace_back(&(*list)[i], &(*list)[i + 1]);
    }
  }
  return out;
}
PairList Pairs(const base::Value* list) {
  return Pairs(list ? list->GetIfList() : nullptr);
}

std::string Text(const std::string* value) {
  return value ? std::string(base::TrimWhitespaceASCII(*value, base::TRIM_ALL))
               : std::string();
}

// At most `units` UTF-16 units of `text` (as the Firefox build's slice),
// never half a character.
std::string Clip(const std::string& text, size_t units) {
  std::u16string wide = base::UTF8ToUTF16(text);
  if (wide.size() <= units) {
    return text;
  }
  wide.resize(units);
  if (!wide.empty() && wide.back() >= 0xD800 && wide.back() <= 0xDBFF) {
    wide.pop_back();
  }
  return base::UTF16ToUTF8(wide);
}

bool IsFolderName(const std::string& name) {
  return !name.empty() && name != "." && name != ".." &&
         name.find_first_of("/\\") == std::string::npos;
}

// The Chromium profile folder an Arc profile marker names: { default: ... }
// or { custom: { _0: { directoryBasename } } }.
std::string ProfileOf(const base::Value* marker) {
  if (marker && marker->is_dict()) {
    const std::string* dir = marker->GetDict().FindStringByDottedPath(
        "custom._0.directoryBasename");
    if (dir && IsFolderName(*dir)) {
      return *dir;
    }
  }
  return kDefaultProfile;
}

// "pinned" / "unpinned", written as a string, or (older Arc) as an object
// { pinned: {} }.
std::string MarkerName(const base::Value* key) {
  if (!key) {
    return std::string();
  }
  if (key->is_string()) {
    return key->GetString();
  }
  if (key->is_dict() && !key->GetDict().empty()) {
    return key->GetDict().begin()->first;
  }
  return std::string();
}

// Only these are brought over as tabs; arc:// pages and the like have no
// meaning outside Arc.
std::string TabUrl(const std::string* url) {
  if (!url) {
    return std::string();
  }
  const GURL parsed(base::TrimWhitespaceASCII(*url, base::TRIM_ALL));
  return parsed.is_valid() && parsed.SchemeIsHTTPOrHTTPS() ? parsed.spec()
                                                           : std::string();
}

std::string SpaceIcon(const base::DictValue* icon_type) {
  if (!icon_type) {
    return std::string();
  }
  const base::Value* emoji = icon_type->Find("emoji_v2");
  if (!emoji || emoji->is_none()) {
    emoji = icon_type->Find("emoji");
  }
  if (emoji && emoji->is_string()) {
    const std::string trimmed = Text(&emoji->GetString());
    if (!trimmed.empty()) {
      return Clip(trimmed, 8);
    }
  }
  if (emoji && emoji->is_int() && emoji->GetInt() > 0 &&
      emoji->GetInt() <= 0x10FFFF) {
    std::string out;
    base::WriteUnicodeCharacter(emoji->GetInt(), &out);
    return out;
  }
  if (const std::string* name = icon_type->FindString("icon")) {
    for (const auto& icon : kIcons) {
      if (*name == icon.name) {
        return icon.emoji;
      }
    }
  }
  return std::string();
}

std::optional<std::array<int, 3>> ColourOfDict(const base::DictValue* c) {
  if (!c) {
    return std::nullopt;
  }
  std::array<int, 3> rgb;
  const std::array<const char*, 3> keys = {"red", "green", "blue"};
  for (size_t i = 0; i < 3; ++i) {
    const std::optional<double> v = c->FindDouble(keys[i]);
    if (!v || !std::isfinite(*v)) {
      return std::nullopt;
    }
    // Arc keeps colours as 0-1 numbers that can fall outside that range
    // (extended sRGB).
    rgb[i] = static_cast<int>(std::lround(std::clamp(*v, 0.0, 1.0) * 255));
  }
  return rgb;
}

// The space's colour, and whether Arc draws it dark.
void SpaceLook(const base::DictValue* custom_info, ArcSpace& space) {
  const base::DictValue* theme =
      custom_info ? custom_info->FindDict("windowTheme") : nullptr;
  if (!theme) {
    return;
  }
  const base::DictValue* background =
      theme->FindDictByDottedPath("background.single._0");
  const base::DictValue* style =
      background ? background->FindDictByDottedPath("style.color._0")
                 : nullptr;
  const base::DictValue* colour = nullptr;
  if (style) {
    colour = style->FindDictByDottedPath("blendedSingleColor._0.color");
    if (!colour) {
      const base::ListValue* base_colours =
          style->FindListByDottedPath("blendedGradient._0.baseColors");
      if (base_colours && !base_colours->empty() &&
          (*base_colours)[0].is_dict()) {
        colour = &(*base_colours)[0].GetDict();
      }
    }
  }
  if (!colour) {
    colour = theme->FindDictByDottedPath("primaryColorPalette.midTone");
  }
  space.rgb = ColourOfDict(colour);
  const std::string* over =
      background ? background->FindString("contentOverBackgroundAppearance")
                 : nullptr;
  space.dark = over && *over == "dark";
}

void Flatten(const std::vector<ArcItem>& items, std::vector<ArcItem>& out) {
  for (const ArcItem& item : items) {
    if (item.type == ArcItem::Type::kTab) {
      out.push_back(item);
    } else {
      Flatten(item.items, out);
    }
  }
}

// One `global` container, being read.
class Sidebar {
 public:
  Sidebar(const base::DictValue& container, ArcPlan& plan) : plan_(plan) {
    for (const auto& [key, item] : Pairs(container.Find("items"))) {
      if (!item->is_dict()) {
        continue;
      }
      const std::string* id = item->GetDict().FindString("id");
      if (id && !id->empty() && !index_.contains(*id)) {
        index_[*id] = items_.size();
        items_.push_back(&item->GetDict());
      }
    }
  }

  std::vector<ArcItem> Convert(const std::string& parent, int depth) {
    std::vector<ArcItem> out;
    if (depth > kMaxDepth) {
      return out;
    }
    for (const base::DictValue* item : ChildrenOf(parent)) {
      const std::string id = *item->FindString("id");
      if (!seen_.insert(id).second) {
        continue;
      }
      const base::DictValue* data = item->FindDict("data");
      const std::string title = Text(item->FindString("title"));
      if (const base::DictValue* tab = data ? data->FindDict("tab") : nullptr) {
        std::string url = TabUrl(tab->FindString("savedURL"));
        if (url.empty()) {
          url = TabUrl(tab->FindString("currentURL"));
        }
        if (url.empty()) {
          ++plan_->left;
          continue;
        }
        ArcItem row;
        row.arc_id = id;
        row.title = title;
        if (row.title.empty()) {
          row.title = Text(tab->FindString("savedTitle"));
        }
        if (row.title.empty()) {
          row.title = url;
        }
        row.title = Clip(row.title, 500);
        row.url = std::move(url);
        out.push_back(std::move(row));
      } else if (data && data->Find("list")) {
        ArcItem folder;
        folder.type = ArcItem::Type::kFolder;
        folder.arc_id = id;
        folder.title = Clip(title.empty() ? "Folder" : title, 200);
        if (const base::DictValue* live = data->FindDictByDottedPath(
                "list.automaticLiveFolderData.dataSource");
            live && live->Find("github")) {
          folder.github = "pulls";
        }
        folder.items = Convert(id, depth + 1);
        out.push_back(std::move(folder));
      } else if (data && data->Find("splitView")) {
        std::vector<ArcItem> tabs;
        Flatten(Convert(id, depth + 1), tabs);
        if (tabs.size() >= 2) {
          // A split holds up to four tabs, as in Arc; any more follow it as
          // rows.
          const size_t kept = std::min<size_t>(tabs.size(), kMaxSplitTabs);
          ArcItem split;
          split.type = ArcItem::Type::kSplit;
          split.arc_id = id;
          split.items.assign(tabs.begin(), tabs.begin() + kept);
          out.push_back(std::move(split));
          out.insert(out.end(), tabs.begin() + kept, tabs.end());
        } else {
          out.insert(out.end(), tabs.begin(), tabs.end());
        }
      } else {
        ++plan_->left;
      }
    }
    return out;
  }

 private:
  std::vector<const base::DictValue*> ChildrenOf(const std::string& parent) {
    std::vector<const base::DictValue*> listed;
    const auto found = index_.find(parent);
    if (found != index_.end()) {
      if (const base::ListValue* ids =
              items_[found->second]->FindList("childrenIds")) {
        for (const base::Value& id : *ids) {
          const auto child =
              id.is_string() ? index_.find(id.GetString()) : index_.end();
          if (child != index_.end()) {
            listed.push_back(items_[child->second]);
          }
        }
      }
    }
    if (!listed.empty()) {
      return listed;
    }
    for (const base::DictValue* item : items_) {
      const std::string* of = item->FindString("parentID");
      if (of && *of == parent) {
        listed.push_back(item);
      }
    }
    return listed;
  }

  const raw_ref<ArcPlan> plan_;
  std::vector<const base::DictValue*> items_;
  std::unordered_map<std::string, size_t> index_;
  std::set<std::string> seen_;
};

}  // namespace

ArcItem::ArcItem() = default;
ArcItem::ArcItem(const ArcItem&) = default;
ArcItem::ArcItem(ArcItem&&) = default;
ArcItem& ArcItem::operator=(const ArcItem&) = default;
ArcItem& ArcItem::operator=(ArcItem&&) = default;
ArcItem::~ArcItem() = default;

ArcSpace::ArcSpace() = default;
ArcSpace::ArcSpace(const ArcSpace&) = default;
ArcSpace::ArcSpace(ArcSpace&&) = default;
ArcSpace& ArcSpace::operator=(const ArcSpace&) = default;
ArcSpace& ArcSpace::operator=(ArcSpace&&) = default;
ArcSpace::~ArcSpace() = default;

ArcPlan::ArcPlan() = default;
ArcPlan::ArcPlan(const ArcPlan&) = default;
ArcPlan::ArcPlan(ArcPlan&&) = default;
ArcPlan& ArcPlan::operator=(const ArcPlan&) = default;
ArcPlan& ArcPlan::operator=(ArcPlan&&) = default;
ArcPlan::~ArcPlan() = default;

ArcState::ArcState() = default;
ArcState::ArcState(const ArcState&) = default;
ArcState::ArcState(ArcState&&) = default;
ArcState& ArcState::operator=(const ArcState&) = default;
ArcState& ArcState::operator=(ArcState&&) = default;
ArcState::~ArcState() = default;

std::optional<ArcFolders> FindArc() {
  std::vector<base::FilePath> roots;
  const base::FilePath named =
      base::CommandLine::ForCurrentProcess()->GetSwitchValuePath(
          kArcFolderSwitch);
  if (!named.empty()) {
    roots.push_back(named);
  } else {
#if BUILDFLAG(IS_WIN)
    base::FilePath local;
    if (base::PathService::Get(base::DIR_LOCAL_APP_DATA, &local)) {
      // The part after the underscore is a hash of the publisher.
      base::FileEnumerator packages(
          local.Append(FILE_PATH_LITERAL("Packages")), /*recursive=*/false,
          base::FileEnumerator::DIRECTORIES,
          FILE_PATH_LITERAL("TheBrowserCompany.Arc_*"));
      for (base::FilePath child = packages.Next(); !child.empty();
           child = packages.Next()) {
        roots.push_back(child.Append(FILE_PATH_LITERAL("LocalCache"))
                            .Append(FILE_PATH_LITERAL("Local"))
                            .Append(FILE_PATH_LITERAL("Arc")));
      }
    }
#elif BUILDFLAG(IS_MAC)
    base::FilePath support;
    if (base::PathService::Get(base::DIR_APP_DATA, &support)) {
      roots.push_back(support.Append(FILE_PATH_LITERAL("Arc")));
    }
#endif
  }
  for (const base::FilePath& root : roots) {
    ArcFolders found;
    found.root = root;
    const base::FilePath sidebar =
        root.Append(FILE_PATH_LITERAL("StorableSidebar.json"));
    const base::FilePath user_data =
        root.Append(FILE_PATH_LITERAL("User Data"));
    if (base::PathExists(sidebar) && !base::DirectoryExists(sidebar)) {
      found.sidebar = sidebar;
    }
    if (base::DirectoryExists(user_data)) {
      found.user_data = user_data;
    }
    if (!found.sidebar.empty() || !found.user_data.empty()) {
      return found;
    }
  }
  return std::nullopt;
}

ArcPlan ParseArcSidebar(const base::Value& json) {
  ArcPlan plan;
  const base::ListValue* containers =
      json.is_dict()
          ? json.GetDict().FindListByDottedPath("sidebar.containers")
          : nullptr;
  if (!containers) {
    return plan;
  }
  for (const auto& [kind, value] : Pairs(containers)) {
    // The `global` entry is the main sidebar; `littleBrowser` ones are
    // Little Arc windows.
    if (!kind->is_dict() || !kind->GetDict().Find("global") ||
        !value->is_dict() || !value->GetDict().FindList("items")) {
      continue;
    }
    const base::DictValue& container = value->GetDict();
    plan.readable = true;
    Sidebar sidebar(container, plan);

    // Favourites are kept per Arc profile, and per Profile here (each in
    // every space of its Profile): one address once in each.
    std::set<std::string> urls;
    for (const auto& [marker, id] :
         Pairs(container.Find("topAppsContainerIDs"))) {
      if (!id->is_string()) {
        continue;
      }
      std::vector<ArcItem> tabs;
      Flatten(sidebar.Convert(id->GetString(), 0), tabs);
      for (ArcItem& tab : tabs) {
        if (urls.insert(ProfileOf(marker) + " " + tab.url).second) {
          tab.profile = ProfileOf(marker);
          plan.favorites.push_back(std::move(tab));
        }
      }
    }

    for (const auto& [key, value_of] : Pairs(container.Find("spaces"))) {
      if (!value_of->is_dict()) {
        continue;
      }
      const base::DictValue& from = value_of->GetDict();
      const std::string* id = from.FindString("id");
      if (!id || id->empty()) {
        continue;
      }
      std::string pinned;
      std::string unpinned;
      for (const char* list : {"containerIDs", "newContainerIDs"}) {
        for (const auto& [marker, of] : Pairs(from.Find(list))) {
          const std::string name = MarkerName(marker);
          if (!of->is_string()) {
            continue;
          }
          if (name == "pinned" && pinned.empty()) {
            pinned = of->GetString();
          } else if (name == "unpinned" && unpinned.empty()) {
            unpinned = of->GetString();
          }
        }
      }
      ArcSpace space;
      space.arc_id = *id;
      space.title = Text(from.FindString("title"));
      if (space.title.empty()) {
        space.title = "Space " + base::NumberToString(plan.spaces.size() + 1);
      }
      space.title = Clip(space.title, 40);
      const base::DictValue* custom = from.FindDict("customInfo");
      space.icon = SpaceIcon(custom ? custom->FindDict("iconType") : nullptr);
      SpaceLook(custom, space);
      space.profile = ProfileOf(from.Find("profile"));
      if (!pinned.empty()) {
        space.pinned = sidebar.Convert(pinned, 0);
      }
      if (!unpinned.empty()) {
        space.unpinned = sidebar.Convert(unpinned, 0);
      }
      plan.spaces.push_back(std::move(space));
    }
    break;
  }
  return plan;
}

ArcPlan ReadArcSidebar(const base::FilePath& path) {
  std::string text;
  if (!base::ReadFileToStringWithMaxSize(path, &text, kMaxSidebarBytes)) {
    return ArcPlan();
  }
  const std::optional<base::Value> json =
      base::JSONReader::Read(text, base::JSON_PARSE_RFC);
  return json ? ParseArcSidebar(*json) : ArcPlan();
}

FileCounts CountArcItems(const std::vector<ArcItem>& items) {
  FileCounts n;
  for (const ArcItem& item : items) {
    if (item.type == ArcItem::Type::kTab) {
      ++n.tabs;
    } else if (item.type == ArcItem::Type::kSplit) {
      ++n.splits;
      n.tabs += static_cast<int>(item.items.size());
    } else {
      ++n.folders;
      const FileCounts inner = CountArcItems(item.items);
      n.tabs += inner.tabs;
      n.folders += inner.folders;
      n.splits += inner.splits;
    }
  }
  return n;
}

std::vector<ArcItem> ArcNew(const std::vector<ArcItem>& items,
                            const std::set<std::string>& ids) {
  std::vector<ArcItem> out;
  for (const ArcItem& item : items) {
    if (item.type == ArcItem::Type::kFolder) {
      std::vector<ArcItem> inner = ArcNew(item.items, ids);
      if (ids.contains(item.arc_id)) {
        out.insert(out.end(), std::make_move_iterator(inner.begin()),
                   std::make_move_iterator(inner.end()));
      } else {
        ArcItem folder = item;
        folder.items = std::move(inner);
        out.push_back(std::move(folder));
      }
    } else if (!ids.contains(item.arc_id)) {
      out.push_back(item);
    }
  }
  return out;
}

std::string NearestColour(const std::optional<std::array<int, 3>>& rgb) {
  if (!rgb) {
    return "lavender";
  }
  const double r = (*rgb)[0] / 255.0;
  const double g = (*rgb)[1] / 255.0;
  const double b = (*rgb)[2] / 255.0;
  const double max = std::max({r, g, b});
  const double min = std::min({r, g, b});
  const double l = (max + min) / 2;
  const double d = max - min;
  const double s = d == 0 ? 0 : d / (1 - std::abs(2 * l - 1));
  if (s < 0.15 || l < 0.08 || l > 0.96) {
    return "graphite";
  }
  double h = max == r   ? std::fmod((g - b) / d, 6.0)
             : max == g ? (b - r) / d + 2
                        : (r - g) / d + 4;
  h = std::fmod(h * 60 + 360, 360.0);
  const auto distance = [h](const Colour& c) {
    const double apart = std::abs(c.h - h);
    return std::min(apart, 360 - apart);
  };
  const Colour* best = nullptr;
  for (const Colour& colour : kColours) {
    if (std::string_view(colour.id) == "graphite") {
      continue;
    }
    if (!best || distance(colour) < distance(*best)) {
      best = &colour;
    }
  }
  return best->id;
}

std::vector<std::string> ArcProfiles(const base::FilePath& user_data) {
  std::vector<std::string> out;
  std::string text;
  if (base::ReadFileToStringWithMaxSize(
          user_data.Append(FILE_PATH_LITERAL("Local State")), &text,
          kMaxSidebarBytes)) {
    const std::optional<base::Value> state =
        base::JSONReader::Read(text, base::JSON_PARSE_RFC);
    const base::DictValue* cache =
        state && state->is_dict()
            ? state->GetDict().FindDictByDottedPath("profile.info_cache")
            : nullptr;
    if (cache) {
      for (const auto [id, unused] : *cache) {
        if (id != kSystemProfile && IsFolderName(id)) {
          out.push_back(id);
        }
      }
    }
  }
  // No Local State: Arc's first profile is still where it always is.
  if (out.empty() && base::DirectoryExists(user_data.AppendASCII(kDefaultProfile))) {
    out.push_back(kDefaultProfile);
  }
  return out;
}

base::FilePath FindChrome() {
  base::FilePath user_data =
      base::CommandLine::ForCurrentProcess()->GetSwitchValuePath(
          kChromeFolderSwitch);
  if (user_data.empty()) {
#if BUILDFLAG(IS_WIN)
    base::FilePath local;
    if (base::PathService::Get(base::DIR_LOCAL_APP_DATA, &local)) {
      user_data = local.Append(FILE_PATH_LITERAL("Google"))
                      .Append(FILE_PATH_LITERAL("Chrome"))
                      .Append(FILE_PATH_LITERAL("User Data"));
    }
#elif BUILDFLAG(IS_MAC)
    base::FilePath support;
    if (base::PathService::Get(base::DIR_APP_DATA, &support)) {
      user_data = support.Append(FILE_PATH_LITERAL("Google"))
                      .Append(FILE_PATH_LITERAL("Chrome"));
    }
#endif
  }
  return !user_data.empty() && base::DirectoryExists(user_data)
             ? user_data
             : base::FilePath();
}

std::vector<ChromeProfile> ChromeProfiles(const base::FilePath& user_data) {
  std::vector<ChromeProfile> out;
  std::string text;
  const base::DictValue* cache = nullptr;
  std::optional<base::Value> state;
  if (base::ReadFileToStringWithMaxSize(
          user_data.Append(FILE_PATH_LITERAL("Local State")), &text,
          kMaxSidebarBytes)) {
    state = base::JSONReader::Read(text, base::JSON_PARSE_RFC);
    cache = state && state->is_dict()
                ? state->GetDict().FindDictByDottedPath("profile.info_cache")
                : nullptr;
  }
  for (const std::string& folder : ArcProfiles(user_data)) {
    if (!base::DirectoryExists(user_data.AppendASCII(folder))) {
      continue;
    }
    const base::DictValue* info = cache ? cache->FindDict(folder) : nullptr;
    const std::string* name = info ? info->FindString("name") : nullptr;
    out.push_back({.folder = folder,
                   .name = name && !name->empty() && name->size() <= 200
                               ? *name
                               : folder});
  }
  std::ranges::stable_partition(out, [](const ChromeProfile& profile) {
    return profile.folder == kDefaultProfile;
  });
  return out;
}

std::optional<ArcState> LoadArcState(const base::FilePath& profile_dir) {
  std::string text;
  if (!base::ReadFileToStringWithMaxSize(profile_dir.Append(kArcStateFile),
                                         &text, kMaxSidebarBytes)) {
    return std::nullopt;
  }
  const std::optional<base::Value> json =
      base::JSONReader::Read(text, base::JSON_PARSE_RFC);
  if (!json || !json->is_dict()) {
    return std::nullopt;
  }
  const base::DictValue& dict = json->GetDict();
  ArcState state;
  state.date = dict.FindDouble("date").value_or(0);
  if (const base::ListValue* ids = dict.FindList("ids")) {
    for (const base::Value& id : *ids) {
      if (id.is_string()) {
        state.ids.insert(id.GetString());
      }
    }
  }
  const auto read = [&dict](const char* key,
                            std::map<std::string, std::string>& into) {
    if (const base::DictValue* map = dict.FindDict(key)) {
      for (const auto [from, to] : *map) {
        if (to.is_string()) {
          into[from] = to.GetString();
        }
      }
    }
  };
  read("spaces", state.spaces);
  read("folders", state.folders);
  return state;
}

bool SaveArcState(const base::FilePath& profile_dir, const ArcState& state) {
  base::ListValue ids;
  for (const std::string& id : state.ids) {
    ids.Append(id);
  }
  base::DictValue spaces;
  for (const auto& [from, to] : state.spaces) {
    spaces.Set(from, to);
  }
  base::DictValue folders;
  for (const auto& [from, to] : state.folders) {
    folders.Set(from, to);
  }
  base::DictValue dict;
  dict.Set("date", state.date);
  dict.Set("ids", std::move(ids));
  dict.Set("spaces", std::move(spaces));
  dict.Set("folders", std::move(folders));
  const std::optional<std::string> text = base::WriteJson(dict);
  return text && base::ImportantFileWriter::WriteFileAtomically(
                     profile_dir.Append(kArcStateFile), *text);
}

}  // namespace arcla
