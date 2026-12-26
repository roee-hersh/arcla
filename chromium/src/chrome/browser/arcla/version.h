// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_VERSION_H_
#define CHROME_BROWSER_ARCLA_VERSION_H_

#include <stdint.h>

#include <string>
#include <vector>

#include "base/containers/to_vector.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/version.h"
#include "base/version_info/version_info.h"

namespace arcla {

// Arcla's own version: what the update card compares a release with, and what
// a release is named after. The one place it is written.
inline constexpr char kArclaVersion[] = "1.3.2";

// The Chromium release Arcla is built on. The program's version is Chromium's
// with two digits more in its last part, one per Arcla release on that
// Chromium (159.0.8154.5901 on 159.0.8154.59; chrome/VERSION): Chromium's
// installer installs only a newer version, so a release on the same Chromium
// needs its own.
inline std::string ChromiumVersion() {
  std::vector<uint32_t> parts = version_info::GetVersion().components();
  if (parts.size() == 4) {
    parts[3] /= 100;
  }
  return base::JoinString(
      base::ToVector(parts, [](uint32_t p) { return base::NumberToString(p); }),
      ".");
}

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_VERSION_H_
