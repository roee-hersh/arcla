// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_LOGINS_H_
#define CHROME_BROWSER_ARCLA_LOGINS_H_

#include <map>
#include <string>
#include <string_view>
#include <vector>

#include "base/memory/scoped_refptr.h"
#include "content/public/browser/storage_partition_config.h"

class GURL;

namespace base {
class FilePath;
}
class Profile;

namespace content {
class BrowserContext;
class SiteInstance;
class StoragePartition;
class WebContents;
}  // namespace content

namespace arcla {

// Logins per space (docs/firefox-design.md, "Logins per space"). The Firefox
// build keeps each space's cookies and site storage in a container; here a
// set of logins is a storage partition of the profile, named by an id
// (Space::logins). The empty id is the profile's own storage: the logins of
// the first space and of every space made before this. History, bookmarks,
// saved passwords, downloads and extensions are the profile's, shared by
// all.
//
// A tab's logins are fixed when it is made: its pages, whatever site they
// go to, stay in its partition (the browser's "fixed storage partition", as
// for a <webview>). A tab that has to change logins is opened again in its
// place (the sidebar does that).

// A new set's id.
std::string NewLoginsId();

// The partition of a set of logins. `id` must not be empty.
content::StoragePartitionConfig LoginsConfig(content::BrowserContext* context,
                                             std::string_view id);
// Where a new tab with these logins starts; null for the profile's own (the
// caller then does what the browser does). A private window has no sets.
scoped_refptr<content::SiteInstance> LoginsSiteInstance(
    content::BrowserContext* context,
    std::string_view id,
    const GURL& url);
// The storage of a set, for requests the browser makes itself.
content::StoragePartition* LoginsPartition(content::BrowserContext* context,
                                           std::string_view id);

// The logins a tab has: read from where its pages are kept, so it is true of
// a tab a page opened too.
std::string LoginsOf(content::WebContents* contents);
std::string LoginsOfInstance(content::SiteInstance* instance);

// The logins a tab comes back with, from the values saved with it
// (arcla/tab_data.h): its own, if a space still has them; else its space's.
std::string RestoredLogins(
    Profile* profile,
    const std::map<std::string, std::string>& extra_data);

// The logins a space has now; empty for a space that is not there.
std::string SpaceLogins(Profile* profile, std::string_view space_id);
// The logins of a tab opened in this window with nothing else to say whose
// it is (New Tab, the command bar, an address from another app): those of the
// window's space on screen, or, before its sidebar is there, of the space a
// new window starts on.
std::string WindowLogins(Profile* profile, int window_id);
// A Little Arcla (arcla/links.h): its page has the logins of the space it
// is offered to ("Open in ..."), so going there does not load it again.
bool IsLittleWindow(int window_id);

// Where the sets the spaces have (and keep for going back to Own) are on
// disk: the browser's sweep of unused storage leaves these.
std::vector<base::FilePath> LoginsPathsInUse(Profile* profile);

// Deletes a set's cookies and site storage for good. Not the profile's own.
void DeleteLogins(Profile* profile, std::string_view id);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_LOGINS_H_
