// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_DOWNLOADS_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_DOWNLOADS_H_

#include <memory>
#include <vector>

#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "base/timer/timer.h"
#include "chrome/browser/ui/webui/arcla/arcla.mojom.h"
#include "components/download/content/public/all_download_item_notifier.h"
#include "ui/gfx/native_ui_types.h"

class Profile;

namespace arcla {
// For the tests: a drag out writes the file's path to this file instead of
// starting the system's drag (which would follow the real mouse).
inline constexpr char kTestDragSwitch[] = "arcla-test-drag";
}  // namespace arcla

namespace download {
class DownloadItem;
}  // namespace download

// The sidebar's Downloads: the profile's downloads as rows, sent as they
// change (at most every 300 ms while they come in), and what is done to one.
class ArclaDownloads : public download::AllDownloadItemNotifier::Observer {
 public:
  using Send =
      base::RepeatingCallback<void(std::vector<arcla::mojom::DownloadRowPtr>)>;

  ArclaDownloads(Profile* profile, Send send);
  ArclaDownloads(const ArclaDownloads&) = delete;
  ArclaDownloads& operator=(const ArclaDownloads&) = delete;
  ~ArclaDownloads() override;

  // True: it is held for the person to decide (chrome://downloads).
  bool Open(uint32_t id);
  // Looks again for files gone from where they were (the list is shown).
  void CheckFiles();
  void Show(uint32_t id);
  // Out of `view`'s window, from where the mouse is.
  void Drag(uint32_t id, gfx::NativeView view);

  // download::AllDownloadItemNotifier::Observer:
  void OnManagerInitialized(content::DownloadManager* manager) override;
  void OnDownloadCreated(content::DownloadManager* manager,
                         download::DownloadItem* item) override;
  void OnDownloadUpdated(content::DownloadManager* manager,
                         download::DownloadItem* item) override;
  void OnDownloadRemoved(content::DownloadManager* manager,
                         download::DownloadItem* item) override;

 private:
  void CheckFiles(content::DownloadManager* manager);
  void SendSoon();
  void SendNow();
  // One of the rows (not one the list leaves out); null when there is none.
  download::DownloadItem* Find(uint32_t id);

  raw_ptr<Profile> profile_;
  Send send_;
  std::unique_ptr<download::AllDownloadItemNotifier> notifier_;
  base::OneShotTimer soon_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_DOWNLOADS_H_
