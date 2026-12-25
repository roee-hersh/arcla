// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_SPACES_FILE_H_
#define CHROME_BROWSER_ARCLA_SPACES_FILE_H_

#include <set>
#include <string>
#include <string_view>
#include <vector>

#include "base/time/time.h"
#include "base/types/expected.h"
#include "base/values.h"

namespace arcla {

// Export Spaces and Import Spaces (docs/firefox-design.md, "Spaces file"):
// the file's format, version 1, the same file the Firefox build writes and
// reads (its arcla-spaces-file.sys.mjs). The window's code gathers what to
// write and builds what is read; this only turns one into the other and
// checks what it reads.
//
// The file holds names, settings, addresses and titles. Never cookies,
// passwords, history or tokens.

inline constexpr char kSpacesFileFormat[] = "arcla-spaces";
inline constexpr int kSpacesFileVersion = 1;
// Far more than any sidebar needs; a bigger file is not one of these.
inline constexpr size_t kSpacesFileMaxBytes = 20 * 1024 * 1024;
// For tests: with this switch the sidebar's page may name the file to write
// or read, in place of the file dialog.
inline constexpr char kTestFilesSwitch[] = "arcla-test-files";

// A split view holds two to four tabs, as in Arc.
inline constexpr size_t kMaxSplitTabs = 4;

// A row above the line: a tab, a split of two to four tabs, or a folder of
// rows.
struct FileItem {
  enum class Type { kTab, kSplit, kFolder };

  FileItem();
  FileItem(const FileItem&);
  FileItem(FileItem&&);
  FileItem& operator=(const FileItem&);
  FileItem& operator=(FileItem&&);
  ~FileItem();

  Type type = Type::kTab;
  // A tab: its address (http or https) and its name when it was exported.
  std::string url;
  std::string title;
  // A folder: its name, colour (one of kFileFolderColors) and whether it is
  // closed.
  std::string name;
  std::string color;
  bool collapsed = true;
  // A split's tabs (two to four), or a folder's rows.
  std::vector<FileItem> items;
};

inline constexpr const char* kFileFolderColors[] = {
    "blue", "purple", "cyan", "orange", "yellow",
    "pink", "green",  "red",  "grey"};

struct FileSpace {
  FileSpace();
  FileSpace(const FileSpace&);
  FileSpace(FileSpace&&);
  FileSpace& operator=(const FileSpace&);
  FileSpace& operator=(FileSpace&&);
  ~FileSpace();

  std::string name;
  std::string icon;
  std::string color;
  // "auto", "light" or "dark".
  std::string mode;
  int archive_after = 12;
  // The AI panel's provider, "none" or empty.
  std::string ai;
  // The space's logins in the file: those of an earlier space of the file
  // (its place there; -1: not shared), else its own (true) or the browser's.
  int share_with = -1;
  bool own_logins = false;
  // Its Profile's name ("Default" for the browser's own); empty in a file
  // without Profiles (the Firefox build's, or an older Arcla's): then the
  // logins above say.
  std::string profile;
  std::vector<FileItem> pinned;
};

struct FileFavorite {
  std::string url;
  std::string title;
  // The place in the file of a space whose logins it has; -1: none said.
  int space = -1;
};

struct SpacesFile {
  SpacesFile();
  SpacesFile(const SpacesFile&);
  SpacesFile(SpacesFile&&);
  SpacesFile& operator=(const SpacesFile&);
  SpacesFile& operator=(SpacesFile&&);
  ~SpacesFile();

  std::vector<FileSpace> spaces;
  std::vector<FileFavorite> favorites;
  // Read: how many things in the file could not be read and were left out.
  int skipped = 0;
};

struct FileCounts {
  int spaces = 0;
  int tabs = 0;
  int folders = 0;
  int splits = 0;
  int favorites = 0;
};
// What a list of rows holds (a split's tabs are counted as tabs).
FileCounts CountRows(const std::vector<FileItem>& rows);
FileCounts CountFile(const SpacesFile& file);
// "3 spaces, 7 pinned tabs, 1 folder, 1 split view, 2 favourites".
std::string CountsText(const FileCounts& counts);

// "Arcla Spaces 2026-12-05.json", with the local date.
std::string SpacesFileName(base::Time now);

// The file's text. `app` is who wrote it ("Arcla 0.2.0").
std::string WriteSpacesFile(const SpacesFile& file,
                            std::string_view app,
                            base::Time now);

// What a file holds, checked: what cannot be read is left out and counted in
// `skipped`. The error, as a sentence for the person, when the file as a
// whole cannot be imported.
base::expected<SpacesFile, std::string> ReadSpacesFile(std::string_view text);

// A name as `taken` below holds it.
std::string LowerName(std::string_view name);
// `name`, or "name (2)", "name (3)" ...: the first not in `taken` (lower-case
// names), within 40 letters. The name is added to `taken`.
std::string FreeSpaceName(std::string name, std::set<std::string>& taken);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_SPACES_FILE_H_
