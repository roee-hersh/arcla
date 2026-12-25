// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_downloads.h"

#include <algorithm>
#include <utility>

#include "base/command_line.h"
#include "base/files/file_util.h"
#include "base/functional/bind.h"
#include "base/task/thread_pool.h"
#include "base/time/time.h"
#include "chrome/browser/browser_process.h"
#include "chrome/browser/download/download_core_service.h"
#include "chrome/browser/download/download_core_service_factory.h"
#include "chrome/browser/download/download_item_model.h"
#include "chrome/browser/download/drag_download_item.h"
#include "chrome/browser/icon_manager.h"
#include "chrome/browser/platform_util.h"
#include "chrome/browser/profiles/profile.h"
#include "components/download/public/common/download_item.h"
#include "content/public/browser/download_manager.h"
#include "ui/display/display.h"
#include "ui/display/screen.h"
#include "url/gurl.h"

namespace {

// How many rows the list has, newest first.
constexpr size_t kMost = 100;
// While downloads come in, the rows are sent at most this often.
constexpr base::TimeDelta kSoon = base::Milliseconds(300);

// Shown in the list: what chrome://downloads shows (DownloadsListTracker::
// ShouldShow): not the browser's own (an update, a test's), one with a name
// and a place, and none Chromium keeps out of its lists (one blocked
// outright, one the person was asked about and did not keep).
bool Listed(const download::DownloadItem* item) {
  return !item->IsTransient() && !item->IsTemporary() &&
         !item->GetFileNameToReportUser().empty() &&
         !item->GetTargetFilePath().empty() && !item->GetURL().is_empty() &&
         DownloadItemModel(const_cast<download::DownloadItem*>(item))
             .ShouldShowInUi();
}

// Held by Chromium until the person keeps or discards it (a dangerous or an
// insecure file): decided on chrome://downloads, Chromium's own page.
bool Held(const download::DownloadItem* item) {
  return item->GetState() == download::DownloadItem::IN_PROGRESS &&
         (item->IsDangerous() || item->IsInsecure());
}

std::string StateOf(const download::DownloadItem* item) {
  if (Held(item)) {
    return "blocked";
  }
  switch (item->GetState()) {
    case download::DownloadItem::IN_PROGRESS:
      return item->IsPaused() ? "paused" : "in_progress";
    case download::DownloadItem::COMPLETE:
      return "complete";
    case download::DownloadItem::CANCELLED:
      return "cancelled";
    case download::DownloadItem::INTERRUPTED:
      return item->IsPaused() ? "paused" : "failed";
    case download::DownloadItem::MAX_DOWNLOAD_STATE:
      break;
  }
  return "failed";
}

// The site it came from: the page's, for a file made by the page.
std::string SiteOf(const download::DownloadItem* item) {
  const GURL& url = item->GetURL();
  if (url.SchemeIsHTTPOrHTTPS() && url.has_host()) {
    return std::string(url.host());
  }
  const GURL& tab = item->GetTabUrl();
  return tab.SchemeIsHTTPOrHTTPS() && tab.has_host() ? std::string(tab.host())
                                                     : std::string();
}

}  // namespace

ArclaDownloads::ArclaDownloads(Profile* profile, Send send)
    : profile_(profile), send_(std::move(send)) {
  // The downloads of earlier days are read when something shows them (as
  // Chromium's download bubble does: the list takes its place).
  if (DownloadCoreService* service =
          DownloadCoreServiceFactory::GetForBrowserContext(profile)) {
    service->InitializeHistory(
        DownloadCoreService::DownloadHistoryLoadTrigger::kDownloadBubble);
  }
  notifier_ = std::make_unique<download::AllDownloadItemNotifier>(
      profile->GetDownloadManager(), this);
  // (A manager already started tells so in the notifier's constructor,
  // before `notifier_` is set: that comes to OnManagerInitialized.)
  SendNow();
}

void ArclaDownloads::CheckFiles() {
  CheckFiles(notifier_->GetManager());
}

void ArclaDownloads::CheckFiles(content::DownloadManager* manager) {
  // A file gone from where it was is marked so (OnDownloadUpdated), as
  // chrome://downloads has it found.
  if (manager && manager->IsManagerInitialized()) {
    manager->CheckForHistoryFilesRemoval();
  }
}

ArclaDownloads::~ArclaDownloads() = default;

void ArclaDownloads::OnManagerInitialized(content::DownloadManager* manager) {
  // The downloads of earlier days are read. (Also for a manager that had
  // started before this list: then it comes from the notifier's constructor,
  // before `notifier_` is set, so `manager` is used, not `notifier_`.)
  CheckFiles(manager);
  SendSoon();
}

void ArclaDownloads::OnDownloadCreated(content::DownloadManager* manager,
                                       download::DownloadItem* item) {
  // A new one shows at once; those of earlier days, read one by one as the
  // list starts, go together.
  if (!manager->IsManagerInitialized()) {
    SendSoon();
    return;
  }
  soon_.Stop();
  SendNow();
}

void ArclaDownloads::OnDownloadUpdated(content::DownloadManager* manager,
                                       download::DownloadItem* item) {
  SendSoon();
}

void ArclaDownloads::OnDownloadRemoved(content::DownloadManager* manager,
                                       download::DownloadItem* item) {
  SendSoon();
}

void ArclaDownloads::SendSoon() {
  if (!soon_.IsRunning()) {
    soon_.Start(FROM_HERE, kSoon,
                base::BindOnce(&ArclaDownloads::SendNow,
                               base::Unretained(this)));
  }
}

void ArclaDownloads::SendNow() {
  content::DownloadManager* manager = notifier_->GetManager();
  std::vector<raw_ptr<download::DownloadItem, VectorExperimental>> items;
  if (manager) {
    manager->GetAllDownloads(&items);
  }
  std::erase_if(items, [](const auto& item) { return !Listed(item); });
  std::ranges::stable_sort(items, [](const auto& a, const auto& b) {
    return a->GetStartTime() > b->GetStartTime();
  });
  if (items.size() > kMost) {
    items.resize(kMost);
  }
  std::vector<arcla::mojom::DownloadRowPtr> rows;
  for (download::DownloadItem* item : items) {
    const bool complete =
        item->GetState() == download::DownloadItem::COMPLETE;
    rows.push_back(arcla::mojom::DownloadRow::New(
        item->GetId(), item->GetFileNameToReportUser().AsUTF8Unsafe(),
        SiteOf(item), item->GetTargetFilePath().AsUTF8Unsafe(),
        StateOf(item), item->GetReceivedBytes(),
        std::max<int64_t>(item->GetTotalBytes(), 0),
        std::max<int64_t>(item->CurrentSpeed(), 0),
        item->GetStartTime().InMillisecondsFSinceUnixEpoch(),
        complete && !item->GetFileExternallyRemoved(),
        item->GetOpenWhenComplete()));
  }
  send_.Run(std::move(rows));
}

download::DownloadItem* ArclaDownloads::Find(uint32_t id) {
  content::DownloadManager* manager = notifier_->GetManager();
  download::DownloadItem* item = manager ? manager->GetDownload(id) : nullptr;
  return item && Listed(item) ? item : nullptr;
}

bool ArclaDownloads::Open(uint32_t id) {
  download::DownloadItem* item = Find(id);
  if (!item) {
    return false;
  }
  if (Held(item)) {
    return true;
  }
  if (item->GetState() == download::DownloadItem::IN_PROGRESS) {
    // As in Arc: it opens when it is done.
    item->SetOpenWhenComplete(!item->GetOpenWhenComplete());
    SendNow();
    return false;
  }
  if (item->GetState() == download::DownloadItem::COMPLETE &&
      !item->GetFileExternallyRemoved()) {
    item->OpenDownload();
  }
  return false;
}

void ArclaDownloads::Show(uint32_t id) {
  download::DownloadItem* item = Find(id);
  if (item && item->GetState() == download::DownloadItem::COMPLETE &&
      !item->GetFileExternallyRemoved()) {
    platform_util::ShowItemInFolder(profile_, item->GetTargetFilePath());
  }
}

void ArclaDownloads::Drag(uint32_t id, gfx::NativeView view) {
  download::DownloadItem* item = Find(id);
  if (!item || !view ||
      item->GetState() != download::DownloadItem::COMPLETE ||
      item->GetFileExternallyRemoved()) {
    return;
  }
  const base::CommandLine* command_line =
      base::CommandLine::ForCurrentProcess();
  if (command_line->HasSwitch(arcla::kTestDragSwitch)) {
    base::ThreadPool::PostTask(
        FROM_HERE, {base::MayBlock()},
        base::BindOnce(
            [](const base::FilePath& file, const std::string& path) {
              base::WriteFile(file, path);
            },
            command_line->GetSwitchValuePath(arcla::kTestDragSwitch),
            item->GetTargetFilePath().AsUTF8Unsafe()));
    return;
  }
  // The file's own icon under the pointer, as the sidebar shows it (it is
  // loaded by then: the row's picture came from the same icon cache).
  const float scale = display::Screen::Get()
                          ->GetDisplayNearestView(view)
                          .device_scale_factor();
  const gfx::Image* icon = g_browser_process->icon_manager()->LookupIconFromFilepath(
      item->GetTargetFilePath(), IconLoader::NORMAL, scale);
  // (Returns when the drag is over.)
  DragDownloadItem(item, icon, view);
}
