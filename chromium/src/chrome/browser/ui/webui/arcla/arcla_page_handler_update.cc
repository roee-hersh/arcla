// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// The update card's side in the browser (chromium/README.md, "Updates"):
// reading the feed of Arcla's releases when it is time, keeping what it
// offered for every window, and opening the release's page.

#include <memory>
#include <optional>
#include <string>
#include <utility>

#include "base/command_line.h"
#include "base/functional/bind.h"
#include "base/time/time.h"
#include "base/version_info/version_info.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/version.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser.h"
#include "chrome/browser/ui/navigator/browser_navigator.h"
#include "chrome/browser/ui/navigator/browser_navigator_params.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"

#include "chrome/browser/ui/webui/arcla/arcla_updater.h"
#include "components/prefs/pref_service.h"
#include "content/public/browser/storage_partition.h"
#include "net/base/load_flags.h"
#include "net/traffic_annotation/network_traffic_annotation.h"
#include "build/build_config.h"
#include "services/network/public/cpp/resource_request.h"
#include "services/network/public/cpp/simple_url_loader.h"
#include "services/network/public/mojom/url_response_head.mojom.h"
#include "third_party/re2/src/re2/re2.h"
#include "ui/base/page_transition_types.h"
#include "ui/base/window_open_disposition.h"
#include "url/gurl.h"

namespace {

constexpr char kFeed[] =
    "https://github.com/roee-hersh/arcla/releases/latest/download/"
#if BUILDFLAG(IS_MAC)
    "update-chromium-mac.xml";
#else
    "update-chromium-win64.xml";
#endif
// The only pages the card opens: one of Arcla's releases.
constexpr char kReleasePage[] =
    R"(https://github\.com/roee-hersh/arcla/releases/tag/arcla-\d+\.\d+\.\d+)";
constexpr size_t kMaxFeed = 65536;
// A read every hour; a tick that comes a few minutes early still reads.
constexpr base::TimeDelta kEvery = base::Minutes(55);

constexpr net::NetworkTrafficAnnotationTag kTraffic =
    net::DefineNetworkTrafficAnnotation("arcla_update_feed", R"(
      semantics {
        sender: "Arcla update card"
        description:
          "Arcla reads a small file beside its latest release on GitHub "
          "that says which version that is, and shows a card in the "
          "sidebar when it is newer than the one running."
        trigger: "Shortly after each start, then about every hour."
        data: "Nothing: a plain request for a public file, without cookies."
        destination: WEBSITE
        internal {
          contacts { email: "noreply@arcla.invalid" }
        }
        user_data {
          type: NONE
        }
        last_reviewed: "2026-12-13"
      }
      policy {
        cookies_allowed: NO
        setting: "There is no setting."
        policy_exception_justification: "Not implemented."
      })");

// This run's start, near enough: when its first window asked.
base::Time RunStarted() {
  static const base::Time started = base::Time::Now();
  return started;
}

// A window is reading the feed now (the first to get there reads for all).
bool g_reading = false;

// A test's feed (http only to this computer), or Arcla's.
GURL Feed() {
  const GURL test(base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(
      arcla::kUpdateFeedSwitch));
  if (test.is_valid() &&
      (test.SchemeIs("https") ||
       (test.SchemeIs("http") &&
        (test.host() == "127.0.0.1" || test.host() == "localhost")))) {
    return test;
  }
  return GURL(kFeed);
}


}  // namespace

void ArclaPageHandler::UpdateState(UpdateStateCallback callback) {
  RunStarted();
  Profile* profile = browser_->GetProfile();
  std::move(callback).Run(
      arcla::kArclaVersion, arcla::ChromiumVersion(),
      profile->IsOffTheRecord()
          ? std::string()
          : profile->GetPrefs()->GetString(arcla::kUpdateOfferPref),
      base::CommandLine::ForCurrentProcess()->HasSwitch(
          arcla::kUpdateFeedSwitch));
}

void ArclaPageHandler::UpdateCheck(UpdateCheckCallback callback) {
  Profile* profile = browser_->GetProfile();
  const base::Time now = base::Time::Now();
  const base::Time last =
      profile->GetPrefs()->GetTime(arcla::kUpdateCheckedPref);
  // Once after each start, then about every hour, whichever window gets
  // there first. A private window leaves the reading to the others.
  const bool recent =
      last <= now && last >= RunStarted() && now - last < kEvery;
  if (profile->IsOffTheRecord() || recent || g_reading || update_loader_) {
    std::move(callback).Run(std::string());
    return;
  }
  g_reading = true;
  auto request = std::make_unique<network::ResourceRequest>();
  request->url = Feed();
  request->method = "GET";
  request->credentials_mode = network::mojom::CredentialsMode::kOmit;
  request->load_flags = net::LOAD_BYPASS_CACHE | net::LOAD_DISABLE_CACHE;
  update_loader_ = network::SimpleURLLoader::Create(std::move(request),
                                                    kTraffic);
  update_loader_->SetTimeoutDuration(base::Seconds(30));
  update_loader_->DownloadToString(
      profile->GetDefaultStoragePartition()
          ->GetURLLoaderFactoryForBrowserProcess()
          .get(),
      base::BindOnce(&ArclaPageHandler::OnUpdateFeed,
                     weak_factory_.GetWeakPtr(), std::move(callback)),
      kMaxFeed);
}

void ArclaPageHandler::OnUpdateFeed(UpdateCheckCallback callback,
                                    std::optional<std::string> body) {
  g_reading = false;
  update_loader_.reset();
  // A failed read is not counted as a read: the next tick tries again.
  if (!body || body->empty()) {
    std::move(callback).Run(std::string());
    return;
  }
  browser_->GetProfile()->GetPrefs()->SetTime(arcla::kUpdateCheckedPref,
                                              base::Time::Now());
  std::move(callback).Run(std::move(*body));
}

void ArclaPageHandler::UpdateOffer(const std::string& offer) {
  Profile* profile = browser_->GetProfile();
  if (profile->IsOffTheRecord() || offer.size() > 2048) {
    return;
  }
  // Every window of the profile hears of it (SendUpdateOffer).
  profile->GetPrefs()->SetString(arcla::kUpdateOfferPref, offer);
}

void ArclaPageHandler::SendUpdateOffer() {
  page_->UpdateOfferChanged(
      browser_->GetProfile()->GetPrefs()->GetString(arcla::kUpdateOfferPref));
}

void ArclaPageHandler::UpdateOpen(const std::string& url) {
  if (!re2::RE2::FullMatch(url, kReleasePage)) {
    return;
  }
  NavigateParams params(browser_, GURL(url), ui::PAGE_TRANSITION_LINK);
  params.disposition = ui::mojom::WindowOpenDisposition::kNewForegroundTab;
  Navigate(&params);
}

void ArclaPageHandler::UpdaterState(UpdaterStateCallback callback) {
  ArclaUpdater* updater = ArclaUpdater::Get();
  std::move(callback).Run(ArclaUpdater::StateName(updater->state()),
                          updater->version());
}

void ArclaPageHandler::UpdateFetch(const std::string& version) {
  // A private window leaves it to the others, as with the feed.
  if (!browser_->GetProfile()->IsOffTheRecord()) {
    ArclaUpdater::Get()->Fetch(version);
  }
}

void ArclaPageHandler::UpdateRelaunch() {
  ArclaUpdater::Get()->Relaunch();
}

void ArclaPageHandler::SendUpdaterState() {
  ArclaUpdater* updater = ArclaUpdater::Get();
  page_->UpdaterChanged(ArclaUpdater::StateName(updater->state()),
                        updater->version());
}
