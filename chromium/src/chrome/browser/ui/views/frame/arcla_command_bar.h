// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_COMMAND_BAR_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_COMMAND_BAR_H_

#include <optional>
#include <string>

#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "base/scoped_multi_source_observation.h"
#include "build/build_config.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/gfx/geometry/rect.h"
#include "ui/views/controls/webview/webview.h"
#include "ui/views/focus/focus_manager.h"
#include "ui/views/view_observer.h"

class BrowserView;

namespace content {
class WebContents;
}  // namespace content

// Arcla's command bar (docs/firefox-design.md, "Command bar (new tab)" and
// "Editing an address"): chrome://arcla/command.html in a see-through
// WebView over the window. Ctrl+T, Ctrl+L and a click on the address pill
// open it; it is in the middle of the page for a blank tab (or with the
// sidebar hidden), and exactly over the pill otherwise.
//
// The view is the box with room round it for its shadow; the page draws the
// box at the place it is told.
class ArclaCommandBar : public views::WebView,
                        public views::ViewObserver,
                        public views::FocusChangeListener,
                        public TabStripModelObserver {
  METADATA_HEADER(ArclaCommandBar, views::WebView)

 public:
  // The page's side, in the browser (ArclaCommandHandler).
  class Client {
   public:
    virtual void Open(bool centered, const std::string& text) = 0;
    // Where the box is, in the page's own pixels, and how wide.
    virtual void Place(int x, int y, int width) = 0;
    // The bar is going (its window is closing).
    virtual void BarDestroying() = 0;

   protected:
    virtual ~Client() = default;
  };

  explicit ArclaCommandBar(BrowserView* browser_view);
  ArclaCommandBar(const ArclaCommandBar&) = delete;
  ArclaCommandBar& operator=(const ArclaCommandBar&) = delete;
  ~ArclaCommandBar() override;

  // Opens the bar for the tab on screen: centred for a blank tab, over the
  // pill with the tab's address otherwise.
  void ShowForActiveTab();
  // Ctrl+T and the sidebar's New Tab, as in Arc: centred over the page on
  // screen, which stays; what is chosen opens in a new tab, Esc leaves all
  // as it was. Over a blank tab, as ShowForActiveTab.
  void ShowForNewTab();
  // Opened by ShowForNewTab and still open.
  bool for_new_tab() const { return new_tab_; }
  void Show(bool centered, const std::string& text);
  // Closes it; `refocus_page` gives the keyboard back to the page.
  void Hide(bool refocus_page);
  void SetBoxHeight(int height);
  void SetClient(Client* client);
  bool centered() const { return centered_; }

  // views::ViewObserver:
  void OnViewBoundsChanged(views::View* observed_view) override;
  void OnViewIsDeleting(views::View* observed_view) override;

  // views::FocusChangeListener: the keyboard going to another part of the
  // window (the page, the sidebar) closes the bar; the window losing it to
  // another window does not.
  void OnWillChangeFocus(views::View* focused_before,
                         views::View* focused_now) override {}
  void OnDidChangeFocus(views::View* focused_before,
                        views::View* focused_now) override;

  // TabStripModelObserver: another tab coming on screen closes the bar too. At
  // a start the window is not active yet and the keyboard moves unheard.
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;

  // views::WebView:
  void AddedToWidget() override;
  void RemovedFromWidget() override;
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
  // Closes the bar when the tab it was opened for is not on screen any more.
  void HideIfTabLeft();
  // The page of the Peek open in this window, if one is.
  content::WebContents* PeekPage() const;
  void Reposition();
  // The page area (the tab on screen), in the parent's coordinates.
  gfx::Rect PageBounds() const;
  gfx::Rect BoxBounds() const;

  const raw_ptr<BrowserView> browser_view_;
  raw_ptr<Client> client_ = nullptr;
  // The tab the bar was opened for (compared only; empty once it closes).
  base::WeakPtr<content::WebContents> opened_for_;
  bool centered_ = true;
  bool new_tab_ = false;
  int box_height_ = 0;
  // Open() waiting for the page to be ready.
  std::optional<std::pair<bool, std::string>> pending_;
  base::ScopedMultiSourceObservation<views::View, views::ViewObserver>
      observations_{this};
  base::WeakPtrFactory<ArclaCommandBar> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_COMMAND_BAR_H_
