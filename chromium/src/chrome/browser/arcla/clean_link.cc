// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/clean_link.h"

#include <string>
#include <string_view>
#include <vector>

#include "base/strings/string_split.h"
#include "base/strings/string_util.h"

namespace arcla {

namespace {

// Parameters that only track, on any site: Firefox's query stripping list
// and the ones its "Copy Clean Link" strips everywhere.
constexpr std::string_view kTracking[] = {
    "__hsfp",        "__hssc",      "__hstc",         "__s",
    "_hsenc",        "_openstat",   "dclid",          "fbclid",
    "gbraid",        "gclid",       "hsctatracking",  "igshid",
    "mc_eid",        "ml_subscriber", "ml_subscriber_hash", "msclkid",
    "oft_c",         "oft_ck",      "oft_d",          "oft_id",
    "oft_ids",       "oft_k",       "oft_lk",         "oft_sk",
    "oly_anon_id",   "oly_enc_id",  "rb_clickid",     "s_cid",
    "twclid",        "vero_conv",   "vero_id",        "wbraid",
    "wickedid",      "yclid",       "utm_ad",         "utm_affiliate",
    "utm_brand",     "utm_campaign", "utm_content",   "utm_id",
    "utm_medium",    "utm_name",    "utm_source",     "utm_term",
};

bool Tracks(std::string_view name) {
  const std::string lower = base::ToLowerASCII(name);
  for (std::string_view tracking : kTracking) {
    if (lower == tracking) {
      return true;
    }
  }
  return false;
}

}  // namespace

GURL CleanLink(const GURL& url) {
  if (!url.is_valid()) {
    return url;
  }
  GURL::Replacements replacements;
  // Never a password that was typed into the address.
  if (url.has_username() || url.has_password()) {
    replacements.ClearUsername();
    replacements.ClearPassword();
  }
  std::string query;
  if (url.has_query()) {
    std::vector<std::string_view> kept;
    bool dropped = false;
    for (std::string_view pair :
         base::SplitStringPiece(url.query(), "&", base::KEEP_WHITESPACE,
                                base::SPLIT_WANT_ALL)) {
      if (Tracks(pair.substr(0, pair.find('=')))) {
        dropped = true;
      } else {
        kept.push_back(pair);
      }
    }
    if (dropped) {
      query = base::JoinString(kept, "&");
      if (query.empty()) {
        replacements.ClearQuery();
      } else {
        replacements.SetQueryStr(query);
      }
    }
  }
  return url.ReplaceComponents(replacements);
}

}  // namespace arcla
