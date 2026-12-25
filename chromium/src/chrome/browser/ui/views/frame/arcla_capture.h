// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_CAPTURE_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_CAPTURE_H_

#include "base/memory/weak_ptr.h"
#include "base/timer/timer.h"
#include "base/values.h"
#include "content/public/browser/render_widget_host_view.h"
#include "content/public/browser/web_contents_user_data.h"

class BrowserView;

// Arc's Capture (Cmd+Shift+2): the page on screen dims, the pointer is a
// cross, and a drag over it, or a click on a part of it, copies that part of
// the page to the clipboard as a picture ("Screenshot Copied to Clipboard").
// Esc, another tab or another page ends it. The choosing is done in the page,
// in Arcla's own script world (arcla_capture_script.h), as Boosts' Zap; the
// picture is taken from the page as drawn, without Arcla's marks.
class ArclaCapture : public content::WebContentsUserData<ArclaCapture> {
 public:
  // Capture on the page on screen in the window (when it is on already: it
  // stays as it is). False when there is no page to capture.
  static bool Start(BrowserView* view);

  ArclaCapture(const ArclaCapture&) = delete;
  ArclaCapture& operator=(const ArclaCapture&) = delete;
  ~ArclaCapture() override;

 private:
  friend class content::WebContentsUserData<ArclaCapture>;

  explicit ArclaCapture(content::WebContents* contents);

  void Take();
  void Took(base::Value result);
  void Copied(const content::CopyFromSurfaceResult& result);
  // Ends Capture: `this` is destroyed.
  void End();

  // (Gone as soon as the page is being destroyed, before `this` is.)
  base::WeakPtr<content::WebContents> contents_;
  base::RepeatingTimer timer_;
  bool copying_ = false;
  base::WeakPtrFactory<ArclaCapture> weak_factory_{this};

  WEB_CONTENTS_USER_DATA_KEY_DECL();
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_CAPTURE_H_
