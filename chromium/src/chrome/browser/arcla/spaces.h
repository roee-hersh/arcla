// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_SPACES_H_
#define CHROME_BROWSER_ARCLA_SPACES_H_

#include <string>
#include <string_view>
#include <vector>

#include "base/callback_list.h"
#include "base/functional/callback.h"

class PrefRegistrySimple;
class PrefService;

namespace arcla {

// The spaces, kept in the profile as the Firefox build keeps them
// ("arcla.spaces"): a list of {id, name, icon, color, mode}, in the
// switcher's order. Every window shares the list; each window has its own
// space on screen (the active space), kept here for the run.
inline constexpr char kSpacesPref[] = "arcla.spaces";
// Where a new window starts.
inline constexpr char kActiveSpacePref[] = "arcla.active_space";
// Where a link to another site opens from a favorite or a pinned row: in
// Peek (true, the default) or in a new tab (the sidebar's right-click menu,
// "Links in pinned tabs and favorites"; the Firefox build's
// arcla.peek.pinnedLinks).
inline constexpr char kPeekPinnedLinksPref[] = "arcla.peek.pinnedLinks";
// GitHub folders: the site they ask (the tests name a server on this
// computer with the switch), and each folder's state (JSON) by its key.
inline constexpr char kGithubBasePref[] = "arcla.github.base";
inline constexpr char kGithubFoldersPref[] = "arcla.github.folders";
inline constexpr char kGithubBaseSwitch[] = "arcla-github-base";
// The update card (ui/webui/arcla/arcla_page_handler_update.cc): what the
// last read of the feed offered (JSON), and when that read was.
inline constexpr char kUpdateOfferPref[] = "arcla.update.offer";
inline constexpr char kUpdateCheckedPref[] = "arcla.update.lastCheck";
// A test's own feed, on this computer.
inline constexpr char kUpdateFeedSwitch[] = "arcla-update-feed";
// With a test's feed, the app the update replaces (none: no update).
inline constexpr char kUpdateTargetSwitch[] = "arcla-update-target";
// When the window last came back by itself at a start after a crash
// (ui/startup/startup_browser_creator_impl.cc).
inline constexpr char kCrashRestorePref[] = "arcla.crashRestore";

struct Space {
  std::string id;
  std::string name;
  // An emoji, or empty.
  std::string icon;
  // One of the eight colours (kColours).
  std::string color;
  // "auto", "light" or "dark".
  std::string mode;
  // Tabs below the line unused this long go to the Archive (hours: one of
  // kArchiveHours; 12, as in Arc, for a new space).
  int archive_after = 12;
  // The AI panel's provider here (arcla/ai.h): its id, "none" (no AI in
  // this space) or empty (not chosen yet).
  std::string ai;
  // Its Profile (as in Arc; arcla/logins.h): the id of a set of cookies and
  // site storage, with the favorites and history that go with it; empty for
  // Default, the browser's own. Spaces with the same id share them.
  std::string logins;
  // Before Profiles: while it shared another space's logins, the set it had
  // before, kept for going back to Own. Only read, to make a Profile of it
  // (SyncProfiles); empty once that is done.
  std::string own;
  // Its history (arcla/space_history.h): "own" (the address bar suggests
  // only pages visited in this space, and other spaces do not suggest them),
  // or empty for shared with the other spaces of its Profile.
  std::string history;
};
inline constexpr int kArchiveHours[] = {12, 24, 168, 720};
bool IsArchiveHours(int hours);

// The eight colours a space can have (THEMES in arcla.js): a hue and a
// saturation, from which the light and dark looks are made.
struct Colour {
  const char* id;
  float h;
  float s;
};
inline constexpr Colour kColours[] = {
    {"lavender", 258, 72}, {"rose", 336, 78}, {"peach", 16, 88},
    {"sand", 42, 72},      {"mint", 152, 46}, {"sky", 204, 78},
    {"ocean", 228, 74},    {"graphite", 230, 7},
};
const Colour& ColourOf(std::string_view id);

void RegisterProfilePrefs(PrefRegistrySimple* registry);

// The spaces, checked (a broken entry is left out); never empty: a profile
// with none gets the first one, "Personal", lavender.
std::vector<Space> LoadSpaces(PrefService* prefs);
void SaveSpaces(PrefService* prefs, const std::vector<Space>& spaces);
// A new space's id, as the Firefox build makes them.
std::string NewSpaceId();

// Profiles, as in Arc: a named set of logins (Space::logins) with its
// favorites and its history; any number of spaces use one. Kept as a list of
// {id, name} ("arcla.profiles"). Default, the browser's own storage, has the
// empty id and is not in the list: LoadProfiles puts it first.
inline constexpr char kProfilesPref[] = "arcla.profiles";
inline constexpr char kDefaultProfileName[] = "Default";
struct SpaceProfile {
  std::string id;
  std::string name;
};
std::vector<SpaceProfile> LoadProfiles(PrefService* prefs);
// (Default is not written.)
void SaveProfiles(PrefService* prefs, const std::vector<SpaceProfile>& list);
// The profile of this id; null for none.
const SpaceProfile* ProfileOf(const std::vector<SpaceProfile>& list,
                              std::string_view id);
// The profile with this name, case and spaces at the ends left aside; null
// for none.
const SpaceProfile* ProfileNamed(const std::vector<SpaceProfile>& list,
                                 std::string_view name);
// A name as it is kept: spaces at the ends gone, at most 40 letters.
std::string CleanProfileName(std::string_view name);
// `name`, or with a number after it when a profile has it already.
std::string FreeProfileName(const std::vector<SpaceProfile>& list,
                            const std::string& name);
// Every set of logins a space has is a profile: one that is not yet (a
// space's from before Profiles, or from an import) becomes one, named after
// the first space with it. A set a space kept for going back to Own (before
// Profiles) becomes one too, named after that space, and is no longer kept
// by the space. Nothing is deleted or opened again. True when anything was
// written.
bool SyncProfiles(PrefService* prefs);

// A new profile's starting space, "Personal", made in this run (empty when
// the profile had its spaces already): an import takes its place while it
// is still empty.
std::string StarterSpace(PrefService* prefs);
void ForgetStarterSpace(PrefService* prefs);

// The window's space on screen (by the window's session id). Empty until the
// window's sidebar sets it.
std::string ActiveSpace(int window_id);
void SetActiveSpace(int window_id, std::string_view space_id);
void ForgetWindow(int window_id);
// Runs `callback` with a window's id when its space on screen changes.
base::CallbackListSubscription AddActiveSpaceCallback(
    base::RepeatingCallback<void(int)> callback);

// Arcla's keys that act on spaces and rows (SHORTCUTS in arcla.js). The
// browser's command table sends them here; the window's sidebar, which knows
// the spaces and rows, takes them.
enum class Key {
  kNextSpace,      // Ctrl+Alt+Right
  kPreviousSpace,  // Ctrl+Alt+Left
  kSpace,          // Ctrl+1 to 9: the space at that place (0 to 8)
  kPin,            // Ctrl+D: pin or unpin the tab on screen
};
using KeyHandler = base::RepeatingCallback<void(Key key, int place)>;
// A null handler forgets the window.
void SetKeyHandler(int window_id, KeyHandler handler);
// False when the window has no sidebar to take it (the key is then the
// browser's own, as before).
bool RunKey(int window_id, Key key, int place = 0);

// The command bar's actions that the window's sidebar does (New Folder, Clear
// Unpinned Tabs, Collapse All Folders, ...): `action` names one, as
// ArclaPageHandler::OnAction knows them.
using ActionHandler = base::RepeatingCallback<void(const std::string& action)>;
// A null handler forgets the window.
void SetActionHandler(int window_id, ActionHandler handler);
// False when the window has no sidebar to take it.
bool RunAction(int window_id, const std::string& action);

// A window about to close (by its session id), before its pages are asked
// whether they may go: the same rows in every window hand its pages to
// another window first (ui/webui/arcla/arcla_windows.h). One handler.
using WindowClosingHandler = base::RepeatingCallback<void(int window_id)>;
void SetWindowClosingHandler(WindowClosingHandler handler);
void WindowClosing(int window_id);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_SPACES_H_
