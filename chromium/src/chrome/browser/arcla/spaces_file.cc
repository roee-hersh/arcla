// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/spaces_file.h"

#include <algorithm>
#include <map>
#include <optional>
#include <utility>

#include "base/i18n/case_conversion.h"
#include "base/i18n/time_formatting.h"
#include "base/json/json_reader.h"
#include "base/json/json_writer.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/strings/stringprintf.h"
#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/arcla/ai.h"
#include "chrome/browser/arcla/spaces.h"
#include "url/gurl.h"

namespace arcla {

namespace {

constexpr size_t kMaxSpaces = 200;
constexpr int kMaxItems = 20000;
constexpr int kMaxDepth = 8;
constexpr size_t kMaxUrl = 8192;

// A string, trimmed and cut to `max` letters (UTF-16 units, as the Firefox
// build counts them; never through the middle of a character); `fallback`
// when it is not a string or is empty.
std::string Text(const base::Value* value,
                 size_t max,
                 std::string_view fallback = std::string_view()) {
  if (!value || !value->is_string()) {
    return std::string(fallback);
  }
  std::u16string text;
  if (!base::UTF8ToUTF16(value->GetString().data(), value->GetString().size(),
                         &text)) {
    return std::string(fallback);
  }
  base::TrimWhitespace(text, base::TRIM_ALL, &text);
  if (text.empty()) {
    return std::string(fallback);
  }
  if (text.size() > max) {
    text.resize(max);
    if (!text.empty() && (text.back() & 0xFC00) == 0xD800) {
      text.pop_back();
    }
  }
  return base::UTF16ToUTF8(text);
}

std::optional<std::string> WebAddress(const base::Value* value) {
  if (!value || !value->is_string() || value->GetString().size() > kMaxUrl) {
    return std::nullopt;
  }
  const GURL url(base::TrimWhitespaceASCII(value->GetString(), base::TRIM_ALL));
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
    return std::nullopt;
  }
  return url.spec();
}

base::DictValue TabValue(const FileItem& tab) {
  return base::DictValue()
      .Set("type", "tab")
      .Set("url", tab.url)
      .Set("title", tab.title);
}

base::Value RowValue(const FileItem& row) {
  switch (row.type) {
    case FileItem::Type::kTab:
      return base::Value(TabValue(row));
    case FileItem::Type::kSplit: {
      base::ListValue tabs;
      for (const FileItem& tab : row.items) {
        tabs.Append(TabValue(tab));
      }
      return base::Value(
          base::DictValue().Set("type", "split").Set("tabs", std::move(tabs)));
    }
    case FileItem::Type::kFolder: {
      base::ListValue items;
      for (const FileItem& item : row.items) {
        items.Append(RowValue(item));
      }
      return base::Value(base::DictValue()
                             .Set("type", "folder")
                             .Set("name", row.name)
                             .Set("color", row.color.empty() ? "grey"
                                                             : row.color)
                             .Set("collapsed", row.collapsed)
                             .Set("items", std::move(items)));
    }
  }
}

void Count(const FileItem& row, FileCounts& counts) {
  switch (row.type) {
    case FileItem::Type::kTab:
      ++counts.tabs;
      break;
    case FileItem::Type::kSplit:
      ++counts.splits;
      counts.tabs += static_cast<int>(row.items.size());
      break;
    case FileItem::Type::kFolder:
      ++counts.folders;
      for (const FileItem& item : row.items) {
        Count(item, counts);
      }
      break;
  }
}

// Reads a file's rows.
class Reader {
 public:
  std::optional<FileItem> Tab(const base::Value& value) {
    const base::DictValue* dict = value.GetIfDict();
    std::optional<std::string> url =
        dict ? WebAddress(dict->Find("url")) : std::nullopt;
    if (!url || items_ >= kMaxItems) {
      ++skipped_;
      return std::nullopt;
    }
    ++items_;
    FileItem tab;
    tab.type = FileItem::Type::kTab;
    tab.title = Text(dict->Find("title"), 1000, *url);
    tab.url = std::move(*url);
    return tab;
  }

  std::vector<FileItem> Rows(const base::Value* list, int depth) {
    std::vector<FileItem> out;
    if (!list || !list->is_list()) {
      if (list) {
        ++skipped_;
      }
      return out;
    }
    for (const base::Value& item : list->GetList()) {
      const base::DictValue* dict = item.GetIfDict();
      const std::string* type = dict ? dict->FindString("type") : nullptr;
      if (type && *type == "tab") {
        if (std::optional<FileItem> tab = Tab(item)) {
          out.push_back(std::move(*tab));
        }
      } else if (type && *type == "split") {
        std::vector<FileItem> tabs;
        if (const base::ListValue* list_of = dict->FindList("tabs")) {
          for (const base::Value& value : *list_of) {
            if (std::optional<FileItem> tab = Tab(value)) {
              tabs.push_back(std::move(*tab));
            }
          }
        } else {
          ++skipped_;
        }
        // A split of two to four; what is left of a broken one, or past
        // the fourth, stays as rows.
        if (tabs.size() >= 2) {
          const size_t kept = std::min<size_t>(tabs.size(), kMaxSplitTabs);
          FileItem split;
          split.type = FileItem::Type::kSplit;
          for (size_t i = 0; i < kept; ++i) {
            split.items.push_back(std::move(tabs[i]));
          }
          out.push_back(std::move(split));
          for (size_t i = kept; i < tabs.size(); ++i) {
            out.push_back(std::move(tabs[i]));
          }
        } else {
          for (FileItem& tab : tabs) {
            out.push_back(std::move(tab));
          }
        }
      } else if (type && *type == "folder" && depth < kMaxDepth) {
        FileItem folder;
        folder.type = FileItem::Type::kFolder;
        folder.name = Text(dict->Find("name"), 200, "Folder");
        const std::string* color = dict->FindString("color");
        folder.color = color && std::ranges::contains(kFileFolderColors, *color)
                           ? *color
                           : "grey";
        folder.collapsed = dict->FindBool("collapsed").value_or(true);
        folder.items = Rows(dict->Find("items"), depth + 1);
        out.push_back(std::move(folder));
      } else {
        ++skipped_;
      }
    }
    return out;
  }

  void Skip() { ++skipped_; }
  int skipped() const { return skipped_; }

 private:
  int skipped_ = 0;
  int items_ = 0;
};

std::string One(int count, std::string_view word, std::string_view words) {
  return base::NumberToString(count) + " " +
         std::string(count == 1 ? word : words);
}

}  // namespace

std::string LowerName(std::string_view name) {
  return base::UTF16ToUTF8(base::i18n::ToLower(base::UTF8ToUTF16(name)));
}

FileItem::FileItem() = default;
FileItem::FileItem(const FileItem&) = default;
FileItem::FileItem(FileItem&&) = default;
FileItem& FileItem::operator=(const FileItem&) = default;
FileItem& FileItem::operator=(FileItem&&) = default;
FileItem::~FileItem() = default;

FileSpace::FileSpace() = default;
FileSpace::FileSpace(const FileSpace&) = default;
FileSpace::FileSpace(FileSpace&&) = default;
FileSpace& FileSpace::operator=(const FileSpace&) = default;
FileSpace& FileSpace::operator=(FileSpace&&) = default;
FileSpace::~FileSpace() = default;

SpacesFile::SpacesFile() = default;
SpacesFile::SpacesFile(const SpacesFile&) = default;
SpacesFile::SpacesFile(SpacesFile&&) = default;
SpacesFile& SpacesFile::operator=(const SpacesFile&) = default;
SpacesFile& SpacesFile::operator=(SpacesFile&&) = default;
SpacesFile::~SpacesFile() = default;

FileCounts CountRows(const std::vector<FileItem>& rows) {
  FileCounts counts;
  for (const FileItem& row : rows) {
    Count(row, counts);
  }
  return counts;
}

FileCounts CountFile(const SpacesFile& file) {
  FileCounts counts;
  counts.spaces = static_cast<int>(file.spaces.size());
  for (const FileSpace& space : file.spaces) {
    for (const FileItem& row : space.pinned) {
      Count(row, counts);
    }
  }
  counts.favorites = static_cast<int>(file.favorites.size());
  return counts;
}

std::string CountsText(const FileCounts& counts) {
  std::vector<std::string> parts = {
      One(counts.spaces, "space", "spaces"),
      One(counts.tabs, "pinned tab", "pinned tabs")};
  if (counts.folders) {
    parts.push_back(One(counts.folders, "folder", "folders"));
  }
  if (counts.splits) {
    parts.push_back(One(counts.splits, "split view", "split views"));
  }
  parts.push_back(One(counts.favorites, "favourite", "favourites"));
  return base::JoinString(parts, ", ");
}

std::string SpacesFileName(base::Time now) {
  base::Time::Exploded local;
  now.LocalExplode(&local);
  return base::StringPrintf("Arcla Spaces %04d-%02d-%02d.json", local.year,
                            local.month, local.day_of_month);
}

std::string WriteSpacesFile(const SpacesFile& file,
                            std::string_view app,
                            base::Time now) {
  base::ListValue spaces;
  for (const FileSpace& space : file.spaces) {
    base::ListValue pinned;
    for (const FileItem& row : space.pinned) {
      pinned.Append(RowValue(row));
    }
    spaces.Append(base::DictValue()
                      .Set("name", space.name)
                      .Set("icon", space.icon)
                      .Set("color", space.color)
                      .Set("appearance", space.mode)
                      .Set("theme", base::Value())
                      .Set("logins",
                           space.share_with >= 0
                               ? base::Value(base::DictValue().Set(
                                     "shareWith", space.share_with))
                               : base::Value(space.own_logins ? "own"
                                                              : "firefox"))
                      .Set("profile", space.profile)
                      .Set("archiveAfterHours", space.archive_after)
                      .Set("aiPanel", space.ai)
                      .Set("pinned", std::move(pinned)));
  }
  base::ListValue favorites;
  for (const FileFavorite& favorite : file.favorites) {
    favorites.Append(base::DictValue()
                         .Set("url", favorite.url)
                         .Set("title", favorite.title)
                         .Set("space", favorite.space >= 0
                                           ? base::Value(favorite.space)
                                           : base::Value()));
  }
  const base::DictValue out =
      base::DictValue()
          .Set("format", kSpacesFileFormat)
          .Set("version", kSpacesFileVersion)
          .Set("exported", base::TimeFormatAsIso8601(now))
          .Set("app", app)
          .Set("spaces", std::move(spaces))
          .Set("favorites", std::move(favorites));
  std::string text;
  base::JSONWriter::WriteWithOptions(
      out, base::JSONWriter::OPTIONS_PRETTY_PRINT, &text);
  base::ReplaceSubstringsAfterOffset(&text, 0, "\r\n", "\n");
  if (!text.ends_with("\n")) {
    text += "\n";
  }
  return text;
}

base::expected<SpacesFile, std::string> ReadSpacesFile(std::string_view text) {
  if (text.size() > kSpacesFileMaxBytes) {
    return base::unexpected(
        "This file is too large to be an Arcla Spaces file.");
  }
  // (A file saved by a text editor may start with a byte-order mark.)
  if (text.starts_with("\xEF\xBB\xBF")) {
    text.remove_prefix(3);
  }
  std::optional<base::Value> parsed =
      base::JSONReader::Read(text, base::JSON_PARSE_RFC);
  if (!parsed) {
    return base::unexpected(
        "This is not an Arcla Spaces file: it is not readable JSON.");
  }
  const base::DictValue* file = parsed->GetIfDict();
  const std::string* format = file ? file->FindString("format") : nullptr;
  if (!format || *format != kSpacesFileFormat) {
    return base::unexpected("This is not an Arcla Spaces file.");
  }
  const std::optional<int> version = file->FindInt("version");
  if (!version || *version < 1) {
    return base::unexpected(
        "This Arcla Spaces file has no version Arcla knows.");
  }
  if (*version > kSpacesFileVersion) {
    return base::unexpected(base::StringPrintf(
        "This file was made by a newer Arcla (format version %d; this Arcla "
        "reads version %d). Update Arcla, then import it again.",
        *version, kSpacesFileVersion));
  }
  const base::ListValue* spaces = file->FindList("spaces");
  if (!spaces) {
    return base::unexpected("This Arcla Spaces file has no list of spaces.");
  }
  Reader reader;
  SpacesFile out;
  for (const base::Value& value : *spaces) {
    const base::DictValue* s = value.GetIfDict();
    if (!s || out.spaces.size() >= kMaxSpaces) {
      reader.Skip();
      continue;
    }
    FileSpace space;
    space.name = Text(s->Find("name"), 40, "Space");
    space.icon = Text(s->Find("icon"), 8);
    const std::string* color = s->FindString("color");
    space.color = color && std::ranges::contains(kColours, *color, &Colour::id)
                      ? *color
                      : kColours[0].id;
    const std::string* mode = s->FindString("appearance");
    space.mode = mode && (*mode == "light" || *mode == "dark") ? *mode : "auto";
    const int hours = s->FindInt("archiveAfterHours").value_or(12);
    space.archive_after = IsArchiveHours(hours) ? hours : 12;
    const std::string* ai = s->FindString("aiPanel");
    space.ai = ai && (*ai == "none" || AiProviderOf(*ai)) ? *ai : "";
    const std::string* logins = s->FindString("logins");
    // Its own, unless it says the browser's or shares an earlier space's.
    if (const base::DictValue* shared = s->FindDict("logins")) {
      const int with = shared->FindInt("shareWith").value_or(-1);
      if (with >= 0 && with < static_cast<int>(out.spaces.size())) {
        space.share_with = with;
      }
    }
    space.own_logins =
        space.share_with < 0 && !(logins && *logins == "firefox");
    if (const std::string* profile = s->FindString("profile")) {
      space.profile = CleanProfileName(*profile);
    }
    space.pinned = reader.Rows(s->Find("pinned"), 0);
    out.spaces.push_back(std::move(space));
  }
  if (const base::Value* favorites = file->Find("favorites")) {
    if (favorites->is_list()) {
      for (const base::Value& value : favorites->GetList()) {
        if (std::optional<FileItem> tab = reader.Tab(value)) {
          const int space = value.GetDict().FindInt("space").value_or(-1);
          out.favorites.push_back(
              {.url = std::move(tab->url),
               .title = std::move(tab->title),
               .space = space >= 0 &&
                                space < static_cast<int>(out.spaces.size())
                            ? space
                            : -1});
        }
      }
    } else {
      reader.Skip();
    }
  }
  out.skipped = reader.skipped();
  if (out.spaces.empty() && out.favorites.empty()) {
    return base::unexpected(
        out.skipped ? "Nothing in this Arcla Spaces file could be read."
                    : "This Arcla Spaces file is empty.");
  }
  return out;
}

std::string FreeSpaceName(std::string name, std::set<std::string>& taken) {
  std::u16string base16 = base::UTF8ToUTF16(name);
  std::u16string out = base16;
  // A copy of a copy is "Work (3)", not "Work (2) (2)".
  if (taken.contains(LowerName(base::UTF16ToUTF8(out)))) {
    const size_t open = base16.rfind(u" (");
    if (open != std::u16string::npos && open > 0 && base16.back() == u')' &&
        open + 3 <= base16.size() &&
        std::ranges::all_of(
            base16.begin() + open + 2, base16.end() - 1,
            [](char16_t c) { return c >= u'0' && c <= u'9'; })) {
      base16.resize(open);
    }
  }
  for (int k = 2; taken.contains(LowerName(base::UTF16ToUTF8(out))); ++k) {
    const std::u16string suffix =
        u" (" + base::NumberToString16(k) + u")";
    std::u16string cut = base16.substr(0, 40 - suffix.size());
    if (!cut.empty() && (cut.back() & 0xFC00) == 0xD800) {
      cut.pop_back();
    }
    out = cut + suffix;
  }
  std::string result = base::UTF16ToUTF8(out);
  taken.insert(LowerName(result));
  return result;
}

}  // namespace arcla
