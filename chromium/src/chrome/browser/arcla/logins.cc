// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/logins.h"

#include <set>

#include "base/functional/callback_helpers.h"
#include "base/strings/strcat.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/rand_util.h"
#include "base/files/file_path.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/links.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/common/pref_names.h"
#include "components/prefs/pref_service.h"
#include "content/public/browser/browser_context.h"
#include "content/public/browser/site_instance.h"
#include "content/public/browser/storage_partition.h"
#include "content/public/browser/web_contents.h"
#include "third_party/blink/public/common/storage_key/storage_key.h"
#include "url/gurl.h"

namespace arcla {

namespace {

// A set's partition domain is this and its id: Arcla's own, no extension's
// or app's. (A domain each, not one domain with a partition each: the
// browser's sweep of storage nothing names deletes whole domains.)
constexpr char kDomainPrefix[] = "arcla-logins-";

}  // namespace

std::string NewLoginsId() {
  return "l" + base::HexEncode(base::RandBytesAsVector(8));
}

content::StoragePartitionConfig LoginsConfig(content::BrowserContext* context,
                                             std::string_view id) {
  return content::StoragePartitionConfig::Create(
      context, base::StrCat({kDomainPrefix, id}), /*partition_name=*/"",
      context->IsOffTheRecord());
}

scoped_refptr<content::SiteInstance> LoginsSiteInstance(
    content::BrowserContext* context,
    std::string_view id,
    const GURL& url) {
  if (id.empty() || context->IsOffTheRecord()) {
    return nullptr;
  }
  return content::SiteInstance::CreateForFixedStoragePartition(
      context, url, LoginsConfig(context, id));
}

content::StoragePartition* LoginsPartition(content::BrowserContext* context,
                                           std::string_view id) {
  return id.empty() || context->IsOffTheRecord()
             ? context->GetDefaultStoragePartition()
             : context->GetStoragePartition(LoginsConfig(context, id));
}

std::string LoginsOf(content::WebContents* contents) {
  return LoginsOfInstance(contents->GetSiteInstance());
}

std::string LoginsOfInstance(content::SiteInstance* instance) {
  if (!instance) {
    return std::string();
  }
  const content::StoragePartitionConfig& config =
      instance->GetBrowserContext()->GetStoragePartition(instance)->GetConfig();
  return base::StartsWith(config.partition_domain(), kDomainPrefix)
             ? config.partition_domain().substr(std::size(kDomainPrefix) - 1)
             : std::string();
}

std::string RestoredLogins(
    Profile* profile,
    const std::map<std::string, std::string>& extra_data) {
  if (profile->IsOffTheRecord()) {
    return std::string();
  }
  const std::vector<Space> spaces = LoadSpaces(profile->GetPrefs());
  if (const auto saved = extra_data.find(kLoginsKey);
      saved != extra_data.end()) {
    if (saved->second == kOwnLoginsValue) {
      return std::string();
    }
    // (Not a set deleted since, with its Profile.)
    if (ProfileOf(LoadProfiles(profile->GetPrefs()), saved->second)) {
      return saved->second;
    }
    for (const Space& space : spaces) {
      if (space.logins == saved->second || space.own == saved->second) {
        return saved->second;
      }
    }
  }
  if (const auto in = extra_data.find(kSpaceKey); in != extra_data.end()) {
    for (const Space& space : spaces) {
      if (space.id == in->second) {
        return space.logins;
      }
    }
  }
  return std::string();
}

std::string SpaceLogins(Profile* profile, std::string_view space_id) {
  if (profile->IsOffTheRecord()) {
    return std::string();
  }
  for (const Space& space : LoadSpaces(profile->GetPrefs())) {
    if (space.id == space_id) {
      return space.logins;
    }
  }
  return std::string();
}

std::string WindowLogins(Profile* profile, int window_id) {
  if (profile->IsOffTheRecord()) {
    return std::string();
  }
  std::string space = ActiveSpace(window_id);
  if (space.empty()) {
    space = profile->GetPrefs()->GetString(kActiveSpacePref);
  }
  const std::vector<Space> spaces = LoadSpaces(profile->GetPrefs());
  for (const Space& sp : spaces) {
    if (sp.id == space) {
      return sp.logins;
    }
  }
  // (A window starts on the first space when the one it was on is gone.)
  return spaces.empty() ? std::string() : spaces[0].logins;
}

bool IsLittleWindow(int window_id) {
  return IsLittle(window_id);
}

std::vector<base::FilePath> LoginsPathsInUse(Profile* profile) {
  std::vector<base::FilePath> paths;
  if (profile->IsOffTheRecord()) {
    return paths;
  }
  std::set<std::string> ids;
  for (const SpaceProfile& each : LoadProfiles(profile->GetPrefs())) {
    ids.insert(each.id);
  }
  for (const Space& space : LoadSpaces(profile->GetPrefs())) {
    ids.insert(space.logins);
    ids.insert(space.own);
  }
  for (const std::string& id : ids) {
    if (!id.empty()) {
      paths.push_back(LoginsPartition(profile, id)->GetPath());
    }
  }
  return paths;
}

void DeleteLogins(Profile* profile, std::string_view id) {
  if (id.empty() || profile->IsOffTheRecord()) {
    return;
  }
  // Its cookies and site storage now; its folder by the browser's own sweep
  // of storage nothing names any more, at the next start (which keeps the
  // sets the spaces have: LoginsPathsInUse).
  LoginsPartition(profile, id)->ClearData(
      content::StoragePartition::REMOVE_DATA_MASK_ALL, blink::StorageKey(),
      base::Time(), base::Time::Max(), base::DoNothing());
  profile->GetPrefs()->SetBoolean(
      prefs::kShouldGarbageCollectStoragePartitions, true);
}

}  // namespace arcla
