// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_TAB_DATA_H_
#define CHROME_BROWSER_ARCLA_TAB_DATA_H_

#include <map>
#include <string>
#include <string_view>

#include "base/callback_list.h"
#include "base/functional/callback.h"
#include "content/public/browser/web_contents_user_data.h"

namespace arcla {

// The values Arcla keeps on a tab, as the Firefox build keeps them in the
// session ("arcla-pinned", "arcla-space"): they are saved with the session
// under these keys and come back with a restored or reopened tab.
inline constexpr char kPinnedKey[] = "arcla.pinned";
inline constexpr char kSpaceKey[] = "arcla.space";
// A folder's holder: a blank tab that is never a row, never shown and never
// counted. The browser ends a tab group when its last tab leaves, and a folder
// stays until it is deleted (as in Arc), so every folder keeps one.
inline constexpr char kHolderKey[] = "arcla.holder";
// Folders inside folders, as Arc's: a folder's own key, on its holder; and on
// the holder of a folder inside another folder, that folder's key. A folder
// inside another one comes right after it (and after the folders before it
// in there) in the window's tabs.
inline constexpr char kFolderIdKey[] = "arcla.folder";
inline constexpr char kParentKey[] = "arcla.parent";
// GitHub folders (docs/firefox-design.md, "A GitHub folder"): the folder's
// key, on its holder and on each of its rows; a row's pull request
// ("owner/name#12"); and, on a row taken out of its folder, the pull request
// it was.
inline constexpr char kGithubFolderKey[] = "arcla.gh.folder";
inline constexpr char kGithubKey[] = "arcla.gh";
inline constexpr char kGithubWasKey[] = "arcla.gh.was";
// A pinned row's or a favorite's own page, as Arc keeps it: the address it was
// saved with and that page's title. Browsing away in the tab leaves them; the
// row shows them and its icon takes the tab back.
inline constexpr char kHomeKey[] = "arcla.home";
inline constexpr char kHomeTitleKey[] = "arcla.home.title";

// The tab's logins (arcla/logins.h), kept so that it comes back with them:
// a set's id, or kOwnLoginsValue for the profile's own. A tab with no value
// (one from before, one made for a space) has its space's.
inline constexpr char kLoginsKey[] = "arcla.logins";
inline constexpr char kOwnLoginsValue[] = "-";

// The same rows in every window, as in Arc: every tab has a row id, the same
// in each window for the same row. A row's page lives in one window; in each
// other window the row is a placeholder (kPlaceholderKey "1"): a light tab
// with the row's values and its address and title to draw, never loaded
// (ui/webui/arcla/arcla_windows.h).
inline constexpr char kRowKey[] = "arcla.row";
inline constexpr char kPlaceholderKey[] = "arcla.ph";
// On a placeholder being closed in a way that leaves a Recently Closed entry:
// the window with its page closes that with one (not saved).
inline constexpr char kClosedWithHistoryKey[] = "arcla.ph.history";

class TabData : public content::WebContentsUserData<TabData> {
 public:
  TabData(const TabData&) = delete;
  TabData& operator=(const TabData&) = delete;
  ~TabData() override;

  // The value under `key`; empty when there is none.
  static std::string Get(content::WebContents* contents, std::string_view key);
  // Sets it for this run. Saving it is the caller's (the session service is
  // not known here); an empty value removes it.
  static void Set(content::WebContents* contents,
                  std::string_view key,
                  std::string_view value);

  // A pinned row: a tab above the sidebar's divider. (A favorite is one of
  // Chromium's own pinned tabs, and is not this.)
  static bool IsPinnedRow(content::WebContents* contents);
  static bool IsHolder(content::WebContents* contents);
  // A row that is open in another window (kPlaceholderKey).
  static bool IsPlaceholder(content::WebContents* contents);

  // Runs `callback` with the tab after each Set that changes a value.
  static base::CallbackListSubscription AddChangedCallback(
      base::RepeatingCallback<void(content::WebContents*)> callback);

  // Every value of the tab, for the session.
  static const std::map<std::string, std::string>& All(
      content::WebContents* contents);
  // Takes Arcla's values out of a restored tab's saved ones.
  static void RestoreFromExtraData(
      content::WebContents* contents,
      const std::map<std::string, std::string>& extra_data);

 private:
  friend class content::WebContentsUserData<TabData>;
  explicit TabData(content::WebContents* contents);

  std::map<std::string, std::string> values_;

  WEB_CONTENTS_USER_DATA_KEY_DECL();
};

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_TAB_DATA_H_
