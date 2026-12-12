// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_EXTENSIONS_ARCLA_ADBLOCK_LOADER_H_
#define CHROME_BROWSER_EXTENSIONS_ARCLA_ADBLOCK_LOADER_H_

#include <optional>
#include <string>

#include "base/files/file_path.h"
#include "base/memory/raw_ptr.h"
#include "chrome/browser/extensions/external_loader.h"

class Profile;

namespace arcla {

// The ad blocker shipped with Arcla (docs/firefox-design.md, "Ad blocker"):
// uBlock Origin Lite, the package the Chrome Web Store publishes, unchanged,
// in the folder "arcla" beside the program with a note of its version
// (ublock.json; chromium/scripts put both there).
struct BundledAdblock {
  std::string version;
  base::FilePath crx;
};

// Reads the note; nothing when the build has no ad blocker in it. Blocking.
std::optional<BundledAdblock> ReadBundledAdblock();

// Hands the package to the browser's own installer of extensions that come
// with it, once for each profile: the ad blocker is then an ordinary
// extension of the profile (it can be turned off, removed, and it updates
// itself from the store). Removed, it stays removed. Still installed, a newer
// one shipped with a newer Arcla replaces it (never an older one: the
// installer keeps the newer of the two).
class AdblockLoader : public extensions::ExternalLoader {
 public:
  explicit AdblockLoader(Profile* profile);
  AdblockLoader(const AdblockLoader&) = delete;
  AdblockLoader& operator=(const AdblockLoader&) = delete;

 protected:
  void StartLoading() override;

 private:
  ~AdblockLoader() override;
  void OnRead(std::optional<BundledAdblock> bundled);

  raw_ptr<Profile> profile_;
};

}  // namespace arcla

#endif  // CHROME_BROWSER_EXTENSIONS_ARCLA_ADBLOCK_LOADER_H_
