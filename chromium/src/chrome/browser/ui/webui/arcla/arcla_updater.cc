// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_updater.h"

#include <unistd.h>

#include <utility>
#include <vector>

#include "base/command_line.h"
#include "base/files/file.h"
#include "base/files/file_util.h"
#include "base/logging.h"
#include "base/no_destructor.h"
#include "base/path_service.h"
#include "base/process/launch.h"
#include "base/process/process.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_split.h"
#include "base/strings/string_util.h"
#include "base/task/thread_pool.h"
#include "base/version.h"
#include "build/build_config.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/version.h"
#include "chrome/browser/browser_process.h"
#include "chrome/browser/lifetime/application_lifetime.h"
#include "chrome/browser/lifetime/application_lifetime_desktop.h"
#include "chrome/browser/lifetime/termination_notification.h"
#include "chrome/common/chrome_paths.h"
#include "crypto/hash.h"
#include "net/base/load_flags.h"
#include "net/traffic_annotation/network_traffic_annotation.h"
#include "services/network/public/cpp/resource_request.h"
#include "services/network/public/cpp/shared_url_loader_factory.h"
#include "services/network/public/cpp/simple_url_loader.h"
#include "third_party/re2/src/re2/re2.h"
#include "url/gurl.h"

#if BUILDFLAG(IS_MAC)
#include "base/apple/bundle_locations.h"
#endif

namespace {

constexpr char kBundleId[] = "app.arcla.chromium";
// A test's app (with a test's feed): never Arcla's own id, so the test's app
// cannot stand for Arcla anywhere in macOS.
constexpr char kTestBundleId[] = "app.arcla.test-update";
constexpr char kReleases[] =
    "https://github.com/roee-hersh/arcla/releases/download/arcla-";
constexpr char kSums[] = "SHA256SUMS-mac.txt";
constexpr size_t kMaxSums = 4096;
constexpr int64_t kMaxImage = 1024LL * 1024 * 1024;

constexpr net::NetworkTrafficAnnotationTag kTraffic =
    net::DefineNetworkTrafficAnnotation("arcla_update_download", R"(
      semantics {
        sender: "Arcla updater"
        description:
          "When the feed beside Arcla's latest release names a newer "
          "version, Arcla downloads that release's disk image and its "
          "SHA-256 list from GitHub, to put the new version in place when "
          "it quits or relaunches."
        trigger: "The feed offers a newer Arcla."
        data: "Nothing: plain requests for public files, without cookies."
        destination: WEBSITE
        internal {
          contacts { email: "noreply@arcla.invalid" }
        }
        user_data {
          type: NONE
        }
        last_reviewed: "2026-12-26"
      }
      policy {
        cookies_allowed: NO
        setting: "There is no setting."
        policy_exception_justification: "Not implemented."
      })");

// Where a release's files are: GitHub's, or beside a test's own feed.
GURL Base(const std::string& version) {
  const base::CommandLine& line = *base::CommandLine::ForCurrentProcess();
  if (line.HasSwitch(arcla::kUpdateFeedSwitch)) {
    const GURL feed(line.GetSwitchValueASCII(arcla::kUpdateFeedSwitch));
    return feed.is_valid() ? feed.Resolve(".") : GURL();
  }
  return GURL(kReleases + version + "/");
}

std::string ImageName(const std::string& version) {
  return "Arcla-" + version + "-mac-arm64.dmg";
}

// The SHA-256 the list gives for `name` (lowercase hex), or empty.
std::string SumFor(const std::string& sums, const std::string& name) {
  for (std::string_view line : base::SplitStringPiece(
           sums, "\n", base::TRIM_WHITESPACE, base::SPLIT_WANT_NONEMPTY)) {
    std::vector<std::string_view> parts = base::SplitStringPiece(
        line, " \t", base::TRIM_WHITESPACE, base::SPLIT_WANT_NONEMPTY);
    if (parts.size() != 2) {
      continue;
    }
    std::string_view file = parts[1];
    if (base::StartsWith(file, "*")) {
      file.remove_prefix(1);
    }
    if (file == name && parts[0].size() == 64 &&
        re2::RE2::FullMatch(parts[0], "[0-9a-fA-F]{64}")) {
      return base::ToLowerASCII(parts[0]);
    }
  }
  return std::string();
}

// The app this run is, if this user can put another in its place: not on a
// disk image, not moved aside by macOS (App Translocation), in a folder it
// can write to. With a test's feed, only the folder the test names.
base::FilePath Target() {
#if BUILDFLAG(IS_MAC)
  const base::CommandLine& line = *base::CommandLine::ForCurrentProcess();
  base::FilePath app;
  if (line.HasSwitch(arcla::kUpdateFeedSwitch)) {
    app = line.GetSwitchValuePath(arcla::kUpdateTargetSwitch);
  } else {
    app = base::apple::OuterBundlePath();
  }
  const std::string path = app.value();
  if (app.empty() || !app.IsAbsolute() || app.Extension() != ".app" ||
      base::StartsWith(path, "/Volumes/") ||
      path.find("/AppTranslocation/") != std::string::npos ||
      access(app.DirName().value().c_str(), W_OK) != 0 ||
      access(path.c_str(), W_OK) != 0) {
    return base::FilePath();
  }
  return app;
#else
  return base::FilePath();
#endif
}

// Runs `argv` as it is (base::CommandLine would put "-force" and the like
// before the arguments); its output, or nothing when it failed.
std::optional<std::string> Run(const std::vector<std::string>& argv) {
  std::string output;
  if (!base::GetAppOutputAndError(argv, &output)) {
    LOG(WARNING) << "Arcla update: " << argv[0] << " " << argv[1]
                 << " failed: " << output;
    return std::nullopt;
  }
  return output;
}

std::string PlistValue(const base::FilePath& app, const std::string& key) {
  std::string value =
      Run({"/usr/bin/plutil", "-extract", key, "raw", "-o", "-",
           app.Append("Contents").Append("Info.plist").value()})
          .value_or(std::string());
  return std::string(base::TrimWhitespaceASCII(value, base::TRIM_ALL));
}

// (On the thread pool.) Checks the image, and copies the app in it to
// `work`/Arcla.app: the copy, or nothing when anything did not hold.
std::optional<base::FilePath> SetAside(base::FilePath image,
                                       std::string expected_sha256,
                                       std::string bundle_id,
                                       base::FilePath work) {
  base::File file(image, base::File::FLAG_OPEN | base::File::FLAG_READ);
  if (!file.IsValid()) {
    return std::nullopt;
  }
  crypto::hash::Hasher hasher(crypto::hash::kSha256);
  std::vector<uint8_t> buffer(1 << 20);
  while (true) {
    const std::optional<size_t> read = file.ReadAtCurrentPos(buffer);
    if (!read) {
      return std::nullopt;
    }
    if (*read == 0) {
      break;
    }
    hasher.Update(base::span(buffer).first(*read));
  }
  file.Close();
  std::array<uint8_t, crypto::hash::kSha256Size> digest;
  hasher.Finish(digest);
  if (base::ToLowerASCII(base::HexEncode(digest)) != expected_sha256) {
    base::DeleteFile(image);
    return std::nullopt;
  }

  const base::FilePath mount = work.Append("mount");
  const base::FilePath staged = work.Append("Arcla.app");
  base::DeletePathRecursively(staged);
  // A mount left by a run that stopped half way.
  Run({"/usr/bin/hdiutil", "detach", mount.value(), "-force"});
  if (!base::CreateDirectory(mount) ||
      !Run({"/usr/bin/hdiutil", "attach", "-nobrowse", "-noautoopen",
            "-readonly", "-mountpoint", mount.value(), image.value()})) {
    base::DeleteFile(image);
    return std::nullopt;
  }
  const base::FilePath app = mount.Append("Arcla.app");
  const bool ok =
      base::DirectoryExists(app) && PlistValue(app, "CFBundleIdentifier") ==
                                        bundle_id &&
      Run({"/usr/bin/codesign", "--verify", "--deep", "--strict",
           app.value()}) &&
      Run({"/usr/bin/ditto", "--noqtn", app.value(), staged.value()}) &&
      // Arcla marks every file it writes as from the internet (Info.plist,
      // LSFileQuarantineEnabled), and macOS would not open the new app. Its
      // image is the release's (the SHA-256 above), as Sparkle checks before
      // it does the same.
      Run({"/usr/bin/xattr", "-dr", "com.apple.quarantine", staged.value()});
  Run({"/usr/bin/hdiutil", "detach", mount.value(), "-force"});
  base::DeleteFile(image);
  if (!ok) {
    base::DeletePathRecursively(staged);
    return std::nullopt;
  }
  return staged;
}

// Waits for Arcla (`pid`) to end, puts `staged` where `target` was (the old
// app back if that fails), and opens it when `relaunch` is 1. The paths are
// arguments, never part of the script.
constexpr char kInstaller[] = R"(
pid=$1; target=$2; staged=$3; relaunch=$4
while kill -0 "$pid" 2>/dev/null; do sleep 0.5; done
[ -d "$staged/Contents" ] || exit 0
old="$target.arcla-old"
rm -rf "$old"
if mv "$target" "$old"; then
  if mv "$staged" "$target"; then rm -rf "$old"; else mv "$old" "$target"; fi
fi
[ "$relaunch" = 1 ] && /usr/bin/open "$target"
exit 0
)";

}  // namespace

// static
ArclaUpdater* ArclaUpdater::Get() {
  static base::NoDestructor<ArclaUpdater> updater;
  return updater.get();
}

ArclaUpdater::ArclaUpdater() {
  target_ = Target();
  base::FilePath user_data;
  if (target_.empty() ||
      !base::PathService::Get(chrome::DIR_USER_DATA, &user_data)) {
    state_ = State::kUnsupported;
    return;
  }
  work_ = user_data.Append("Arcla Update");
  // Whichever of a quit's steps comes first. A quit that is then cancelled
  // leaves the installer waiting for Arcla's next exit.
  closing_ = chrome::AddClosingAllBrowsersCallback(base::BindRepeating(
      [](base::WeakPtr<ArclaUpdater> updater, bool closing) {
        if (updater && closing) {
          updater->OnAppTerminating();
        }
      },
      weak_factory_.GetWeakPtr()));
  terminating_ = browser_shutdown::AddAppTerminatingCallback(base::BindOnce(
      &ArclaUpdater::OnAppTerminating, weak_factory_.GetWeakPtr()));
}

ArclaUpdater::~ArclaUpdater() = default;

// static
const char* ArclaUpdater::StateName(State state) {
  switch (state) {
    case State::kUnsupported:
      return "unsupported";
    case State::kIdle:
      return "idle";
    case State::kDownloading:
      return "downloading";
    case State::kReady:
      return "ready";
    case State::kFailed:
      return "failed";
  }
  return "unsupported";
}

base::CallbackListSubscription ArclaUpdater::AddObserver(
    base::RepeatingClosure callback) {
  return observers_.Add(std::move(callback));
}

void ArclaUpdater::SetState(State state) {
  state_ = state;
  observers_.Notify();
}

void ArclaUpdater::Fetch(const std::string& version) {
  if (state_ == State::kUnsupported || state_ == State::kDownloading ||
      installer_started_ ||
      (version == version_ &&
       (state_ == State::kReady || state_ == State::kFailed)) ||
      !re2::RE2::FullMatch(version, R"(\d+\.\d+\.\d+)")) {
    return;
  }
  const base::Version wanted(version);
  const base::Version running(arcla::kArclaVersion);
  if (!wanted.IsValid() || !running.IsValid() ||
      wanted.CompareTo(running) <= 0) {
    return;
  }
  const GURL base = Base(version);
  if (!base.is_valid()) {
    return;
  }
  version_ = version;
  staged_.clear();
  SetState(State::kDownloading);
  auto request = std::make_unique<network::ResourceRequest>();
  request->url = base.Resolve(kSums);
  request->credentials_mode = network::mojom::CredentialsMode::kOmit;
  request->load_flags = net::LOAD_BYPASS_CACHE | net::LOAD_DISABLE_CACHE;
  loader_ = network::SimpleURLLoader::Create(std::move(request), kTraffic);
  loader_->SetTimeoutDuration(base::Seconds(60));
  loader_->DownloadToString(
      g_browser_process->shared_url_loader_factory().get(),
      base::BindOnce(&ArclaUpdater::OnSums, weak_factory_.GetWeakPtr()),
      kMaxSums);
}

void ArclaUpdater::OnSums(std::optional<std::string> body) {
  loader_.reset();
  expected_sha256_ = body ? SumFor(*body, ImageName(version_)) : std::string();
  if (expected_sha256_.empty() || !base::CreateDirectory(work_)) {
    SetState(State::kFailed);
    return;
  }
  auto request = std::make_unique<network::ResourceRequest>();
  request->url = Base(version_).Resolve(ImageName(version_));
  request->credentials_mode = network::mojom::CredentialsMode::kOmit;
  request->load_flags = net::LOAD_BYPASS_CACHE | net::LOAD_DISABLE_CACHE;
  loader_ = network::SimpleURLLoader::Create(std::move(request), kTraffic);
  loader_->SetTimeoutDuration(base::Minutes(30));
  loader_->DownloadToFile(
      g_browser_process->shared_url_loader_factory().get(),
      base::BindOnce(&ArclaUpdater::OnImage, weak_factory_.GetWeakPtr()),
      work_.Append("Arcla.dmg"), kMaxImage);
}

void ArclaUpdater::OnImage(base::FilePath path) {
  const bool ok = !path.empty() && loader_ && loader_->NetError() == 0;
  loader_.reset();
  if (!ok) {
    SetState(State::kFailed);
    return;
  }
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE,
      {base::MayBlock(), base::TaskPriority::USER_VISIBLE,
       base::TaskShutdownBehavior::SKIP_ON_SHUTDOWN},
      base::BindOnce(&SetAside, path, expected_sha256_,
                     std::string(base::CommandLine::ForCurrentProcess()
                                         ->HasSwitch(arcla::kUpdateFeedSwitch)
                                     ? kTestBundleId
                                     : kBundleId),
                     work_),
      base::BindOnce(&ArclaUpdater::OnSetAside, weak_factory_.GetWeakPtr()));
}

void ArclaUpdater::OnSetAside(std::optional<base::FilePath> app) {
  if (!app) {
    SetState(State::kFailed);
    return;
  }
  staged_ = *app;
  SetState(State::kReady);
}

void ArclaUpdater::Relaunch() {
  if (state_ != State::kReady) {
    return;
  }
  relaunch_ = true;
  chrome::AttemptExit();
}

void ArclaUpdater::OnAppTerminating() {
  if (state_ != State::kReady || installer_started_ || staged_.empty()) {
    return;
  }
  installer_started_ = true;
  base::LaunchOptions options;
  options.new_process_group = true;
#if BUILDFLAG(IS_MAC)
  // Its own process to macOS, not Arcla's (which has quit by then), so the
  // app it opens is let start.
  options.disclaim_responsibility = true;
#endif
  base::LaunchProcess(
      std::vector<std::string>{
          "/bin/sh", "-c", kInstaller, "arcla-update",
          base::NumberToString(base::Process::Current().Pid()),
          target_.value(), staged_.value(), relaunch_ ? "1" : "0"},
      options);
}
