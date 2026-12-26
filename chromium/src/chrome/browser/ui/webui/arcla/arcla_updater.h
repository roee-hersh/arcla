// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_UPDATER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_UPDATER_H_

#include <memory>
#include <optional>
#include <string>

#include "base/callback_list.h"
#include "base/files/file_path.h"
#include "base/functional/callback.h"
#include "base/memory/weak_ptr.h"
#include "base/no_destructor.h"

namespace network {
class SimpleURLLoader;
}

// Arcla updating itself, as Arc does (docs/updates.md, "What people see"):
// when the feed offers a newer version, its disk image is downloaded in the
// background and checked against the release's SHA256SUMS-mac.txt, and the
// app in it (Arcla's bundle id, a valid signature) is set aside. The card then
// offers to relaunch; otherwise the new app takes the old one's place when
// Arcla quits. Only on a Mac, and only for an app this user can replace: one
// run from a disk image, or from a folder it cannot write to, keeps the card
// that opens the release's page.
class ArclaUpdater {
 public:
  enum class State {
    kUnsupported,  // This app cannot replace itself.
    kIdle,
    kDownloading,
    kReady,   // The new app is set aside.
    kFailed,  // The last try did not work (the card opens the page).
  };

  static ArclaUpdater* Get();

  ArclaUpdater(const ArclaUpdater&) = delete;
  ArclaUpdater& operator=(const ArclaUpdater&) = delete;

  State state() const { return state_; }
  // The version being got, or set aside.
  const std::string& version() const { return version_; }
  static const char* StateName(State state);

  // Gets `version` (X.Y.Z, newer than the one running) unless it is already
  // being got or set aside, or this app cannot update itself.
  void Fetch(const std::string& version);
  // Quits Arcla; the new app takes its place and opens.
  void Relaunch();

  base::CallbackListSubscription AddObserver(base::RepeatingClosure callback);

 private:
  friend class base::NoDestructor<ArclaUpdater>;
  ArclaUpdater();
  ~ArclaUpdater();

  void SetState(State state);
  void OnSums(std::optional<std::string> body);
  void OnImage(base::FilePath path);
  void OnSetAside(std::optional<base::FilePath> app);
  void OnAppTerminating();

  State state_ = State::kIdle;
  std::string version_;
  std::string expected_sha256_;
  base::FilePath target_;  // The app to replace.
  base::FilePath work_;    // Where the image goes, and the new app.
  base::FilePath staged_;
  bool relaunch_ = false;
  bool installer_started_ = false;
  std::unique_ptr<network::SimpleURLLoader> loader_;
  base::RepeatingClosureList observers_;
  base::CallbackListSubscription closing_;
  base::CallbackListSubscription terminating_;
  base::WeakPtrFactory<ArclaUpdater> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_UPDATER_H_
