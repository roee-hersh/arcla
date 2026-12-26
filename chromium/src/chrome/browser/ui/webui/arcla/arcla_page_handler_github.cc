// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// GitHub folders (docs/firefox-design.md, "A GitHub folder"): the browser's
// part. The sidebar's page decides what to ask and reads the answer
// (resources/arcla/github.ts). Here: the request itself, made as the site so
// that its own cookies go with it and only ever to the site; each folder's
// state in the profile; the folder's tabs, which are made to match the rows
// the page gives; and the folder's menu.
//
// A GitHub folder is a folder whose holder carries its key
// (arcla.gh.folder). A row is a tab that carries its pull request's id
// (arcla.gh) and its folder's key; it loads when first shown. Both are kept
// by the session.

#include <algorithm>
#include <array>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "base/command_line.h"
#include "base/no_destructor.h"
#include "base/strings/strcat.h"
#include "net/base/load_flags.h"
#include "base/functional/bind.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/sequenced_task_runner.h"
#include "base/time/time.h"
#include "base/strings/string_util.h"
#include "base/uuid.h"
#include "base/values.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/logins.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser.h"
#include "chrome/browser/ui/navigator/browser_navigator.h"
#include "chrome/browser/ui/navigator/browser_navigator_params.h"
#include "chrome/browser/ui/browser_tabrestore.h"
#include "chrome/browser/ui/tabs/tab_enums.h"
#include "chrome/browser/ui/tabs/tab_group_model.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "chrome/browser/ui/webui/arcla/arcla_windows.h"
#include "components/prefs/pref_service.h"
#include "components/prefs/scoped_user_pref_update.h"
#include "components/sessions/core/serialized_navigation_entry.h"
#include "components/sessions/core/serialized_user_agent_override.h"
#include "components/tab_groups/tab_group_color.h"
#include "components/tab_groups/tab_group_id.h"
#include "components/tab_groups/tab_group_visual_data.h"
#include "components/tabs/public/tab_group.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/browser/navigation_entry.h"
#include "content/public/browser/storage_partition.h"
#include "content/public/browser/web_contents.h"
#include "net/base/isolation_info.h"
#include "net/cookies/site_for_cookies.h"
#include "net/http/http_response_headers.h"
#include "net/http/http_util.h"
#include "net/traffic_annotation/network_traffic_annotation.h"
#include "services/network/public/cpp/resource_request.h"
#include "services/network/public/cpp/shared_url_loader_factory.h"
#include "services/network/public/cpp/simple_url_loader.h"
#include "services/network/public/mojom/fetch_api.mojom.h"
#include "services/network/public/mojom/url_response_head.mojom.h"
#include "ui/base/page_transition_types.h"
#include "ui/base/window_open_disposition.h"
#include "ui/menus/simple_menu_model.h"
#include "url/gurl.h"
#include "url/origin.h"
#include "third_party/re2/src/re2/re2.h"

namespace {

constexpr char kDefaultBase[] = "https://github.com";
// A folder's saved state is small; anything much larger is not one.
constexpr size_t kMaxState = 2 * 1024 * 1024;
constexpr size_t kMaxRows = 500;
constexpr size_t kMaxMenuRepos = 300;
constexpr std::array<int, 4> kIntervals = {5, 15, 30, 60};

// The folder's menu. (Above every id of arcla_page_handler.cc's menus.)
enum GithubCommand {
  kGhFirst = 9200,
  kGhAssigned = kGhFirst,
  kGhReview,
  kGhCreated,
  kGhDrafts,
  kGhRepos,
  kGhNoRepos,
  kGhEveryMenu,
  kGhRefresh,
  kGhLast,
  kGhRename,
  kGhDelete,
  // "Refresh every": + minutes.
  kGhEvery = 9300,
  // One per repository listed.
  kGhRepo = 9400,
  kGhEnd = 9400 + static_cast<int>(kMaxMenuRepos),
};

// An organization's name as GitHub allows it: 1-39 letters, digits and
// single hyphens, not at either end. Only such a name goes into the single
// sign-on page's path.
bool IsGithubLogin(const std::string& name) {
  if (name.empty() || name.size() > 39 || name.front() == '-' ||
      name.back() == '-' || name.find("--") != std::string::npos) {
    return false;
  }
  return std::ranges::all_of(
      name, [](char c) { return base::IsAsciiAlphaNumeric(c) || c == '-'; });
}

// A pull request's or an issue's own page, "/owner/name/pull/12": read only
// for the live channels GitHub gives it (GithubListen).
bool IsItemPage(std::string_view path) {
  static const base::NoDestructor<re2::RE2> kItem(
      R"(/[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/(pull|issues)/[0-9]{1,10})");
  return re2::RE2::FullMatch(path, *kItem);
}

// The pull request or issue a page of the site is of ("/owner/name/pull/12",
// in lower case: GitHub's names are not case sensitive), for any of its
// pages (its files, its commits); empty for another page.
std::string ItemOf(const GURL& url, const GURL& base) {
  static const base::NoDestructor<re2::RE2> kItem(
      R"((/[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/(?:pull|issues)/[0-9]{1,10})(?:/.*)?)");
  std::string item;
  if (!url.is_valid() || !url::IsSameOriginWith(url, base) ||
      !re2::RE2::FullMatch(url.path(), *kItem, &item)) {
    return std::string();
  }
  return base::ToLowerASCII(item);
}

// The pull request a tab of a folder made a GitHub folder is of: of the page
// it was pinned with, else of the one it is on, else of the first one in its
// history that is one (a row browsed away to its organization's page before
// it had a page of its own).
std::string ItemOfTab(content::WebContents* contents, const GURL& base) {
  std::string item =
      ItemOf(GURL(arcla::TabData::Get(contents, arcla::kHomeKey)), base);
  if (item.empty()) {
    item = ItemOf(contents->GetVisibleURL(), base);
  }
  content::NavigationController& history = contents->GetController();
  for (int i = 0; item.empty() && i < history.GetEntryCount(); ++i) {
    item = ItemOf(history.GetEntryAtIndex(i)->GetURL(), base);
  }
  return item;
}

// A signed channel as GitHub's pages carry it: base64 of {"c":..,"t":..},
// "--", the signature.
bool IsSignedChannel(const std::string& channel) {
  static const base::NoDestructor<re2::RE2> kSigned(
      R"([A-Za-z0-9+/]{8,400}={0,2}--[0-9a-f]{16,128})");
  return re2::RE2::FullMatch(channel, *kSigned);
}

std::string IdOf(tabs::TabInterface* tab) {
  return base::NumberToString(tab->GetHandle().raw_value());
}

constexpr net::NetworkTrafficAnnotationTag kTraffic =
    net::DefineNetworkTrafficAnnotation("arcla_github_folder", R"(
      semantics {
        sender: "Arcla GitHub folder"
        description:
          "A GitHub folder in the sidebar lists the user's open pull "
          "requests (or assigned issues). It asks github.com for that list "
          "with the login the browser already has there."
        trigger:
          "The user made a GitHub folder. It asks when made, every 5 to 60 "
          "minutes as set in its menu, when opened after longer than that, "
          "and on Refresh now."
        data: "The search for the user's own pull requests or issues."
        destination: WEBSITE
        internal {
          contacts { email: "noreply@arcla.invalid" }
        }
        user_data {
          type: ACCESS_TOKEN
        }
        last_reviewed: "2026-12-12"
      }
      policy {
        cookies_allowed: YES
        cookies_store: "user"
        setting: "Delete the GitHub folder (right-click it, Delete folder)."
        policy_exception_justification: "Not implemented."
      })");

}  // namespace

GURL ArclaPageHandler::GithubBase() const {
  // The tests point the folders at a server on this computer.
  std::string base =
      base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(
          arcla::kGithubBaseSwitch);
  if (base.empty()) {
    base = browser_->GetProfile()->GetPrefs()->GetString(
        arcla::kGithubBasePref);
  }
  const GURL url(base);
  if (!url.is_valid() || !url.SchemeIsHTTPOrHTTPS()) {
    return GURL(kDefaultBase);
  }
  return url.DeprecatedGetOriginAsURL();
}

void ArclaPageHandler::GithubInit(GithubInitCallback callback) {
  Profile* profile = browser_->GetProfile();
  base::flat_map<std::string, std::string> folders;
  if (!profile->IsOffTheRecord()) {
    for (const auto [key, value] :
         profile->GetPrefs()->GetDict(arcla::kGithubFoldersPref)) {
      if (value.is_string()) {
        folders[key] = value.GetString();
      }
    }
  }
  std::string base = GithubBase().spec();
  // An origin, as the page compares it: no slash at its end.
  if (base.ends_with("/")) {
    base.pop_back();
  }
  std::move(callback).Run(base, profile->IsOffTheRecord(), std::move(folders));
  SendGithubMarks();
}

void ArclaPageHandler::GithubSave(const std::string& key,
                                  const std::string& state) {
  Profile* profile = browser_->GetProfile();
  // Only a folder of this window, and nothing of a private window's.
  if (profile->IsOffTheRecord() || key.empty() || key.size() > 64 ||
      state.size() > kMaxState || !GithubGroup(key)) {
    return;
  }
  ScopedDictPrefUpdate update(profile->GetPrefs(), arcla::kGithubFoldersPref);
  if (state.empty()) {
    update->Remove(key);
  } else {
    update->Set(key, state);
  }
}

void ArclaPageHandler::GithubForget(const std::string& key) {
  // A deleted folder hears nothing more.
  if (auto it = github_listening_.find(key); it != github_listening_.end()) {
    const std::string logins = it->second.logins;
    github_listening_.erase(it);
    GithubLiveUpdate(logins);
  }
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord() || key.empty()) {
    return;
  }
  ScopedDictPrefUpdate update(profile->GetPrefs(), arcla::kGithubFoldersPref);
  update->Remove(key);
}

void ArclaPageHandler::SetGithubHome(const std::string& tab_id,
                                     const std::string& url,
                                     const std::string& title) {
  const int index = IndexOf(tab_id);
  if (index < 0) {
    return;
  }
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetWebContentsAt(index);
  const GURL home(url);
  // Only a GitHub folder's row, and only to a pull request's or an issue's
  // page on the folder's site.
  if (arcla::TabData::Get(contents, arcla::kGithubKey).empty() ||
      !home.is_valid() || !home.SchemeIsHTTPOrHTTPS() ||
      !url::Origin::Create(GithubBase()).IsSameOriginWith(home) ||
      !IsItemPage(home.GetPath()) ||
      arcla::TabData::Get(contents, arcla::kHomeKey) == home.spec()) {
    return;
  }
  MarkValue(index, arcla::kHomeKey, home.spec());
  MarkValue(index, arcla::kHomeTitleKey, title.substr(0, 300));
  SendPinnedRows();
}

void ArclaPageHandler::GithubFetch(const std::string& key,
                                   const std::string& url,
                                   const std::string& accept,
                                   GithubFetchCallback callback) {
  const GURL target(url);
  const url::Origin site = url::Origin::Create(GithubBase());
  // Only the site's two lists, and only for a window that has a folder.
  const bool allowed =
      target.is_valid() && site.IsSameOriginWith(target) &&
      (target.GetPath() == "/pulls" || target.GetPath() == "/issues/assigned" ||
       IsItemPage(target.GetPath())) &&
      accept.size() <= 200 && net::HttpUtil::IsValidHeaderValue(accept) &&
      github_loaders_.size() < 16;
  if (!allowed) {
    std::move(callback).Run(arcla::mojom::GithubAnswer::New());
    return;
  }
  auto request = std::make_unique<network::ResourceRequest>();
  request->url = target;
  request->method = "GET";
  request->headers.SetHeader("Accept", accept);
  // A row's own page, read for its live channels: neither from the cache
  // (the channels are signed with the time) nor into it (the tab that opens
  // the row loads it afresh).
  if (IsItemPage(target.GetPath())) {
    request->load_flags = net::LOAD_DISABLE_CACHE;
  }
  // As the site itself: its own cookies go with the request (a private
  // window's profile has its private session's).
  request->credentials_mode = network::mojom::CredentialsMode::kInclude;
  request->site_for_cookies = net::SiteForCookies::FromOrigin(site);
  request->request_initiator = site;
  request->trusted_params = network::ResourceRequest::TrustedParams();
  request->trusted_params->isolation_info = net::IsolationInfo::Create(
      net::IsolationInfo::RequestType::kOther, site, site,
      net::SiteForCookies::FromOrigin(site));
  std::unique_ptr<network::SimpleURLLoader> loader =
      network::SimpleURLLoader::Create(std::move(request), kTraffic);
  loader->SetAllowHttpErrorResults(true);
  loader->SetTimeoutDuration(base::Seconds(30));
  network::SimpleURLLoader* raw = loader.get();
  github_loaders_.push_back(std::move(loader));
  // With the logins of the folder's space (arcla/logins.h): GitHub answers
  // for whoever is signed in there.
  const std::string logins = GithubLogins(key);
  raw->DownloadToString(
      arcla::LoginsPartition(browser_->GetProfile(), logins)
          ->GetURLLoaderFactoryForBrowserProcess()
          .get(),
      base::BindOnce(&ArclaPageHandler::OnGithubAnswer,
                     weak_factory_.GetWeakPtr(), raw, std::move(callback)),
      network::SimpleURLLoader::kMaxBoundedStringDownloadSize);
}

void ArclaPageHandler::OnGithubAnswer(network::SimpleURLLoader* loader,
                                      GithubFetchCallback callback,
                                      std::optional<std::string> body) {
  auto answer = arcla::mojom::GithubAnswer::New();
  const network::mojom::URLResponseHead* head = loader->ResponseInfo();
  if (body && head && head->headers) {
    answer->ok = true;
    answer->status = head->headers->response_code();
    answer->type = head->mime_type;
    answer->final_url = loader->GetFinalURL().spec();
    answer->text = std::move(*body);
  }
  std::erase_if(github_loaders_,
                [loader](const auto& each) { return each.get() == loader; });
  std::move(callback).Run(std::move(answer));
}

std::string ArclaPageHandler::GithubLogins(const std::string& key) const {
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (arcla::TabData::IsHolder(contents) &&
        arcla::TabData::Get(contents, arcla::kGithubFolderKey) == key) {
      return LoginsOfSpace(SpaceOf(contents));
    }
  }
  return std::string();
}

void ArclaPageHandler::GithubListen(const std::string& key,
                                    const std::string& socket_url,
                                    const std::vector<std::string>& channels) {
  // The site's own live socket: alive.<site> over wss, or, when the tests
  // point the folders at a server on this computer, a socket on it.
  const GURL site = GithubBase();
  const GURL url(socket_url);
  const bool url_ok =
      url.is_valid() &&
      ((url.SchemeIs("wss") && url.host() == base::StrCat({"alive.", site.host()})) ||
       ((site.host() == "127.0.0.1" || site.host() == "localhost") &&
        url.SchemeIs("ws") && url.host() == site.host() &&
        url.EffectiveIntPort() == site.EffectiveIntPort()));
  std::set<std::string> heard;
  if (url_ok && GithubGroup(key) && channels.size() <= 400) {
    for (const std::string& channel : channels) {
      if (IsSignedChannel(channel)) {
        heard.insert(channel);
      }
    }
  }
  std::set<std::string> touched;
  if (auto it = github_listening_.find(key); it != github_listening_.end()) {
    touched.insert(it->second.logins);
    github_listening_.erase(it);
  }
  if (!heard.empty()) {
    const std::string logins = GithubLogins(key);
    github_listening_[key] = {logins, url, std::move(heard)};
    touched.insert(logins);
  }
  for (const std::string& logins : touched) {
    GithubLiveUpdate(logins);
  }
}

void ArclaPageHandler::GithubLiveUpdate(const std::string& logins) {
  GURL url;
  std::set<std::string> channels;
  for (const auto& [key, listening] : github_listening_) {
    if (listening.logins == logins) {
      url = listening.url;
      channels.insert(listening.channels.begin(), listening.channels.end());
    }
  }
  auto it = github_live_.find(logins);
  if (channels.empty()) {
    if (it != github_live_.end()) {
      github_live_.erase(it);
    }
    return;
  }
  if (it == github_live_.end()) {
    auto pushed = base::BindRepeating(
        [](base::WeakPtr<ArclaPageHandler> self, const std::string& channel) {
          if (self) {
            self->page_->GithubPushed(channel, true);
          }
        },
        weak_factory_.GetWeakPtr());
    auto state = base::BindRepeating(
        [](base::WeakPtr<ArclaPageHandler> self, bool open) {
          if (self) {
            self->page_->GithubPushed(std::string(), open);
          }
        },
        weak_factory_.GetWeakPtr());
    it = github_live_
             .emplace(logins,
                      std::make_unique<ArclaGithubLive>(
                          arcla::LoginsPartition(browser_->GetProfile(),
                                                 logins),
                          url::Origin::Create(GithubBase()), pushed, state))
             .first;
  }
  it->second->Set(url, std::move(channels));
}

std::optional<tab_groups::TabGroupId> ArclaPageHandler::GithubGroup(
    const std::string& key) const {
  TabStripModel* model = browser_->GetTabStripModel();
  if (key.empty()) {
    return std::nullopt;
  }
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (arcla::TabData::IsHolder(contents) &&
        arcla::TabData::Get(contents, arcla::kGithubFolderKey) == key) {
      return model->GetTabGroupForTab(i);
    }
  }
  return std::nullopt;
}

std::string ArclaPageHandler::GithubKeyOf(
    const tab_groups::TabGroupId& group) const {
  TabStripModel* model = browser_->GetTabStripModel();
  for (int i : TabsOfFolder(model, group)) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (arcla::TabData::IsHolder(contents)) {
      const std::string key =
          arcla::TabData::Get(contents, arcla::kGithubFolderKey);
      if (!key.empty()) {
        return key;
      }
    }
  }
  return std::string();
}

void ArclaPageHandler::SendGithubMarks() {
  TabStripModel* model = browser_->GetTabStripModel();
  auto marks = arcla::mojom::GithubMarks::New();
  std::map<tab_groups::TabGroupId, std::string> keys;
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    const std::optional<tab_groups::TabGroupId> group =
        model->GetTabGroupForTab(i);
    if (!group || !arcla::TabData::IsHolder(contents)) {
      continue;
    }
    const std::string key =
        arcla::TabData::Get(contents, arcla::kGithubFolderKey);
    if (!key.empty()) {
      marks->folders[IdOf(model->GetTabAtIndex(i))] = key;
      keys[*group] = key;
    }
  }
  std::set<int32_t> here;
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    const std::string was = arcla::TabData::Get(contents, arcla::kGithubWasKey);
    if (!was.empty()) {
      marks->outside.push_back(was);
    }
    const std::string id = arcla::TabData::Get(contents, arcla::kGithubKey);
    const std::optional<tab_groups::TabGroupId> group =
        model->GetTabGroupForTab(i);
    if (id.empty() || arcla::TabData::IsHolder(contents) || !group) {
      continue;
    }
    const auto key = keys.find(*group);
    if (key == keys.end() ||
        key->second !=
            arcla::TabData::Get(contents, arcla::kGithubFolderKey)) {
      continue;
    }
    tabs::TabInterface* tab = model->GetTabAtIndex(i);
    auto row = arcla::mojom::GithubTab::New();
    row->key = key->second;
    row->id = id;
    row->gone = gh_gone_.contains(tab->GetHandle().raw_value());
    here.insert(tab->GetHandle().raw_value());
    marks->rows[IdOf(tab)] = std::move(row);
  }
  std::erase_if(gh_gone_, [&](int32_t handle) { return !here.contains(handle); });
  page_->GithubMarksChanged(std::move(marks));
}

void ArclaPageHandler::NewGithubFolder(const std::string& kind) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int at = MakeHolder(NewFolderIndex(model));
  if (at < 0) {
    return;
  }
  const std::string key = base::Uuid::GenerateRandomV4().AsLowercaseString();
  MarkValue(at, arcla::kGithubFolderKey, key);
  const tab_groups::TabGroupId group = model->AddToNewGroup({at});
  model->ChangeTabGroupVisuals(
      group, tab_groups::TabGroupVisualData(
                 kind == "issues" ? u"Issues" : u"Pull requests",
                 tab_groups::TabGroupColorId::kGrey, /*is_collapsed=*/false));
  SendPinnedRows();
  page_->GithubFolderMade(key, kind == "issues" ? "issues" : "pulls");
}

void ArclaPageHandler::MakeGithubFolderOf(const tab_groups::TabGroupId& group,
                                          const std::string& kind) {
  const int holder = HolderIndex(group);
  if (holder < 0 || IsGithubFolder(group)) {
    return;
  }
  const std::string key = base::Uuid::GenerateRandomV4().AsLowercaseString();
  MarkValue(holder, arcla::kGithubFolderKey, key);
  gh_adopting_.insert(key);
  SendPinnedRows();
  page_->GithubFolderMade(key, kind == "issues" ? "issues" : "pulls");
}

void ArclaPageHandler::GithubSetRows(
    const std::string& key,
    std::vector<arcla::mojom::GithubRowPtr> rows) {
  TabStripModel* model = browser_->GetTabStripModel();
  const std::optional<tab_groups::TabGroupId> group = GithubGroup(key);
  // (The same rows are in every window: one window fills the folder, and
  // the others get its rows.)
  if (!group || rows.size() > kMaxRows || !ArclaWindows::IsLead(browser_)) {
    return;
  }
  const GURL base = GithubBase();
  std::string space;
  std::vector<tabs::TabInterface*> inside;
  for (int i : TabsOfFolder(model, *group)) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (arcla::TabData::IsHolder(contents)) {
      space = SpaceOf(contents);
    } else {
      inside.push_back(model->GetTabAtIndex(i));
    }
  }
  std::set<std::string> want;
  for (const arcla::mojom::GithubRowPtr& row : rows) {
    want.insert(row->id);
  }
  // A tab the folder had before it was a GitHub folder (made one, or Arc's
  // live folder imported) is the row of its pull request, kept as it is;
  // one whose pull request is not listed goes under the folder.
  if (gh_adopting_.erase(key)) {
    std::map<std::string, const arcla::mojom::GithubRow*> by_item;
    for (const arcla::mojom::GithubRowPtr& row : rows) {
      if (const std::string item = ItemOf(GURL(row->url), base);
          !item.empty() && !row->id.empty() && row->id.size() <= 300) {
        by_item.emplace(item, row.get());
      }
    }
    std::set<std::string> taken;
    for (tabs::TabInterface* tab : inside) {
      content::WebContents* contents = tab->GetContents();
      if (!arcla::TabData::Get(contents, arcla::kGithubKey).empty()) {
        taken.insert(arcla::TabData::Get(contents, arcla::kGithubKey));
      }
    }
    std::vector<tabs::TabInterface*> loose;
    bool adopted = false;
    for (tabs::TabInterface* tab : inside) {
      content::WebContents* contents = tab->GetContents();
      if (!arcla::TabData::Get(contents, arcla::kGithubKey).empty()) {
        continue;
      }
      const auto found = by_item.find(ItemOfTab(contents, base));
      const int at = model->GetIndexOfTab(tab);
      if (found == by_item.end() || taken.contains(found->second->id) ||
          at < 0) {
        loose.push_back(tab);
        continue;
      }
      const arcla::mojom::GithubRow& row = *found->second;
      taken.insert(row.id);
      MarkValue(at, arcla::kGithubKey, row.id);
      MarkValue(at, arcla::kGithubFolderKey, key);
      MarkValue(at, arcla::kHomeKey, GURL(row.url).spec());
      MarkValue(at, arcla::kHomeTitleKey, row.title.substr(0, 300));
      adopted = true;
    }
    for (tabs::TabInterface* tab : loose) {
      PutUnderFolder(tab, *group);
    }
    if (adopted || !loose.empty()) {
      SendPinnedRows();
    }
    std::erase_if(inside, [](tabs::TabInterface* tab) {
      return arcla::TabData::Get(tab->GetContents(), arcla::kGithubKey)
          .empty();
    });
  }
  // The rows there are: kept, or closed when their pull request left the
  // list. One that is on screen stays until another tab is (merged or closed
  // while you look at it).
  std::map<std::string, tabs::TabInterface*> by_id;
  tabs::TabInterface* active = model->GetActiveTab();
  for (tabs::TabInterface* tab : inside) {
    const std::string id =
        arcla::TabData::Get(tab->GetContents(), arcla::kGithubKey);
    if (id.empty() ||
        arcla::TabData::Get(tab->GetContents(), arcla::kGithubFolderKey) !=
            key) {
      continue;
    }
    const int32_t handle = tab->GetHandle().raw_value();
    if (want.contains(id) && !by_id.contains(id)) {
      by_id[id] = tab;
      gh_gone_.erase(handle);
    } else if (tab == active) {
      gh_gone_.insert(handle);
    } else {
      GithubCloseRow(tab);
    }
  }
  // The rows wanted, in the order of the list: new ones are tabs that load
  // when first shown.
  std::vector<tabs::TabInterface*> ordered;
  for (const arcla::mojom::GithubRowPtr& row : rows) {
    if (const auto found = by_id.find(row->id); found != by_id.end()) {
      ordered.push_back(found->second);
      continue;
    }
    const GURL url(row->url);
    // Only pages of the site itself become tabs.
    if (!url.is_valid() || !url::IsSameOriginWith(url, base) ||
        row->id.empty() || row->id.size() > 300 || by_id.contains(row->id)) {
      continue;
    }
    std::vector<sessions::SerializedNavigationEntry> navs(1);
    navs[0].set_index(0);
    navs[0].set_virtual_url(url);
    navs[0].set_title(base::UTF8ToUTF16(row->title.substr(0, 500)));
    navs[0].set_transition_type(ui::PAGE_TRANSITION_AUTO_BOOKMARK);
    navs[0].set_timestamp(base::Time::Now());
    const std::map<std::string, std::string> extra = {
        {arcla::kSpaceKey, space},
        {arcla::kGithubKey, row->id},
        {arcla::kGithubFolderKey, key},
        // Its own page is the pull request's (Arc's pinned URL).
        {arcla::kHomeKey, url.spec()},
        {arcla::kHomeTitleKey, row->title.substr(0, 300)}};
    content::WebContents* contents = chrome::AddRestoredTab(
        browser_, navs, TabsOfFolder(model, *group).back() + 1,
        /*selected_navigation=*/0, /*extension_app_id=*/std::string(), group,
        /*select=*/false, /*pin=*/false, base::TimeTicks::Now(),
        base::Time::Now(), /*storage_namespace=*/nullptr,
        sessions::SerializedUserAgentOverride(), extra,
        /*from_session_restore=*/false, /*is_active_browser=*/std::nullopt);
    const int at = contents ? model->GetIndexOfWebContents(contents) : -1;
    if (at < 0) {
      continue;
    }
    for (const auto& [mark, value] : extra) {
      MarkValue(at, mark.c_str(), value);
    }
    by_id[row->id] = model->GetTabAtIndex(at);
    ordered.push_back(model->GetTabAtIndex(at));
  }
  // In the order of the list, after the holder; a row on its way out comes
  // after them.
  for (size_t k = 0; k < ordered.size(); ++k) {
    std::vector<int> places;
    for (int i : TabsOfFolder(model, *group)) {
      if (!arcla::TabData::IsHolder(model->GetWebContentsAt(i))) {
        places.push_back(i);
      }
    }
    const int now = model->GetIndexOfTab(ordered[k]);
    if (k < places.size() && now >= 0 && now != places[k]) {
      model->MoveWebContentsAt(now, places[k], /*select_after_move=*/false,
                               group);
    }
  }
  SendPinnedRows();
}

void ArclaPageHandler::GithubCloseRow(tabs::TabInterface* tab) {
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = model->GetIndexOfTab(tab);
  if (index < 0) {
    return;
  }
  // Its mark goes first: the folder closes it, not the person (whose close
  // keeps a row away until its pull request changes).
  gh_gone_.erase(tab->GetHandle().raw_value());
  arcla::TabData::Set(tab->GetContents(), arcla::kGithubKey, "");
  model->CloseWebContentsAt(index, TabCloseTypes::CLOSE_NONE);
}

void ArclaPageHandler::GithubDropGone() {
  TabStripModel* model = browser_->GetTabStripModel();
  std::vector<tabs::TabInterface*> leaving;
  for (int i = 0; i < model->count(); ++i) {
    tabs::TabInterface* tab = model->GetTabAtIndex(i);
    if (i != model->active_index() &&
        gh_gone_.contains(tab->GetHandle().raw_value())) {
      leaving.push_back(tab);
    }
  }
  for (tabs::TabInterface* tab : leaving) {
    GithubCloseRow(tab);
  }
}

void ArclaPageHandler::GithubTabsChanged(
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  TabStripModel* model = browser_->GetTabStripModel();
  if (change.type() == TabStripModelChange::kRemoved && !model->closing_all()) {
    for (const TabStripModelChange::RemovedTab& removed :
         change.GetRemove()->contents) {
      if (!removed.contents ||
          removed.tab_detach_reason != tabs::TabInterface::DetachReason::kDelete) {
        continue;
      }
      // A row closed by hand stays away until its pull request changes
      // again. (One the folder closes has lost its mark by now.)
      const std::string id =
          arcla::TabData::Get(removed.contents, arcla::kGithubKey);
      const std::string key =
          arcla::TabData::Get(removed.contents, arcla::kGithubFolderKey);
      if (!id.empty() && !key.empty() && !gh_deleting_.contains(key)) {
        page_->GithubRowClosed(key, id);
      }
    }
  }
  // A merged or closed pull request stayed while it was on screen.
  if (selection.active_tab_changed() && !gh_gone_.empty()) {
    base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
        FROM_HERE, base::BindOnce(&ArclaPageHandler::GithubDropGone,
                                  weak_factory_.GetWeakPtr()));
  }
}

bool ArclaPageHandler::GithubTidy() {
  TabStripModel* model = browser_->GetTabStripModel();
  if (!model->group_model()) {
    return false;
  }
  bool changed = false;
  // A row taken out of its folder is an ordinary tab from then on (and the
  // folder stops managing its pull request while that tab is open).
  std::vector<std::pair<tabs::TabInterface*, tab_groups::TabGroupId>> foreign;
  for (int i = 0; i < model->count(); ++i) {
    content::WebContents* contents = model->GetWebContentsAt(i);
    if (arcla::TabData::IsHolder(contents)) {
      continue;
    }
    const std::optional<tab_groups::TabGroupId> group =
        model->GetTabGroupForTab(i);
    const std::string in = group ? GithubKeyOf(*group) : std::string();
    const std::string id = arcla::TabData::Get(contents, arcla::kGithubKey);
    const std::string key =
        arcla::TabData::Get(contents, arcla::kGithubFolderKey);
    if (!id.empty() && in != key) {
      gh_gone_.erase(model->GetTabAtIndex(i)->GetHandle().raw_value());
      MarkValue(i, arcla::kGithubKey, "");
      MarkValue(i, arcla::kGithubFolderKey, "");
      MarkValue(i, arcla::kGithubWasKey, id);
      changed = true;
    }
    // Nothing goes into a GitHub folder but its own rows. (A pull request's
    // tab it had before it was one waits for its first list: GithubSetRows.)
    if (!in.empty() && id.empty() && gh_adopting_.contains(in) &&
        !ItemOfTab(contents, GithubBase()).empty()) {
      continue;
    }
    if (!in.empty() && (id.empty() || in != key)) {
      foreign.emplace_back(model->GetTabAtIndex(i), *group);
    }
  }
  for (const auto& [tab, group] : foreign) {
    PutUnderFolder(tab, group);
    changed = true;
  }
  return changed;
}

void ArclaPageHandler::PutUnderFolder(tabs::TabInterface* tab,
                                      const tab_groups::TabGroupId& group) {
  TabStripModel* model = browser_->GetTabStripModel();
  int index = model->GetIndexOfTab(tab);
  if (index < 0 || !model->group_model()->ContainsTabGroup(group)) {
    return;
  }
  if (model->GetTabGroupForTab(index).has_value()) {
    model->RemoveFromGroup({index});
    index = model->GetIndexOfTab(tab);
  }
  if (model->IsTabPinned(index)) {
    index = model->SetTabPinned(index, false);
  }
  // Right under the folder, outside: pinned, as it was let go above the
  // divider.
  MarkPinnedRow(index, true);
  int to = static_cast<int>(
      model->group_model()->GetTabGroup(group)->ListTabs().end());
  if (index < to) {
    --to;
  }
  to = std::clamp(to, model->IndexOfFirstNonPinnedTab(), model->count() - 1);
  if (to != index) {
    model->MoveWebContentsAt(index, to, /*select_after_move=*/false);
  }
}

bool ArclaPageHandler::IsGithubFolder(
    const tab_groups::TabGroupId& group) const {
  return !GithubKeyOf(group).empty();
}

void ArclaPageHandler::GithubSignIn(const std::string& key,
                                    const std::string& org) {
  if (!GithubGroup(key) || (!org.empty() && !IsGithubLogin(org))) {
    return;
  }
  // The site's sign-in page (or the organization's single sign-on) in a tab
  // of its own, under the divider.
  NavigateParams params(
      browser_,
      GithubBase().Resolve(org.empty() ? std::string("/login")
                                       : "/orgs/" + org + "/sso"),
      ui::PAGE_TRANSITION_AUTO_BOOKMARK);
  params.disposition = ui::mojom::WindowOpenDisposition::kNewForegroundTab;
  Navigate(&params);
}

void ArclaPageHandler::ShowGithubMenu(const std::string& key,
                                      int32_t x,
                                      int32_t y,
                                      arcla::mojom::GithubMenuPtr menu) {
  if (!GithubGroup(key) || !menu) {
    return;
  }
  if (menu->repos.size() > kMaxMenuRepos) {
    menu->repos.resize(kMaxMenuRepos);
  }
  github_menu_key_ = key;
  github_menu_ = std::move(menu);
  menu_tab_ = tabs::TabHandle();
  menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  if (github_menu_->pulls) {
    menu_model_->AddCheckItem(kGhAssigned, u"Assigned to me");
    menu_model_->AddCheckItem(kGhReview, u"My review requests");
    menu_model_->AddCheckItem(kGhCreated, u"Created by me");
    menu_model_->AddCheckItem(kGhDrafts, u"Include drafts");
    menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  }
  github_repos_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  for (size_t i = 0; i < github_menu_->repos.size(); ++i) {
    github_repos_model_->AddCheckItem(
        kGhRepo + static_cast<int>(i),
        base::UTF8ToUTF16(github_menu_->repos[i]));
  }
  if (github_menu_->repos.empty()) {
    github_repos_model_->AddItem(kGhNoRepos, u"None yet");
    github_repos_model_->SetEnabledAt(0, false);
  }
  menu_model_->AddSubMenu(kGhRepos, u"Repositories",
                          github_repos_model_.get());
  github_every_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  for (int minutes : kIntervals) {
    github_every_model_->AddRadioItem(
        kGhEvery + minutes, base::NumberToString16(minutes) + u" minutes", 1);
  }
  menu_model_->AddSubMenu(
      kGhEveryMenu,
      u"Refresh every " + base::NumberToString16(github_menu_->interval) +
          u" minutes",
      github_every_model_.get());
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kGhRefresh, u"Refresh now");
  menu_model_->AddItem(kGhLast,
                       base::UTF8ToUTF16(github_menu_->last.substr(0, 200)));
  menu_model_->SetEnabledAt(menu_model_->GetItemCount() - 1, false);
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddItem(kGhRename, u"Rename");
  menu_model_->AddItem(kGhDelete, u"Delete folder");
  github_menu_open_ = true;
  RunMenu(x, y);
}

void ArclaPageHandler::MenuClosed(ui::SimpleMenuModel* source) {
  // The folder's row is lit while its menu is open.
  if (github_menu_open_ && source == menu_model_.get()) {
    github_menu_open_ = false;
    page_->GithubMenuChose(github_menu_key_, "closed", std::string());
  }
}

bool ArclaPageHandler::IsGithubCommand(int command_id) const {
  return command_id >= kGhFirst && command_id < kGhEnd;
}

bool ArclaPageHandler::GithubChecked(int command_id) const {
  if (!github_menu_) {
    return false;
  }
  switch (command_id) {
    case kGhAssigned:
      return github_menu_->assigned;
    case kGhReview:
      return github_menu_->review;
    case kGhCreated:
      return github_menu_->created;
    case kGhDrafts:
      return github_menu_->drafts;
  }
  if (command_id >= kGhRepo) {
    const size_t repo = static_cast<size_t>(command_id - kGhRepo);
    return repo < github_menu_->repos.size() &&
           !std::ranges::contains(github_menu_->hidden,
                                  github_menu_->repos[repo]);
  }
  if (command_id > kGhEvery) {
    return command_id - kGhEvery == github_menu_->interval;
  }
  return false;
}

void ArclaPageHandler::GithubCommand(int command_id) {
  const std::string key = github_menu_key_;
  const std::optional<tab_groups::TabGroupId> group = GithubGroup(key);
  if (!group || !github_menu_) {
    return;
  }
  TabStripModel* model = browser_->GetTabStripModel();
  switch (command_id) {
    case kGhAssigned:
      page_->GithubMenuChose(key, "assigned", std::string());
      return;
    case kGhReview:
      page_->GithubMenuChose(key, "review", std::string());
      return;
    case kGhCreated:
      page_->GithubMenuChose(key, "created", std::string());
      return;
    case kGhDrafts:
      page_->GithubMenuChose(key, "drafts", std::string());
      return;
    case kGhRefresh:
      page_->GithubMenuChose(key, "refresh", std::string());
      return;
    case kGhRename:
      for (int i : TabsOfFolder(model, *group)) {
        if (arcla::TabData::IsHolder(model->GetWebContentsAt(i))) {
          const std::string holder = IdOf(model->GetTabAtIndex(i));
          SetFolderOpen(holder, true);
          page_->EditFolderName(holder);
        }
      }
      return;
    case kGhDelete: {
      // The folder and everything in it; its state goes too.
      gh_deleting_.insert(key);
      GithubForget(key);
      page_->GithubMenuChose(key, "deleted", std::string());
      std::vector<tabs::TabInterface*> tabs;
      for (int i : TabsOfFolder(model, *group)) {
        tabs.push_back(model->GetTabAtIndex(i));
      }
      for (tabs::TabInterface* each : tabs) {
        const int index = model->GetIndexOfTab(each);
        if (index >= 0) {
          model->CloseWebContentsAt(index, TabCloseTypes::CLOSE_USER_GESTURE);
        }
      }
      SendPinnedRows();
      return;
    }
  }
  if (command_id >= kGhRepo) {
    const size_t repo = static_cast<size_t>(command_id - kGhRepo);
    if (repo < github_menu_->repos.size()) {
      page_->GithubMenuChose(key, "repo", github_menu_->repos[repo]);
    }
    return;
  }
  if (command_id > kGhEvery &&
      std::ranges::contains(kIntervals, command_id - kGhEvery)) {
    page_->GithubMenuChose(key, "every",
                           base::NumberToString(command_id - kGhEvery));
  }
}
