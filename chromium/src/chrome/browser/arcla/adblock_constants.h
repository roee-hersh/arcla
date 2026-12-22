// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_ADBLOCK_CONSTANTS_H_
#define CHROME_BROWSER_ARCLA_ADBLOCK_CONSTANTS_H_

namespace arcla {

// The ad blocker shipped with Arcla (docs/firefox-design.md, "Ad blocker"):
// uBlock Origin Lite, by its id in the Chrome Web Store.
inline constexpr char kAdblockId[] = "ddkjiahejlhfcafbddmgiahcphecmpfh";
// Arcla has installed it into this profile once (removed, it stays removed).
inline constexpr char kAdblockInstalledPref[] = "arcla.adblock.installed";
// For tests: another folder to take the package from, and none at all.
inline constexpr char kAdblockDirSwitch[] = "arcla-adblock-dir";
inline constexpr char kNoAdblockSwitch[] = "arcla-no-adblock";

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_ADBLOCK_CONSTANTS_H_
