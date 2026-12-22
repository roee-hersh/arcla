// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_CLEAN_LINK_H_
#define CHROME_BROWSER_ARCLA_CLEAN_LINK_H_

#include "url/gurl.h"

namespace arcla {

// For tests: the file "Copy link" writes to, in place of the clipboard.
inline constexpr char kTestClipboardSwitch[] = "arcla-test-clipboard";

// A page's address as "Copy link" (Ctrl+Shift+C) copies it: without a name
// and password typed into it, and without the parameters that only track
// who followed the link (utm_source, fbclid, gclid...). Everything else is
// as it was, in the same order.
GURL CleanLink(const GURL& url);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_CLEAN_LINK_H_
