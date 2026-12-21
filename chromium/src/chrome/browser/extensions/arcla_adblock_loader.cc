// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/extensions/arcla_adblock_loader.h"

#include <utility>

#include "base/base_paths.h"
#include "base/command_line.h"
#include "base/files/file_util.h"
#include "base/functional/bind.h"
#include "base/json/json_reader.h"
#include "base/path_service.h"
#include "base/task/thread_pool.h"
#include "base/values.h"
#include "base/version.h"
#include "build/build_config.h"
#include "chrome/browser/arcla/adblock_constants.h"
#include "chrome/browser/extensions/external_provider_impl.h"
#include "chrome/browser/profiles/profile.h"
#include "components/prefs/pref_service.h"
#include "content/public/browser/browser_thread.h"
#include "extensions/browser/extension_registry.h"

#if BUILDFLAG(IS_MAC)
#include "base/apple/bundle_locations.h"
#endif

namespace arcla {

std::optional<BundledAdblock> ReadBundledAdblock() {
  const base::CommandLine* command_line =
      base::CommandLine::ForCurrentProcess();
  if (command_line->HasSwitch(kNoAdblockSwitch)) {
    return std::nullopt;
  }
  // (The tests name a folder of their own for an older and a newer one.)
  base::FilePath dir = command_line->GetSwitchValuePath(kAdblockDirSwitch);
  if (dir.empty()) {
#if BUILDFLAG(IS_MAC)
    dir = base::apple::FrameworkBundlePath().Append("Resources");
#else
    if (!base::PathService::Get(base::DIR_MODULE, &dir)) {
      return std::nullopt;
    }
#endif
    dir = dir.AppendASCII("arcla");
  }
  std::string text;
  if (!base::ReadFileToStringWithMaxSize(dir.AppendASCII("ublock.json"), &text,
                                         64 * 1024)) {
    return std::nullopt;
  }
  const std::optional<base::DictValue> note =
      base::JSONReader::ReadDict(text, base::JSON_PARSE_RFC);
  if (!note) {
    return std::nullopt;
  }
  const std::string* id = note->FindString("id");
  const std::string* version = note->FindString("version");
  const std::string* file = note->FindString("crx");
  // Only the one extension, by a plain file name in that folder.
  if (!id || *id != kAdblockId || !version ||
      !base::Version(*version).IsValid() || !file) {
    return std::nullopt;
  }
  const base::FilePath name = base::FilePath::FromUTF8Unsafe(*file);
  if (name.empty() || name != name.BaseName() || name.ReferencesParent()) {
    return std::nullopt;
  }
  const base::FilePath crx = dir.Append(name);
  if (!base::PathExists(crx)) {
    return std::nullopt;
  }
  return BundledAdblock{*version, crx};
}

AdblockLoader::AdblockLoader(Profile* profile) : profile_(profile) {}

AdblockLoader::~AdblockLoader() = default;

void AdblockLoader::StartLoading() {
  DCHECK_CURRENTLY_ON(content::BrowserThread::UI);
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce(&ReadBundledAdblock),
      base::BindOnce(&AdblockLoader::OnRead, this));
}

void AdblockLoader::OnRead(std::optional<BundledAdblock> bundled) {
  DCHECK_CURRENTLY_ON(content::BrowserThread::UI);
  base::DictValue found;
  if (bundled && has_owner()) {
    PrefService* prefs = profile_->GetPrefs();
    const bool installed =
        extensions::ExtensionRegistry::Get(profile_)->GetInstalledExtension(
            kAdblockId) != nullptr;
    // Once for a profile; after that only as a newer version of the one that
    // is still there (removed, it stays removed).
    if (installed || !prefs->GetBoolean(kAdblockInstalledPref)) {
      base::DictValue entry;
      entry.Set(extensions::ExternalProviderImpl::kExternalCrx,
                bundled->crx.AsUTF8Unsafe());
      entry.Set(extensions::ExternalProviderImpl::kExternalVersion,
                bundled->version);
      found.Set(kAdblockId, std::move(entry));
      prefs->SetBoolean(kAdblockInstalledPref, true);
    }
  }
  LoadFinished(std::move(found));
}

}  // namespace arcla
