// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_MINI_PLAYER_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_MINI_PLAYER_H_

#include <map>
#include <memory>
#include <optional>
#include <string>

#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "base/time/time.h"
#include "base/timer/timer.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"

class BrowserWindowInterface;

namespace content {
class WebContents;
}  // namespace content

// The mini player (docs/firefox-design.md, "Mini player"): which tab of a
// window plays sound off screen, and what the card at the bottom of the
// sidebar shows for it. A tab whose media the browser can control (its media
// session, as media keys use it) and that is not on screen: not the tab
// selected, not the other half of its split. Of two, the one that began to
// play last. It stays while paused and goes when the session ends or the tab
// is on screen again. Nothing runs in the page.
class ArclaMiniPlayer : public TabStripModelObserver {
 public:
  struct State {
    raw_ptr<content::WebContents> contents = nullptr;
    std::u16string title;
    std::u16string artist;
    bool playing = false;
    bool has_previous = false;
    bool has_next = false;
    // The page's picture as a data: address; empty when it has none.
    std::string art;
  };

  ArclaMiniPlayer(BrowserWindowInterface* browser,
                  base::RepeatingClosure changed);
  ArclaMiniPlayer(const ArclaMiniPlayer&) = delete;
  ArclaMiniPlayer& operator=(const ArclaMiniPlayer&) = delete;
  ~ArclaMiniPlayer() override;

  // What the card shows now; nothing when there is no card.
  std::optional<State> GetState() const;
  // "play", "pause", "previous" or "next", as a media key would ask.
  void Act(const std::string& what);
  // A tab was muted or unmuted.
  void MutedChanged();

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;

 private:
  class Watch;

  void Sync();
  // A tab's media changed: `which` shown, or not.
  void Changed(Watch* watch, bool which);
  Watch* Candidate() const;
  bool CanShow(const Watch* watch) const;
  void Refresh();

  const raw_ptr<BrowserWindowInterface> browser_;
  base::RepeatingClosure changed_;
  std::map<content::WebContents*, std::unique_ptr<Watch>> watches_;
  raw_ptr<Watch> shown_ = nullptr;
  // A tab just left waits this long, so a video going to
  // Picture-in-Picture does not flash a player.
  base::TimeTicks hold_until_;
  base::OneShotTimer timer_;
  base::OneShotTimer recheck_;
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_MINI_PLAYER_H_
