// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PEEK_VIEW_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PEEK_VIEW_H_

#include <memory>

#include "base/callback_list.h"
#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/web_contents_delegate.h"
#include "content/public/browser/web_contents_observer.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/base/window_open_disposition.h"
#include "ui/views/view.h"
#include "url/gurl.h"

class Browser;
class BrowserWindowInterface;
class BrowserView;

namespace content {
struct Referrer;
}  // namespace content

namespace views {
class ImageButton;
class ImageView;
class Label;
class WebView;
}  // namespace views

// Peek (docs/firefox-design.md, "Peek"; docs/firefox/20-peek.png): a link
// opened floating over the page it came from, in a card with a bar in the
// space's colours (the site, the rest of the address, Open in split view,
// Open as tab, Close), over the page dimmed. Its page is a WebContents of its
// own, not in the tab strip, until it is kept as a tab.
class ArclaPeekView : public views::View,
                      public content::WebContentsDelegate,
                      public content::WebContentsObserver,
                      public TabStripModelObserver {
  METADATA_HEADER(ArclaPeekView, views::View)

 public:
  // Puts the page of a kept Peek in the tab strip: as a tab under `over`, or
  // in a split with it (ArclaPageHandler, which knows where rows go).
  using Keeper =
      base::RepeatingCallback<void(std::unique_ptr<content::WebContents>,
                                   tabs::TabInterface* over,
                                   bool split)>;

  explicit ArclaPeekView(BrowserView* browser_view);
  ArclaPeekView(const ArclaPeekView&) = delete;
  ArclaPeekView& operator=(const ArclaPeekView&) = delete;
  ~ArclaPeekView() override;

  // Whether a link from `source` (a tab of `browser`) to `url`, opened with
  // `disposition`, goes to Peek: Shift+click (a new window); and from a
  // favorite, a pinned row or a row in a folder, a link sent to a new tab
  // that leads to another site, or (`keeps_opener`) a window the page keeps
  // hold of, while the setting says Peek.
  static bool Wants(BrowserWindowInterface* browser,
                    content::WebContents* source,
                    const GURL& url,
                    WindowOpenDisposition disposition,
                    bool keeps_opener);
  // A plain click in such a tab on a link to another site.
  static bool WantsInPlace(content::WebContents* source, const GURL& url);
  // The window's Peek, if it has one.
  static ArclaPeekView* For(BrowserWindowInterface* browser);
  // Whether these two addresses are on different sites (hosts; "www." does
  // not count).
  static bool OtherSite(const GURL& from, const GURL& to);

  // Opens `url` in Peek over `over`, the tab it came from. A Peek already
  // open is replaced by it.
  content::WebContents* Open(const GURL& url,
                             tabs::TabInterface* over,
                             const content::Referrer& referrer);
  // The same with a page that was already made (a window the page opened).
  void Adopt(std::unique_ptr<content::WebContents> contents,
             tabs::TabInterface* over);
  // Closes it: shrinks away (140 ms) and the page brightens again.
  void Close(bool animate);
  // Keeps the page: a tab under the one it was over, or a split with it.
  void Keep(bool split);

  bool IsOpen() const { return !!contents_; }
  content::WebContents* contents() { return contents_.get(); }
  tabs::TabInterface* over() const { return over_.Get(); }
  void SetKeeper(Keeper keeper) { keeper_ = std::move(keeper); }
  // Called when it opens, closes or its page changes.
  base::CallbackListSubscription AddChangedCallback(
      base::RepeatingClosure callback);

  // views::View:
  void Layout(PassKey) override;
  bool OnMousePressed(const ui::MouseEvent& event) override;
  void OnThemeChanged() override;

  // content::WebContentsDelegate:
  content::WebContents* OpenURLFromTab(
      content::WebContents* source,
      const content::OpenURLParams& params,
      base::OnceCallback<void(content::NavigationHandle&)>
          navigation_handle_callback) override;
  content::WebContents* AddNewContents(
      content::WebContents* source,
      std::unique_ptr<content::WebContents> new_contents,
      const GURL& target_url,
      WindowOpenDisposition disposition,
      const blink::mojom::WindowFeatures& window_features,
      bool user_gesture,
      bool* was_blocked) override;
  content::KeyboardEventProcessingResult PreHandleKeyboardEvent(
      content::WebContents* source,
      const input::NativeWebKeyboardEvent& event) override;
  bool HandleKeyboardEvent(content::WebContents* source,
                           const input::NativeWebKeyboardEvent& event) override;
  void NavigationStateChanged(content::WebContents* source,
                              content::InvalidateTypes changed_flags) override;
  void CloseContents(content::WebContents* source) override;

  // content::WebContentsObserver:
  void DidFinishNavigation(content::NavigationHandle* handle) override;
  void TitleWasSet(content::NavigationEntry* entry) override;
  void DidUpdateFaviconURL(
      content::RenderFrameHost* render_frame_host,
      const std::vector<blink::mojom::FaviconURLPtr>& candidates,
      blink::mojom::FaviconUpdateReason reason) override;

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;

 private:
  class Bar;

  void Show(std::unique_ptr<content::WebContents> contents,
            tabs::TabInterface* over);
  // Gives a page in Peek the dialogs and form filling a tab's page has.
  void AttachHelpers(content::WebContents* contents);
  // Drops the page (or hands it on) and hides at once.
  std::unique_ptr<content::WebContents> TakeContents();
  void UpdateBar();
  void UpdateLook();
  gfx::Rect CardBounds() const;
  void Changed();

  raw_ptr<BrowserView> browser_view_;
  std::unique_ptr<content::WebContents> contents_;
  tabs::TabHandle over_;
  raw_ptr<views::View> dim_ = nullptr;
  raw_ptr<views::View> card_ = nullptr;
  raw_ptr<Bar> bar_ = nullptr;
  raw_ptr<views::WebView> web_view_ = nullptr;
  Keeper keeper_;
  base::RepeatingClosureList changed_;
  // While the page is being put in the tab strip: switching tabs then does
  // not close it.
  bool keeping_ = false;
  // Counts openings, so that a closing animation of an older one does not
  // hide a newer one.
  int generation_ = 0;
  base::WeakPtrFactory<ArclaPeekView> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_PEEK_VIEW_H_
