// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_AI_SELECTION_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_AI_SELECTION_H_

#include <memory>
#include <string>

#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "base/values.h"
#include "build/build_config.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/gfx/geometry/point.h"
#include "ui/gfx/geometry/size.h"
#include "ui/views/controls/webview/webview.h"

class BrowserView;

namespace blink {
class WebInputEvent;
}  // namespace blink

namespace content {
class WebContents;
}  // namespace content

// The small popup over text selected in a page (aiSetUpSelection in the
// Firefox build): Explain, Ask..., Copy, and "..." for "Don't show this
// popup". chrome://arcla/sel.html in a see-through WebView over the page,
// shown when the mouse is let go of with text selected in the tab on screen,
// above where it was let go of (under it when there is no room).
//
// The view is the box with room round it for its shadow; the page draws the
// box at the place it is told.
class ArclaAiSelection : public views::WebView, public TabStripModelObserver {
  METADATA_HEADER(ArclaAiSelection, views::WebView)

 public:
  // The page's side, in the browser (ArclaSelHandler).
  class Client {
   public:
    // The popup opens, as it first shows.
    virtual void Open() = 0;
    // Where the box is drawn in the page.
    virtual void Place(int x, int y) = 0;
    virtual void SelectionDestroying() = 0;

   protected:
    virtual ~Client() = default;
  };

  explicit ArclaAiSelection(BrowserView* browser_view);
  ArclaAiSelection(const ArclaAiSelection&) = delete;
  ArclaAiSelection& operator=(const ArclaAiSelection&) = delete;
  ~ArclaAiSelection() override;

  void SetClient(Client* client);
  // From the popup's page. `kind` is "explain" or "selection".
  void Act(const std::string& kind);
  void Copy();
  void DontShow();
  void Hide();
  void SetBoxSize(int width, int height);

  // From the page watched: the mouse or a key in it.
  void PageInput(const blink::WebInputEvent& event);

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;

  // views::WebView:
  bool HandleContextMenu(content::RenderFrameHost& render_frame_host,
                         const content::ContextMenuParams& params) override;


#if BUILDFLAG(IS_MAC)
  // A Mac's editing keys (Command+C, V, X, A, Z) are the menu bar's: one the
  // page did not use goes back to it, as from a tab.
  bool HandleKeyboardEvent(
      content::WebContents* source,
      const input::NativeWebKeyboardEvent& event) override;
#endif

 private:
  class PageWatch;

  void WatchActiveTab();
  void GotSelection(base::WeakPtr<content::WebContents> page,
                    gfx::Point at,
                    base::Value text);
  void Show();
  void Reposition();

  const raw_ptr<BrowserView> browser_view_;
  raw_ptr<Client> client_ = nullptr;
  std::unique_ptr<PageWatch> watch_;
  bool loaded_ = false;
  // Open() waiting for the page to be ready.
  bool pending_ = false;
  // What is selected, and where in its page the mouse was let go of.
  std::u16string text_;
  gfx::Point at_;
  gfx::Size box_{190, 32};
  base::WeakPtrFactory<ArclaAiSelection> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_AI_SELECTION_H_
