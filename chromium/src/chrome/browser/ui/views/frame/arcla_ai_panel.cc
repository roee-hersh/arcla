// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_ai_panel.h"

#include <algorithm>
#include <set>
#include <utility>

#include "base/functional/bind.h"
#include "base/functional/callback_helpers.h"
#include "base/json/string_escape.h"
#include "base/no_destructor.h"
#include "base/strings/escape.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/arcla/logins.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/sessions/session_service.h"
#include "chrome/browser/sessions/session_service_factory.h"
#include "chrome/browser/ui/browser.h"
#include "chrome/browser/ui/navigator/browser_navigator.h"
#include "chrome/browser/ui/navigator/browser_navigator_params.h"
#include "chrome/browser/ui/browser_web_contents_delegate/browser_web_contents_delegate.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_window_background.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/webui/webui_embedding_context.h"
#include "chrome/common/chrome_isolated_world_ids.h"
#include "chrome/common/webui_url_constants.h"
#include "components/input/native_web_keyboard_event.h"
#include "components/prefs/pref_service.h"
#include "components/tabs/public/tab_interface.h"
#include "content/public/browser/keyboard_event_processing_result.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/render_frame_host.h"
#include "content/public/browser/render_widget_host_view.h"
#include "content/public/browser/web_contents.h"
#include "content/public/browser/web_contents_observer.h"
#include "net/base/url_util.h"
#include "third_party/re2/src/re2/re2.h"
#include "ui/base/cursor/cursor.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/base/mojom/menu_source_type.mojom.h"
#include "ui/base/page_transition_types.h"
#include "ui/base/window_open_disposition.h"
#include "ui/color/color_id.h"
#include "ui/color/color_provider.h"
#include "ui/compositor/layer.h"
#include "ui/gfx/canvas.h"
#include "ui/gfx/color_utils.h"
#include "ui/views/background.h"
#include "ui/views/controls/menu/menu_runner.h"
#include "ui/views/controls/webview/webview.h"
#include "ui/views/view_class_properties.h"
#include "ui/views/widget/widget.h"

namespace {

// --ai-card in the Firefox build's arcla.css (AI_CARD in arcla.js).
constexpr SkColor kCardLight = SK_ColorWHITE;
constexpr SkColor kCardDark = SkColorSetRGB(0x1f, 0x1d, 0x27);

// The provider chip's menu: the providers from here up, in their order.
constexpr int kFirstProviderCommand = 1;
constexpr int kNoAiCommand = 100;

// A question goes into the provider's box for this long after it is asked.
constexpr base::TimeDelta kSubmitFor = base::Seconds(20);

// The page's text, as a person reads it.
constexpr char16_t kPageTextScript[] =
    u"(document.body ? document.body.innerText : '')";

// Types the question into the provider's box and presses Send (as Firefox's
// own chatbot does for Claude and ChatGPT, which the Firefox build uses):
// the page's box is a text box or an editable element, and Send a button.
constexpr char kSubmitScript[] = R"js((async text => {
  const wait = ms => new Promise(done => setTimeout(done, ms));
  const findBox = () => document.querySelector(
      '#prompt-textarea, div.ProseMirror[contenteditable="true"], ' +
      '[contenteditable="true"][role="textbox"], [contenteditable="true"], ' +
      'textarea');
  let box = null;
  for (let i = 0; i < 100 && !(box = findBox()); i++) {
    await wait(100);
  }
  if (!box) {
    return;
  }
  box.focus();
  if (box.isContentEditable) {
    box.innerText = text;
  } else {
    const proto = Object.getPrototypeOf(box);
    const value = Object.getOwnPropertyDescriptor(proto, 'value');
    if (value && value.set) {
      value.set.call(box, text);
    } else {
      box.value = text;
    }
  }
  box.dispatchEvent(new InputEvent('input', {bubbles: true}));
  const findSend = () => Array.from(document.querySelectorAll(
      'button[data-testid="send-button"], button[aria-label*="Send" i], ' +
      'button[type="submit"]')).find(b => !b.disabled);
  let send = null;
  for (let i = 0; i < 50 && !(send = findSend()); i++) {
    await wait(100);
  }
  if (send) {
    send.click();
  }
}))js";

bool IsDarkWidget(const views::Widget* widget) {
  const ui::ColorProvider* colours =
      widget ? widget->GetColorProvider() : nullptr;
  return colours &&
         color_utils::IsDark(colours->GetColor(ui::kColorPrimaryBackground));
}

// The address's host, with its port when it names one.
std::string HostOf(const GURL& url) {
  std::string host(url.host());
  if (url.has_port()) {
    host += ":" + std::string(url.port());
  }
  return host;
}

// The card's edge line, over its pages: dark spaces have one, and light
// spaces nearly as pale as the card (aiColors in arcla.js).
class AiBorder : public views::View {
  METADATA_HEADER(AiBorder, views::View)

 public:
  AiBorder() {
    SetPaintToLayer();
    layer()->SetFillsBoundsOpaquely(false);
    SetCanProcessEventsWithinSubtree(false);
  }

  void SetColor(SkColor color) {
    if (color_ != color) {
      color_ = color;
      SchedulePaint();
    }
  }

  void OnPaint(gfx::Canvas* canvas) override {
    if (SkColorGetA(color_) == 0) {
      return;
    }
    cc::PaintFlags flags;
    flags.setAntiAlias(true);
    flags.setStyle(cc::PaintFlags::kStroke_Style);
    flags.setStrokeWidth(1.0f);
    flags.setColor(color_);
    gfx::RectF line(GetLocalBounds());
    line.Inset(0.5f);
    canvas->DrawRoundRect(line, ArclaAiPanel::kRadius - 0.5f, flags);
  }

 private:
  SkColor color_ = SK_ColorTRANSPARENT;
};

BEGIN_METADATA(AiBorder)
END_METADATA

}  // namespace

// Tells the panel where a chat's page is.
class ArclaAiPanel::Watch : public content::WebContentsObserver {
 public:
  Watch(content::WebContents* contents, ArclaAiPanel* panel)
      : content::WebContentsObserver(contents), panel_(panel) {}

  void DidFinishNavigation(content::NavigationHandle* handle) override {
    if (!handle->IsInPrimaryMainFrame() || !handle->HasCommitted()) {
      return;
    }
    panel_->ChatNavigated(web_contents(), !handle->IsSameDocument());
  }

  void DidStopLoading() override {
    panel_->ChatNavigated(web_contents(), false);
  }

 private:
  const raw_ptr<ArclaAiPanel> panel_;
};

ArclaAiPanel::Chat::Chat() = default;
ArclaAiPanel::Chat::~Chat() = default;

ArclaAiPanel::ArclaAiPanel(BrowserView* browser_view)
    : browser_view_(browser_view) {
  Profile* profile = browser_view->browser()->GetProfile();
  SetVisible(false);

  card_ = AddChildView(std::make_unique<views::View>());
  card_->SetPaintToLayer();
  card_->layer()->SetRoundedCornerRadius(gfx::RoundedCornersF(kRadius));
  card_->layer()->SetIsFastRoundedCorner(true);
  card_->layer()->SetMasksToBounds(true);

  ui_view_ = card_->AddChildView(std::make_unique<views::WebView>(profile));
  content::WebContents* ui = ui_view_->GetWebContents();
  webui::SetBrowserWindowInterface(ui, browser_view->browser());
  ui->SetDelegate(this);
  ui_view_->LoadInitialURL(GURL(chrome::kChromeUIArclaAiURL));

  chat_view_ = card_->AddChildView(std::make_unique<views::WebView>(profile));
  chat_view_->SetVisible(false);
  border_ = card_->AddChildView(std::make_unique<AiBorder>());

  space_changed_ = arcla::AddActiveSpaceCallback(base::BindRepeating(
      [](ArclaAiPanel* panel, int window_id) {
        if (window_id == panel->WindowId()) {
          panel->FollowSpace();
        }
      },
      base::Unretained(this)));
  prefs_.Init(profile->GetPrefs());
  prefs_.Add(arcla::kSpacesPref,
             base::BindRepeating(&ArclaAiPanel::FollowSpace,
                                 base::Unretained(this)));
  browser_view->browser()->GetTabStripModel()->AddObserver(this);
  FollowSpace();
}

ArclaAiPanel::~ArclaAiPanel() {
  if (client_) {
    std::exchange(client_, nullptr)->PanelDestroying();
  }
  submit_timer_.Stop();
  chat_view_->SetWebContents(nullptr);
  chats_.clear();
}

// static
ArclaAiPanel* ArclaAiPanel::For(BrowserWindowInterface* browser) {
  BrowserView* view =
      browser ? BrowserView::GetBrowserViewForBrowser(browser) : nullptr;
  return view ? view->arcla_ai_panel() : nullptr;
}

int ArclaAiPanel::WindowId() const {
  return browser_view_->browser()->GetSessionID().id();
}

std::vector<arcla::Space> ArclaAiPanel::Spaces() const {
  return arcla::LoadSpaces(browser_view_->browser()->GetProfile()->GetPrefs());
}

std::optional<arcla::Space> ArclaAiPanel::ActiveSpace() const {
  const std::string active = arcla::ActiveSpace(WindowId());
  for (arcla::Space& space : Spaces()) {
    if (space.id == active) {
      return std::move(space);
    }
  }
  return std::nullopt;
}

void ArclaAiPanel::SetSpaceProvider(const std::string& space_id,
                                    const std::string& ai) {
  std::vector<arcla::Space> spaces = Spaces();
  for (arcla::Space& space : spaces) {
    if (space.id == space_id) {
      space.ai = ai;
    }
  }
  arcla::SaveSpaces(browser_view_->browser()->GetProfile()->GetPrefs(),
                    spaces);
}

bool ArclaAiPanel::IsOpen() const {
  const std::optional<arcla::Space> space = ActiveSpace();
  return space && space->ai != "none" &&
         arcla::AiOpen(WindowId()).contains(space->id) &&
         !browser_view_->IsFullscreen();
}

bool ArclaAiPanel::IsOff() const {
  const std::optional<arcla::Space> space = ActiveSpace();
  return space && space->ai == "none";
}

void ArclaAiPanel::Toggle() {
  SetOpen(!IsOpen());
}

void ArclaAiPanel::SetOpen(bool open) {
  const std::optional<arcla::Space> space = ActiveSpace();
  if (!space) {
    return;
  }
  if (open && space->ai == "none") {
    // A space without AI: opening it asks again which provider to use.
    SetSpaceProvider(space->id, std::string());
  }
  std::set<std::string> now = arcla::AiOpen(WindowId());
  if (open) {
    now.insert(space->id);
  } else {
    now.erase(space->id);
  }
  arcla::SetAiOpen(WindowId(), std::move(now));
  SaveOpen();
  // Closing, the page has the keyboard before the panel hides: hiding the
  // view that has it would move it on as Tab does, to the page's first link.
  if (!open) {
    if (content::WebContents* page = browser_view_->GetActiveWebContents()) {
      page->Focus();
    }
  }
  FollowSpace();
  if (open) {
    ui_view_->RequestFocus();
    if (client_) {
      client_->FocusInput();
    }
  }
}

void ArclaAiPanel::SaveOpen() {
  if (SessionService* session = SessionServiceFactory::GetForProfile(
          browser_view_->browser()->GetProfile())) {
    session->AddWindowExtraData(browser_view_->browser()->GetSessionID(),
                                arcla::kAiOpenKey,
                                arcla::AiOpenText(WindowId()));
  }
}

int ArclaAiPanel::Width() const {
  PrefService* prefs = browser_view_->browser()->GetProfile()->GetPrefs();
  const int wanted =
      drag_width_.value_or(prefs->GetInteger(arcla::kAiWidthPref));
  // The page keeps 640 where the window has them.
  const int most =
      std::min(arcla::kAiMaxWidth,
               std::max(arcla::kAiMinWidth, browser_view_->width() - 640));
  return std::clamp(wanted, arcla::kAiMinWidth, most);
}

int ArclaAiPanel::ReservedWidth() const {
  return IsOpen() ? Width() + kGap : 0;
}

gfx::Rect ArclaAiPanel::CardBounds() const {
  if (!GetVisible() || bounds().IsEmpty()) {
    return gfx::Rect();
  }
  gfx::Rect card = bounds();
  card.Inset(gfx::Insets::TLBR(0, kGap, 0, 0));
  return card;
}

ArclaAiPanel::Chat* ArclaAiPanel::ChatFor(content::WebContents* contents) {
  for (auto& [id, chat] : chats_) {
    if (chat->contents.get() == contents) {
      return chat.get();
    }
  }
  return nullptr;
}

ArclaAiPanel::Chat* ArclaAiPanel::ChatOf(const arcla::Space& space,
                                         bool load) {
  if (auto found = chats_.find(space.id); found != chats_.end()) {
    return found->second.get();
  }
  const arcla::AiProvider* provider = arcla::AiProviderOf(space.ai);
  if (!provider) {
    return nullptr;
  }
  Profile* profile = browser_view_->browser()->GetProfile();
  auto chat = std::make_unique<Chat>();
  // The chat is signed in as the space is (arcla/logins.h).
  chat->contents = content::WebContents::Create(
      content::WebContents::CreateParams(
          profile, arcla::LoginsSiteInstance(
                       profile, space.logins,
                       arcla::AiUrl(profile->GetPrefs(), *provider))));
  chat->contents->SetDelegate(this);
  chat->watch = std::make_unique<Watch>(chat->contents.get(), this);
  chat->provider = space.ai;
  chat->logins = space.logins;
  Chat* raw = chat.get();
  chats_[space.id] = std::move(chat);
  if (load) {
    Load(raw, arcla::AiUrl(profile->GetPrefs(), *provider), std::string());
  }
  return raw;
}

ArclaAiPanel::Chat* ArclaAiPanel::ActiveChat() {
  const std::optional<arcla::Space> space = ActiveSpace();
  if (!space || !arcla::AiProviderOf(space->ai)) {
    return nullptr;
  }
  const auto found = chats_.find(space->id);
  return found == chats_.end() ? nullptr : found->second.get();
}

void ArclaAiPanel::Load(Chat* chat,
                        const GURL& url,
                        const std::string& headers) {
  content::NavigationController::LoadURLParams load(url);
  load.transition_type = ui::PAGE_TRANSITION_AUTO_TOPLEVEL;
  load.extra_headers = headers;
  chat->contents->GetController().LoadURLWithParams(load);
}

void ArclaAiPanel::FollowSpace() {
  const std::vector<arcla::Space> spaces = Spaces();
  const std::string active_id = arcla::ActiveSpace(WindowId());
  auto find = [&](const std::string& id) -> const arcla::Space* {
    for (const arcla::Space& space : spaces) {
      if (space.id == id) {
        return &space;
      }
    }
    return nullptr;
  };
  const arcla::Space* active = find(active_id);
  // Spaces that are gone, or whose provider or logins changed, lose their
  // chat.
  for (auto it = chats_.begin(); it != chats_.end();) {
    const arcla::Space* space = find(it->first);
    if (!space || space->ai != it->second->provider ||
        space->logins != it->second->logins) {
      if (chat_view_->web_contents() == it->second->contents.get()) {
        chat_view_->SetWebContents(nullptr);
      }
      it = chats_.erase(it);
    } else {
      ++it;
    }
  }
  std::set<std::string> open = arcla::AiOpen(WindowId());
  if (std::erase_if(open, [&](const std::string& id) { return !find(id); })) {
    arcla::SetAiOpen(WindowId(), std::move(open));
    SaveOpen();
  }

  const bool is_open = active && IsOpen();
  // A question waiting for a provider is only for this space's panel while
  // it stays open.
  if (pending_ && (!is_open || pending_->first != active->id)) {
    pending_.reset();
  }
  Chat* chat = nullptr;
  if (is_open && arcla::AiProviderOf(active->ai)) {
    chat = ChatOf(*active, /*load=*/true);
  }
  if (chat) {
    UpdateWhere(chat);
  }
  content::WebContents* shown = chat ? chat->contents.get() : nullptr;
  if (chat_view_->web_contents() != shown) {
    chat_view_->SetWebContents(shown);
  }
  chat_view_->SetVisible(chat && !chat->welcome);
  InvalidateLayout();
  browser_view_->InvalidateLayout();
  browser_view_->SchedulePaint();
  OnThemeChanged();
  Changed();
  if (client_) {
    client_->StateChanged();
  }
}

void ArclaAiPanel::Changed() {
  const bool open = IsOpen();
  const bool off = IsOff();
  if (open != was_open_ || off != was_off_) {
    was_open_ = open;
    was_off_ = off;
    changed_.Notify();
  }
}

base::CallbackListSubscription ArclaAiPanel::AddChangedCallback(
    base::RepeatingClosure callback) {
  return changed_.Add(std::move(callback));
}

void ArclaAiPanel::SetClient(Client* client) {
  client_ = client;
  if (client_) {
    client_->StateChanged();
  }
}

content::WebContents* ArclaAiPanel::ui_contents() {
  return ui_view_->GetWebContents();
}

content::WebContents* ArclaAiPanel::chat_contents() {
  Chat* chat = ActiveChat();
  return chat ? chat->contents.get() : nullptr;
}

bool ArclaAiPanel::CanAsk(content::WebContents* contents) const {
  return contents && contents->GetVisibleURL().SchemeIsHTTPOrHTTPS();
}

bool ArclaAiPanel::CanAskAbout(content::WebContents* contents) const {
  return contents && contents == browser_view_->GetActiveWebContents() &&
         !IsOff() && CanAsk(contents);
}

std::string ArclaAiPanel::ProviderName() const {
  const std::optional<arcla::Space> space = ActiveSpace();
  const arcla::AiProvider* provider =
      space ? arcla::AiProviderOf(space->ai) : nullptr;
  return provider ? provider->name : "AI";
}

ArclaAiPanel::State ArclaAiPanel::GetState() {
  State state;
  const std::optional<arcla::Space> space = ActiveSpace();
  if (!space) {
    return state;
  }
  state.provider = arcla::AiProviderOf(space->ai);
  state.space_name = space->name;
  state.color = space->color;
  Chat* chat = ActiveChat();
  state.welcome = state.provider && chat && chat->welcome;
  content::WebContents* page = browser_view_->GetActiveWebContents();
  state.can_ask = CanAsk(page);
  if (state.can_ask) {
    state.title = std::u16string(
        base::TrimWhitespace(page->GetTitle(), base::TRIM_ALL));
    if (state.title.empty()) {
      state.title = base::UTF8ToUTF16(page->GetVisibleURL().spec());
    }
    state.has_selection = !Selection(page).empty();
  }
  if (chat) {
    state.where = chat->where;
    state.where_secure = chat->where_secure;
  }
  return state;
}

void ArclaAiPanel::UpdateWhere(Chat* chat) {
  const arcla::AiProvider* provider = arcla::AiProviderOf(chat->provider);
  if (!provider) {
    return;
  }
  const GURL url = chat->contents->GetLastCommittedURL();
  const GURL home = arcla::AiUrl(
      browser_view_->browser()->GetProfile()->GetPrefs(), *provider);
  static const base::NoDestructor<re2::RE2> sign_in(
      "(?i)(^|/)(log-?in|sign-?in|auth|oauth)([/?#.]|$)");
  const std::string host = HostOf(url);
  std::string rest(url.path());
  if (url.has_query()) {
    rest += "?" + std::string(url.query());
  }
  if (url.has_ref()) {
    rest += "#" + std::string(url.ref());
  }
  // A page with no host (blob:, data:) is never the provider's own: its
  // address shows too.
  const bool blank = url.is_empty() || url.IsAboutBlank();
  const bool show = !blank && (host.empty() || host != HostOf(home) ||
                               re2::RE2::PartialMatch(rest, *sign_in));
  // Signing in, or a page of another site: the provider's page is what the
  // person needs to see.
  if (show && chat->welcome) {
    chat->welcome = false;
    if (chat_view_->web_contents() == chat->contents.get()) {
      chat_view_->SetVisible(true);
      InvalidateLayout();
    }
  }
  std::string text;
  if (show) {
    const std::string path(url.path());
    text = host.empty() ? url.spec().substr(0, 80)
                        : host + (path != "/" ? path : std::string());
  }
  chat->where = text;
  chat->where_secure = show && url.SchemeIs(url::kHttpsScheme);
}

void ArclaAiPanel::ChatNavigated(content::WebContents* contents,
                                 bool new_page) {
  Chat* chat = ChatFor(contents);
  if (!chat) {
    return;
  }
  if (new_page && !chat->prompt.empty()) {
    chat->prompt_page_here = true;
  }
  UpdateWhere(chat);
  if (chat == ActiveChat() && client_) {
    client_->StateChanged();
  }
}

void ArclaAiPanel::Choose(const std::string& id) {
  if (!id.empty() && id != "none" && !arcla::AiProviderOf(id)) {
    return;
  }
  const std::optional<arcla::Space> space = ActiveSpace();
  if (!space) {
    return;
  }
  std::optional<std::pair<std::string, arcla::AiRequest>> pending =
      std::move(pending_);
  pending_.reset();
  if (id == "none") {
    std::set<std::string> open = arcla::AiOpen(WindowId());
    open.erase(space->id);
    arcla::SetAiOpen(WindowId(), std::move(open));
    SaveOpen();
    pending.reset();
  }
  SetSpaceProvider(space->id, id);
  FollowSpace();
  // A question asked before the provider was chosen goes to it now.
  if (pending && pending->first == space->id && arcla::AiProviderOf(id) &&
      IsOpen()) {
    if (const std::optional<arcla::Space> now = ActiveSpace()) {
      Send(*now, pending->second);
    }
  }
}

void ArclaAiPanel::Ask(const std::string& kind,
                       const std::u16string& question,
                       const std::u16string& text) {
  const std::optional<arcla::Space> space = ActiveSpace();
  if (!space) {
    return;
  }
  content::WebContents* page = browser_view_->GetActiveWebContents();
  arcla::AiRequest request;
  request.kind = kind;
  request.question =
      std::u16string(base::TrimWhitespace(question, base::TRIM_ALL));
  request.text = std::u16string(base::TrimWhitespace(text, base::TRIM_ALL));
  if (kind == "question") {
    request.text = request.question;
    request.question.clear();
  } else {
    if (!CanAsk(page)) {
      return;
    }
    request.title = page->GetTitle();
    request.url = page->GetVisibleURL().spec();
  }
  if ((kind == "explain" || kind == "selection") && request.text.empty()) {
    request.text = Selection(page);
  }
  if (kind == "summarize" || kind == "page") {
    page->GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
        kPageTextScript,
        base::BindOnce(&ArclaAiPanel::AskWith, weak_factory_.GetWeakPtr(),
                       space->id, std::move(request)),
        ISOLATED_WORLD_ID_CHROME_INTERNAL);
    return;
  }
  AskNow(space->id, std::move(request));
}

void ArclaAiPanel::AskWith(const std::string& space_id,
                           arcla::AiRequest request,
                           base::Value page_text) {
  if (arcla::ActiveSpace(WindowId()) != space_id) {
    return;  // the space changed while the page was being read
  }
  if (page_text.is_string()) {
    request.text = std::u16string(base::TrimWhitespace(
        base::UTF8ToUTF16(page_text.GetString()), base::TRIM_ALL));
  }
  AskNow(space_id, std::move(request));
}

void ArclaAiPanel::AskNow(const std::string& space_id,
                          arcla::AiRequest request) {
  if (request.text.empty() && request.kind != "summarize" &&
      request.kind != "page") {
    return;
  }
  std::optional<arcla::Space> space = ActiveSpace();
  if (!space || space->id != space_id) {
    return;
  }
  if (space->ai == "none") {
    SetSpaceProvider(space->id, std::string());
  }
  std::set<std::string> open = arcla::AiOpen(WindowId());
  open.insert(space->id);
  arcla::SetAiOpen(WindowId(), std::move(open));
  SaveOpen();
  FollowSpace();
  space = ActiveSpace();
  if (!space || !IsOpen()) {
    return;
  }
  if (!arcla::AiProviderOf(space->ai)) {
    // Sent once this space's provider is chosen.
    pending_ = std::make_pair(space->id, std::move(request));
    return;
  }
  Send(*space, request);
}

void ArclaAiPanel::Send(const arcla::Space& space,
                        const arcla::AiRequest& request) {
  const arcla::AiProvider* provider = arcla::AiProviderOf(space.ai);
  Chat* chat = ChatOf(space, /*load=*/false);
  if (!provider || !chat) {
    return;
  }
  const std::u16string prompt = arcla::AiPrompt(request, provider->max);
  GURL url = arcla::AiUrl(browser_view_->browser()->GetProfile()->GetPrefs(),
                          *provider);
  std::string headers;
  if (provider->send == arcla::AiSend::kHeader) {
    headers = std::string(provider->header) + ": " +
              base::EscapeAllExceptUnreserved(base::UTF16ToUTF8(prompt));
  } else if (provider->send == arcla::AiSend::kQuery) {
    url = net::AppendOrReplaceQueryParameter(url, "q",
                                             base::UTF16ToUTF8(prompt));
  }
  chat->welcome = false;
  chat->prompt.clear();
  if (provider->send == arcla::AiSend::kSubmit) {
    // Only into a page of the provider's own origin, only the latest
    // question, and never into the page that was there before.
    chat->prompt = prompt;
    chat->prompt_origin = url::Origin::Create(url);
    chat->prompt_at = base::TimeTicks::Now();
    chat->prompt_page_here = false;
    if (!submit_timer_.IsRunning()) {
      submit_timer_.Start(FROM_HERE, base::Milliseconds(100), this,
                          &ArclaAiPanel::TrySubmit);
    }
  }
  Load(chat, url, headers);
  FollowSpace();
  if (chat_view_->web_contents() == chat->contents.get()) {
    chat_view_->RequestFocus();
  }
}

void ArclaAiPanel::TrySubmit() {
  bool waiting = false;
  for (auto& [id, chat] : chats_) {
    if (chat->prompt.empty()) {
      continue;
    }
    if (base::TimeTicks::Now() - chat->prompt_at > kSubmitFor) {
      chat->prompt.clear();
      continue;
    }
    content::RenderFrameHost* frame = chat->contents->GetPrimaryMainFrame();
    if (!chat->prompt_page_here || chat->contents->IsLoading() || !frame ||
        !frame->GetLastCommittedOrigin().IsSameOriginWith(
            chat->prompt_origin)) {
      waiting = true;
      continue;
    }
    std::string text;
    base::EscapeJSONString(chat->prompt, /*put_in_quotes=*/true, &text);
    // The script is a function: called with the question.
    const std::string script =
        std::string(kSubmitScript) + "(" + text + ")";
    chat->prompt.clear();
    frame->ExecuteJavaScriptInIsolatedWorld(base::UTF8ToUTF16(script),
                                            base::DoNothing(),
                                            ISOLATED_WORLD_ID_CHROME_INTERNAL);
  }
  if (!waiting) {
    submit_timer_.Stop();
  }
}

void ArclaAiPanel::NewChat() {
  const std::optional<arcla::Space> space = ActiveSpace();
  const arcla::AiProvider* provider =
      space ? arcla::AiProviderOf(space->ai) : nullptr;
  if (!provider) {
    return;
  }
  Chat* chat = ChatOf(*space, /*load=*/false);
  chat->prompt.clear();
  Load(chat,
       arcla::AiUrl(browser_view_->browser()->GetProfile()->GetPrefs(),
                    *provider),
       std::string());
  chat->welcome = true;
  chat->where.clear();
  chat_view_->SetVisible(false);
  InvalidateLayout();
  ui_view_->RequestFocus();
  if (client_) {
    client_->StateChanged();
    client_->FocusInput();
  }
}

void ArclaAiPanel::OpenInTab() {
  // The conversation in a tab of its own; the panel stays as it is.
  content::WebContents* chat = chat_contents();
  const GURL url = chat ? chat->GetLastCommittedURL() : GURL();
  if (!url.SchemeIsHTTPOrHTTPS()) {
    return;
  }
  NavigateParams params(browser_view_->browser(), url,
                        ui::PAGE_TRANSITION_LINK);
  params.disposition = WindowOpenDisposition::kNewForegroundTab;
  Navigate(&params);
}

void ArclaAiPanel::ShowProviderMenu(const gfx::Point& at) {
  menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  int command = kFirstProviderCommand;
  for (const arcla::AiProvider& provider : arcla::AiProviders()) {
    menu_model_->AddRadioItem(command++, base::UTF8ToUTF16(provider.name), 1);
  }
  menu_model_->AddSeparator(ui::NORMAL_SEPARATOR);
  menu_model_->AddRadioItem(kNoAiCommand, u"No AI in this space", 1);
  gfx::Point on_screen = at;
  views::View::ConvertPointToScreen(ui_view_, &on_screen);
  menu_runner_ = std::make_unique<views::MenuRunner>(
      menu_model_.get(), views::MenuRunner::CONTEXT_MENU);
  menu_runner_->RunMenuAt(GetWidget(), nullptr,
                          gfx::Rect(on_screen, gfx::Size()),
                          views::MenuAnchorPosition::kTopLeft,
                          ui::mojom::MenuSourceType::kMouse);
}

bool ArclaAiPanel::IsCommandIdChecked(int command_id) const {
  const std::optional<arcla::Space> space = ActiveSpace();
  if (!space) {
    return false;
  }
  if (command_id == kNoAiCommand) {
    return space->ai == "none";
  }
  const size_t index = command_id - kFirstProviderCommand;
  return index < arcla::AiProviders().size() &&
         space->ai == arcla::AiProviders()[index].id;
}

void ArclaAiPanel::ExecuteCommand(int command_id, int event_flags) {
  if (command_id == kNoAiCommand) {
    Choose("none");
    return;
  }
  const size_t index = command_id - kFirstProviderCommand;
  if (index < arcla::AiProviders().size()) {
    Choose(arcla::AiProviders()[index].id);
  }
}

void ArclaAiPanel::SetHeadHeight(int height) {
  height = std::clamp(height, 40, 160);
  if (height != head_height_) {
    head_height_ = height;
    InvalidateLayout();
  }
}

void ArclaAiPanel::Refresh() {
  if (client_) {
    client_->StateChanged();
  }
  // The page says what is selected in it (the browser hears of a selection
  // only while the page has the keyboard).
  content::WebContents* page = browser_view_->GetActiveWebContents();
  if (CanAsk(page)) {
    page->GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
        u"String(getSelection())",
        base::BindOnce(&ArclaAiPanel::GotSelection,
                       weak_factory_.GetWeakPtr(), page->GetWeakPtr()),
        ISOLATED_WORLD_ID_CHROME_INTERNAL);
  }
}

void ArclaAiPanel::GotSelection(base::WeakPtr<content::WebContents> page,
                                base::Value text) {
  selection_page_ = page;
  selection_ = text.is_string()
                   ? std::u16string(base::TrimWhitespace(
                         base::UTF8ToUTF16(text.GetString()), base::TRIM_ALL))
                   : std::u16string();
  if (client_) {
    client_->StateChanged();
  }
}

std::u16string ArclaAiPanel::Selection(content::WebContents* page) const {
  if (!page) {
    return std::u16string();
  }
  if (content::RenderWidgetHostView* view = page->GetRenderWidgetHostView()) {
    const std::u16string text(
        base::TrimWhitespace(view->GetSelectedText(), base::TRIM_ALL));
    if (!text.empty()) {
      return text;
    }
  }
  return selection_page_.get() == page ? selection_ : std::u16string();
}

void ArclaAiPanel::Layout(PassKey) {
  gfx::Rect card = GetLocalBounds();
  card.Inset(gfx::Insets::TLBR(0, kGap, 0, 0));
  card_->SetBoundsRect(card);
  const gfx::Rect all(card.size());
  const bool chat = chat_view_->GetVisible();
  const int head = std::min(head_height_, all.height());
  ui_view_->SetBoundsRect(chat ? gfx::Rect(0, 0, all.width(), head) : all);
  ui_view_->holder()->SetNativeViewCornerRadii(
      chat ? gfx::RoundedCornersF(kRadius, kRadius, 0, 0)
           : gfx::RoundedCornersF(kRadius));
  chat_view_->SetBoundsRect(
      gfx::Rect(0, head, all.width(), all.height() - head));
  chat_view_->holder()->SetNativeViewCornerRadii(
      gfx::RoundedCornersF(0, 0, kRadius, kRadius));
  border_->SetBoundsRect(all);
}

void ArclaAiPanel::OnThemeChanged() {
  views::View::OnThemeChanged();
  if (!GetWidget()) {
    return;
  }
  const bool dark = IsDarkWidget(GetWidget());
  const SkColor card = dark ? kCardDark : kCardLight;
  card_->SetBackground(views::CreateSolidBackground(card));
  // Dark spaces get a border; light ones a hairline where the space is
  // nearly as pale as the card.
  SkColor line = SK_ColorTRANSPARENT;
  if (dark) {
    line = color_utils::AlphaBlend(SK_ColorWHITE, card, 0.14f);
  } else {
    const ArclaWindowLook look =
        ArclaWindowLook::For(browser_view_->browser(), GetWidget());
    if (color_utils::GetContrastRatio(look.bg1, card) < 1.25f &&
        color_utils::GetContrastRatio(look.bg2, card) < 1.25f) {
      line = color_utils::AlphaBlend(SK_ColorBLACK, card, 0.11f);
    }
  }
  static_cast<AiBorder*>(border_.get())->SetColor(line);
}

ui::Cursor ArclaAiPanel::GetCursor(const ui::MouseEvent& event) {
  return ui::mojom::CursorType::kEastWestResize;
}

bool ArclaAiPanel::OnMousePressed(const ui::MouseEvent& event) {
  if (!event.IsOnlyLeftMouseButton()) {
    return false;
  }
  drag_ = std::make_pair(Width(), event.root_location().x());
  return true;
}

bool ArclaAiPanel::OnMouseDragged(const ui::MouseEvent& event) {
  if (!drag_) {
    return false;
  }
  // Wider to the left.
  drag_width_ = drag_->first + drag_->second - event.root_location().x();
  browser_view_->InvalidateLayout();
  return true;
}

void ArclaAiPanel::OnMouseReleased(const ui::MouseEvent& event) {
  if (!drag_) {
    return;
  }
  drag_width_ = drag_->first + drag_->second - event.root_location().x();
  const int width = Width();
  drag_.reset();
  drag_width_.reset();
  browser_view_->browser()->GetProfile()->GetPrefs()->SetInteger(
      arcla::kAiWidthPref, width);
  browser_view_->InvalidateLayout();
}

void ArclaAiPanel::OnMouseCaptureLost() {
  drag_.reset();
  drag_width_.reset();
  browser_view_->InvalidateLayout();
}

bool ArclaAiPanel::HandleContextMenu(
    content::RenderFrameHost& render_frame_host,
    const content::ContextMenuParams& params) {
  // Arcla's own header and start have no Back / Reload / Inspect menu; the
  // provider's page has the browser's.
  return content::WebContents::FromRenderFrameHost(&render_frame_host) ==
         ui_view_->GetWebContents();
}

content::WebContents* ArclaAiPanel::OpenURLFromTab(
    content::WebContents* source,
    const content::OpenURLParams& params,
    base::OnceCallback<void(content::NavigationHandle&)>
        navigation_handle_callback) {
  if (source == ui_view_->GetWebContents()) {
    return nullptr;
  }
  // Links open inside the chat; what asks for a tab or a window of its own
  // gets one in this window.
  if (params.disposition == WindowOpenDisposition::kCurrentTab) {
    content::NavigationController::LoadURLParams load(params);
    source->GetController().LoadURLWithParams(load);
    return source;
  }
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->OpenURLFromTab(nullptr, params, std::move(navigation_handle_callback));
}

content::WebContents* ArclaAiPanel::AddNewContents(
    content::WebContents* source,
    std::unique_ptr<content::WebContents> new_contents,
    const GURL& target_url,
    WindowOpenDisposition disposition,
    const blink::mojom::WindowFeatures& window_features,
    bool user_gesture,
    bool* was_blocked) {
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->AddNewContents(nullptr, std::move(new_contents), target_url,
                       disposition, window_features, user_gesture,
                       was_blocked);
}

content::KeyboardEventProcessingResult ArclaAiPanel::PreHandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  // The window's own keys (Ctrl+T, Ctrl+Alt+X...) as from a tab.
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->PreHandleKeyboardEvent(source, event);
}

bool ArclaAiPanel::HandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->HandleKeyboardEvent(source, event);
}

void ArclaAiPanel::NavigationStateChanged(
    content::WebContents* source,
    content::InvalidateTypes changed_flags) {
  ChatNavigated(source, false);
}

void ArclaAiPanel::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (selection.active_tab_changed() && client_ && IsOpen()) {
    client_->StateChanged();
  }
}

void ArclaAiPanel::OnTabChangedAt(tabs::TabInterface* tab,
                                  TabChangeType change_type) {
  if (client_ && IsOpen() && tab &&
      tab->GetContents() == browser_view_->GetActiveWebContents()) {
    client_->StateChanged();
  }
}

BEGIN_METADATA(ArclaAiPanel)
END_METADATA
