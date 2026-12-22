// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_AI_PANEL_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_AI_PANEL_H_

#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "base/callback_list.h"
#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "base/time/time.h"
#include "base/timer/timer.h"
#include "chrome/browser/arcla/ai.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/ui/tabs/tab_strip_model_observer.h"
#include "components/prefs/pref_change_registrar.h"
#include "content/public/browser/web_contents_delegate.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/menus/simple_menu_model.h"
#include "ui/views/view.h"

class BrowserView;
class BrowserWindowInterface;

namespace content {
class WebContents;
}  // namespace content

namespace views {
class MenuRunner;
class WebView;
}  // namespace views

// Arcla's AI panel (docs/firefox-design.md, "AI panel"; setUpAI and the ai*
// functions in the Firefox build's arcla.js): a card at the right of the
// page, 8 from it and from the window's edges, 400 wide (320 to 640, by
// dragging the gap at its left). At its top Arcla's own header, with the
// space's provider; under it, before the first question, Arcla's start (what
// to ask about the page on screen, a box to ask anything), and from then on
// the provider's own chat page, in the person's own account there.
//
// Each space has its own provider, its own chat and its own open or closed,
// per window. Nothing is sent to a provider unless the person asks.
//
// The view is the gap and the card; the card's header and start are
// chrome://arcla/ai.html, the chat is a page of its own under the header.
class ArclaAiPanel : public views::View,
                     public content::WebContentsDelegate,
                     public TabStripModelObserver,
                     public ui::SimpleMenuModel::Delegate {
  METADATA_HEADER(ArclaAiPanel, views::View)

 public:
  // The gap between the page and the card, and round the card.
  static constexpr int kGap = 8;
  static constexpr float kRadius = 16.0f;

  // What the header and the start show.
  struct State {
    // The space's provider (null: not chosen yet, its list shows).
    raw_ptr<const arcla::AiProvider> provider = nullptr;
    std::string space_name;
    std::string color;
    // The start shows (no question yet in this chat).
    bool welcome = false;
    // The page on screen can be asked about, and its title.
    bool can_ask = false;
    std::u16string title;
    bool has_selection = false;
    // The chat's address while it is not the provider's own chat page (its
    // sign-in, another site's); empty otherwise.
    std::string where;
    bool where_secure = false;
  };

  // The header's page (ArclaAiHandler).
  class Client {
   public:
    virtual void StateChanged() = 0;
    virtual void FocusInput() = 0;
    virtual void PanelDestroying() = 0;

   protected:
    virtual ~Client() = default;
  };

  explicit ArclaAiPanel(BrowserView* browser_view);
  ArclaAiPanel(const ArclaAiPanel&) = delete;
  ArclaAiPanel& operator=(const ArclaAiPanel&) = delete;
  ~ArclaAiPanel() override;

  // The window's panel; null in windows that have none (private windows,
  // popups, apps).
  static ArclaAiPanel* For(BrowserWindowInterface* browser);

  // The panel of the space on screen is open.
  bool IsOpen() const;
  // "No AI in this space": its button is not shown.
  bool IsOff() const;
  void Toggle();
  void SetOpen(bool open);
  // How much of the page's width the panel takes (its width and the gap
  // between them); 0 when it is closed.
  int ReservedWidth() const;
  // The card, in the browser view; empty when closed.
  gfx::Rect CardBounds() const;

  // `contents` is the tab on screen and a web page: the page's right-click
  // menu and the command bar offer to ask about it.
  bool CanAskAbout(content::WebContents* contents) const;
  // The space's provider's name; "AI" before one is chosen.
  std::string ProviderName() const;

  State GetState();
  void SetClient(Client* client);
  // Open or closed, on or off changed.
  base::CallbackListSubscription AddChangedCallback(
      base::RepeatingClosure callback);

  // The space's provider: an id, "none" or "".
  void Choose(const std::string& id);
  // Asks the space's provider (aiAsk in arcla.js). `kind` as in
  // arcla::AiRequest; `text` is the selection for "explain" and "selection"
  // (empty: what is selected in the tab on screen), `question` the person's
  // own words.
  void Ask(const std::string& kind,
           const std::u16string& question,
           const std::u16string& text = std::u16string());
  void NewChat();
  void OpenInTab();
  // The provider chip's menu, at `at` of the header's page.
  void ShowProviderMenu(const gfx::Point& at);
  // How tall the header is (with the address strip when it shows).
  void SetHeadHeight(int height);
  // The start's page asks for what it shows again (its box got the keys).
  void Refresh();

  content::WebContents* ui_contents();
  // The chat of the space on screen; null before a provider is chosen.
  content::WebContents* chat_contents();

  // views::View:
  void Layout(PassKey) override;
  void OnThemeChanged() override;
  ui::Cursor GetCursor(const ui::MouseEvent& event) override;
  bool OnMousePressed(const ui::MouseEvent& event) override;
  bool OnMouseDragged(const ui::MouseEvent& event) override;
  void OnMouseReleased(const ui::MouseEvent& event) override;
  void OnMouseCaptureLost() override;

  // content::WebContentsDelegate:
  bool HandleContextMenu(content::RenderFrameHost& render_frame_host,
                         const content::ContextMenuParams& params) override;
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
  bool HandleKeyboardEvent(
      content::WebContents* source,
      const input::NativeWebKeyboardEvent& event) override;
  void NavigationStateChanged(content::WebContents* source,
                              content::InvalidateTypes changed_flags) override;

  // TabStripModelObserver:
  void OnTabStripModelChanged(
      TabStripModel* tab_strip_model,
      const TabStripModelChange& change,
      const TabStripSelectionChange& selection) override;
  void OnTabChangedAt(tabs::TabInterface* tab,
                      TabChangeType change_type) override;

  // ui::SimpleMenuModel::Delegate:
  bool IsCommandIdChecked(int command_id) const override;
  void ExecuteCommand(int command_id, int event_flags) override;

 private:
  class Watch;
  // A space's chat.
  struct Chat {
    Chat();
    ~Chat();
    std::unique_ptr<content::WebContents> contents;
    std::unique_ptr<Watch> watch;
    std::string provider;
    // The space's logins when it was made (arcla/logins.h).
    std::string logins;
    // No question yet: Arcla's start shows over it.
    bool welcome = true;
    // The address strip, as GetState gives it.
    std::string where;
    bool where_secure = false;
    // A question on its way to the page's box (AiSend::kSubmit): typed in
    // once the provider's new chat has loaded, for 20 seconds at most.
    std::u16string prompt;
    url::Origin prompt_origin;
    base::TimeTicks prompt_at;
    // The new chat's page has arrived (not the page that was there before).
    bool prompt_page_here = false;
  };

  int WindowId() const;
  std::vector<arcla::Space> Spaces() const;
  std::optional<arcla::Space> ActiveSpace() const;
  void SetSpaceProvider(const std::string& space_id, const std::string& ai);
  // Shows what the space on screen has: its provider, its chat, open or
  // closed (aiFollowSpace).
  void FollowSpace();
  void SaveOpen();
  int Width() const;
  // The space's chat, made the first time it is needed; `load` starts it at
  // the provider's start page.
  Chat* ChatOf(const arcla::Space& space, bool load);
  Chat* ActiveChat();
  Chat* ChatFor(content::WebContents* contents);
  void Load(Chat* chat, const GURL& url, const std::string& headers);
  void UpdateWhere(Chat* chat);
  // The page on screen is a web page (http or https).
  bool CanAsk(content::WebContents* contents) const;
  void AskWith(const std::string& space_id,
               arcla::AiRequest request,
               base::Value page_text);
  void AskNow(const std::string& space_id, arcla::AiRequest request);
  void Send(const arcla::Space& space, const arcla::AiRequest& request);
  void TrySubmit();
  // What is selected in the tab on screen, as the page itself says.
  std::u16string Selection(content::WebContents* page) const;
  void GotSelection(base::WeakPtr<content::WebContents> page,
                    base::Value text);
  // A chat's page went somewhere (`new_page`: to another page), or finished
  // loading.
  void ChatNavigated(content::WebContents* contents, bool new_page);
  void Changed();

  const raw_ptr<BrowserView> browser_view_;
  raw_ptr<views::View> card_ = nullptr;
  raw_ptr<views::WebView> ui_view_ = nullptr;
  raw_ptr<views::WebView> chat_view_ = nullptr;
  // The card's edge line (an AiBorder).
  raw_ptr<views::View> border_ = nullptr;
  raw_ptr<Client> client_ = nullptr;
  // By space id.
  std::map<std::string, std::unique_ptr<Chat>> chats_;
  // A question waiting for this space's provider to be chosen.
  std::optional<std::pair<std::string, arcla::AiRequest>> pending_;
  int head_height_ = 58;
  // The text selected in a page when the start last asked (Refresh), for
  // its Selection chip.
  base::WeakPtr<content::WebContents> selection_page_;
  std::u16string selection_;
  // The gap is being dragged: the width then, and where the mouse was.
  std::optional<std::pair<int, int>> drag_;
  std::optional<int> drag_width_;
  bool was_open_ = false;
  bool was_off_ = false;
  base::RepeatingTimer submit_timer_;
  base::RepeatingClosureList changed_;
  base::CallbackListSubscription space_changed_;
  PrefChangeRegistrar prefs_;
  std::unique_ptr<ui::SimpleMenuModel> menu_model_;
  std::unique_ptr<views::MenuRunner> menu_runner_;
  base::WeakPtrFactory<ArclaAiPanel> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_AI_PANEL_H_
