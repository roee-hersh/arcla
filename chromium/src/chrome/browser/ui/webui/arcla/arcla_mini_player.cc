// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_mini_player.h"

#include <algorithm>
#include <set>
#include <utility>
#include <vector>

#include "base/containers/flat_map.h"
#include "base/functional/bind.h"
#include "base/memory/weak_ptr.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "components/tabs/public/split_tab_data.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/media_session.h"
#include "content/public/browser/web_contents.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "services/media_session/public/cpp/media_image.h"
#include "services/media_session/public/cpp/media_metadata.h"
#include "services/media_session/public/mojom/media_session.mojom.h"
#include "third_party/skia/include/core/SkBitmap.h"
#include "ui/base/webui/web_ui_util.h"
#include "ui/gfx/geometry/size.h"
#include "url/gurl.h"

namespace {

constexpr base::TimeDelta kWait = base::Milliseconds(400);

}  // namespace

// One tab's media session.
class ArclaMiniPlayer::Watch
    : public media_session::mojom::MediaSessionObserver {
 public:
  Watch(ArclaMiniPlayer* owner, content::WebContents* contents)
      : owner_(owner), contents_(contents) {
    content::MediaSession::Get(contents)->AddObserver(
        receiver_.BindNewPipeAndPassRemote());
  }
  ~Watch() override = default;

  content::WebContents* contents() const { return contents_; }
  bool active() const { return active_; }
  base::TimeTicks started() const { return started_; }

  State GetState() const {
    State state;
    state.contents = contents_;
    state.title = title_;
    state.artist = artist_;
    state.playing = playing_;
    state.has_previous = previous_;
    state.has_next = next_;
    state.art = art_;
    return state;
  }

  // The tab was unmuted a moment ago: one kept only for being muted goes if
  // its media did not come back.
  void Reconsider() {
    if (active_ && !controllable_ && !contents_->IsAudioMuted()) {
      active_ = false;
      owner_->Changed(this, true);
    }
  }

  // media_session::mojom::MediaSessionObserver:
  void MediaSessionInfoChanged(
      media_session::mojom::MediaSessionInfoPtr info) override {
    const bool was_active = active_;
    const bool was_playing = playing_;
    controllable_ =
        info && info->is_controllable &&
        info->state !=
            media_session::mojom::MediaSessionInfo::SessionState::kInactive;
    // A tab muted from the card stays as it was (the browser drops muted
    // media from its session until it is unmuted).
    const bool held = !controllable_ && was_active && contents_->IsAudioMuted();
    active_ = controllable_ || held;
    if (!held) {
      playing_ = info &&
                 info->playback_state ==
                     media_session::mojom::MediaPlaybackState::kPlaying;
    }
    if (playing_ && !was_playing) {
      started_ = base::TimeTicks::Now();
    }
    owner_->Changed(this, was_active != active_);
  }
  void MediaSessionMetadataChanged(
      const std::optional<media_session::MediaMetadata>& metadata) override {
    title_ = metadata ? metadata->title : std::u16string();
    artist_ = metadata ? metadata->artist : std::u16string();
    owner_->Changed(this, false);
  }
  void MediaSessionActionsChanged(
      const std::vector<media_session::mojom::MediaSessionAction>& actions)
      override {
    previous_ = std::ranges::contains(
        actions, media_session::mojom::MediaSessionAction::kPreviousTrack);
    next_ = std::ranges::contains(
        actions, media_session::mojom::MediaSessionAction::kNextTrack);
    owner_->Changed(this, false);
  }
  void MediaSessionImagesChanged(
      const base::flat_map<media_session::mojom::MediaSessionImageType,
                           std::vector<media_session::MediaImage>>& images)
      override {
    // The largest of the page's pictures.
    const media_session::MediaImage* best = nullptr;
    int best_area = -1;
    const auto found =
        images.find(media_session::mojom::MediaSessionImageType::kArtwork);
    if (found != images.end()) {
      for (const media_session::MediaImage& image : found->second) {
        if (!image.src.SchemeIsHTTPOrHTTPS() && !image.src.SchemeIs("data")) {
          continue;
        }
        int area = 0;
        for (const gfx::Size& size : image.sizes) {
          area = std::max(area, size.width() * size.height());
        }
        if (area > best_area) {
          best = &image;
          best_area = area;
        }
      }
    }
    const GURL src = best ? best->src : GURL();
    if (src == art_src_) {
      return;
    }
    art_src_ = src;
    art_.clear();
    if (best) {
      // The browser's own loader for a media session's pictures (as its
      // media controls use).
      content::MediaSession::Get(contents_)->GetMediaImageBitmap(
          *best, /*minimum_size_px=*/16, /*desired_size_px=*/128,
          base::BindOnce(&Watch::GotArt, weak_factory_.GetWeakPtr(), src));
    }
    owner_->Changed(this, false);
  }
  void MediaSessionPositionChanged(
      const std::optional<media_session::MediaPosition>& position) override {}

 private:
  void GotArt(const GURL& src, const SkBitmap& bitmap) {
    if (src != art_src_ || bitmap.drawsNothing()) {
      return;
    }
    art_ = webui::GetBitmapDataUrl(bitmap);
    owner_->Changed(this, false);
  }

  const raw_ptr<ArclaMiniPlayer> owner_;
  const raw_ptr<content::WebContents> contents_;
  bool active_ = false;
  bool controllable_ = false;
  bool playing_ = false;
  bool previous_ = false;
  bool next_ = false;
  base::TimeTicks started_;
  std::u16string title_;
  std::u16string artist_;
  GURL art_src_;
  std::string art_;
  mojo::Receiver<media_session::mojom::MediaSessionObserver> receiver_{this};
  base::WeakPtrFactory<Watch> weak_factory_{this};
};

ArclaMiniPlayer::ArclaMiniPlayer(BrowserWindowInterface* browser,
                                 base::RepeatingClosure changed)
    : browser_(browser), changed_(std::move(changed)) {
  browser_->GetTabStripModel()->AddObserver(this);
  Sync();
}

ArclaMiniPlayer::~ArclaMiniPlayer() {
  shown_ = nullptr;
  watches_.clear();
}

std::optional<ArclaMiniPlayer::State> ArclaMiniPlayer::GetState() const {
  if (!shown_) {
    return std::nullopt;
  }
  return shown_->GetState();
}

void ArclaMiniPlayer::Act(const std::string& what) {
  if (!shown_) {
    return;
  }
  content::MediaSession* session =
      content::MediaSession::Get(shown_->contents());
  if (what == "play") {
    session->Resume(content::MediaSession::SuspendType::kUI);
  } else if (what == "pause") {
    session->Suspend(content::MediaSession::SuspendType::kUI);
  } else if (what == "previous") {
    session->PreviousTrack();
  } else if (what == "next") {
    session->NextTrack();
  }
}

void ArclaMiniPlayer::MutedChanged() {
  recheck_.Start(FROM_HERE, base::Milliseconds(600),
                 base::BindOnce(
                     [](ArclaMiniPlayer* self) {
                       std::vector<Watch*> all;
                       for (const auto& [contents, watch] : self->watches_) {
                         all.push_back(watch.get());
                       }
                       for (Watch* watch : all) {
                         watch->Reconsider();
                       }
                     },
                     base::Unretained(this)));
  changed_.Run();
}

void ArclaMiniPlayer::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (change.type() != TabStripModelChange::kSelectionOnly) {
    Sync();
  }
  if (selection.active_tab_changed()) {
    hold_until_ = base::TimeTicks::Now() + kWait;
  }
  Refresh();
}

void ArclaMiniPlayer::Sync() {
  TabStripModel* model = browser_->GetTabStripModel();
  std::set<content::WebContents*> now;
  for (int i = 0; i < model->count(); ++i) {
    now.insert(model->GetWebContentsAt(i));
  }
  for (auto it = watches_.begin(); it != watches_.end();) {
    if (!now.contains(it->first)) {
      if (shown_ == it->second.get()) {
        shown_ = nullptr;
        changed_.Run();
      }
      it = watches_.erase(it);
    } else {
      ++it;
    }
  }
  for (content::WebContents* contents : now) {
    if (!watches_.contains(contents)) {
      watches_[contents] = std::make_unique<Watch>(this, contents);
    }
  }
}

void ArclaMiniPlayer::Changed(Watch* watch, bool which) {
  if (which || !shown_) {
    Refresh();
  } else if (watch == shown_) {
    changed_.Run();
  } else {
    // Another tab may have begun to play later than the one shown.
    Refresh();
  }
}

bool ArclaMiniPlayer::CanShow(const Watch* watch) const {
  if (!watch->active() || watch->contents()->HasPictureInPictureVideo()) {
    return false;
  }
  // On screen: the tab selected, and the other half of its split.
  TabStripModel* model = browser_->GetTabStripModel();
  const int index = model->GetIndexOfWebContents(watch->contents());
  const int active = model->active_index();
  if (index < 0 || index == active) {
    return false;
  }
  if (active >= 0) {
    const auto split = model->GetSplitForTab(active);
    if (split.has_value() && model->GetSplitForTab(index) == split) {
      return false;
    }
  }
  return true;
}

ArclaMiniPlayer::Watch* ArclaMiniPlayer::Candidate() const {
  Watch* best = nullptr;
  for (const auto& [contents, watch] : watches_) {
    if (CanShow(watch.get()) &&
        (!best || watch->started() > best->started())) {
      best = watch.get();
    }
  }
  return best;
}

void ArclaMiniPlayer::Refresh() {
  timer_.Stop();
  Watch* want = Candidate();
  const base::TimeDelta wait = hold_until_ - base::TimeTicks::Now();
  if (want && want != shown_ && wait.is_positive()) {
    // A tab just left waits; a player still right for its tab stays
    // meanwhile, so nothing blinks.
    if (shown_ && !CanShow(shown_)) {
      shown_ = nullptr;
      changed_.Run();
    }
    timer_.Start(FROM_HERE, wait,
                 base::BindOnce(&ArclaMiniPlayer::Refresh,
                                base::Unretained(this)));
    return;
  }
  if (want != shown_) {
    shown_ = want;
  }
  changed_.Run();
}
