// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_peek_view.h"

#include <string>
#include <utility>

#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "cc/paint/paint_flags.h"
#include "cc/paint/paint_shader.h"
#include "chrome/app/vector_icons/vector_icons.h"
#include "chrome/browser/arcla/logins.h"
#include "chrome/browser/arcla/shortcuts.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/arcla/tab_data.h"
#include "chrome/browser/favicon/favicon_utils.h"
#include "chrome/browser/password_manager/chrome_password_manager_client.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/autofill/autofill_client_provider.h"
#include "chrome/browser/ui/autofill/autofill_client_provider_factory.h"
#include "chrome/browser/ui/browser.h"
#include "chrome/browser/ui/browser_web_contents_delegate/browser_web_contents_delegate.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_window_background.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/multi_contents_view.h"
#include "chrome/browser/ui/web_modal/browser_window_modal_dialog_delegate.h"
#include "components/web_modal/web_contents_modal_dialog_manager.h"
#include "components/favicon/content/content_favicon_driver.h"
#include "components/input/native_web_keyboard_event.h"
#include "components/prefs/pref_service.h"
#include "components/url_formatter/url_formatter.h"
#include "components/vector_icons/vector_icons.h"
#include "content/public/browser/keyboard_event_processing_result.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/browser/navigation_entry.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/web_contents.h"
#include "content/public/common/referrer.h"
#include "net/base/registry_controlled_domains/registry_controlled_domain.h"
#include "third_party/blink/public/common/input/web_input_event.h"
#include "ui/base/metadata/metadata_impl_macros.h"
#include "ui/base/models/image_model.h"
#include "ui/compositor/layer.h"
#include "ui/events/keycodes/keyboard_codes.h"
#include "ui/gfx/canvas.h"
#include "ui/gfx/color_utils.h"
#include "ui/gfx/font_list.h"
#include "ui/gfx/image/image.h"
#include "ui/gfx/shadow_value.h"
#include "ui/gfx/skia_paint_util.h"
#include "ui/views/animation/animation_builder.h"
#include "ui/views/background.h"
#include "ui/views/controls/button/image_button.h"
#include "ui/views/controls/image_view.h"
#include "ui/views/controls/label.h"
#include "ui/views/controls/webview/webview.h"
#include "ui/views/layout/box_layout.h"
#include "ui/views/widget/widget.h"

namespace {

// The card: 56 in from the page's left and right, 28 from its top and bottom,
// corners 12; a bar 36 high, then the page.
constexpr int kSideInset = 56;
constexpr int kEndInset = 28;
constexpr float kCardRadius = 12.0f;
constexpr int kBarHeight = 36;
constexpr int kButtonSize = 28;
constexpr base::TimeDelta kOpen = base::Milliseconds(180);
constexpr base::TimeDelta kDimIn = base::Milliseconds(150);
constexpr base::TimeDelta kClose = base::Milliseconds(140);

bool IsDark(const ArclaWindowLook& look) {
  return color_utils::IsDark(look.bg1);
}

std::string SiteOf(const GURL& url) {
  std::string host(url.host());
  if (base::StartsWith(host, "www.")) {
    host = host.substr(4);
  }
  return host;
}

// One of the bar's three buttons: 28 x 28, corners 6, white at 62% (12% in a
// dark space) under the pointer.
class PeekButton : public views::ImageButton {
  METADATA_HEADER(PeekButton, views::ImageButton)

 public:
  PeekButton(PressedCallback callback, std::u16string name)
      : views::ImageButton(std::move(callback)) {
    SetPreferredSize(gfx::Size(kButtonSize, kButtonSize));
    SetImageHorizontalAlignment(ALIGN_CENTER);
    SetImageVerticalAlignment(ALIGN_MIDDLE);
    SetTooltipText(name);
    GetViewAccessibility().SetName(name);
  }

  void SetLook(const gfx::VectorIcon& icon, SkColor fg, bool dark) {
    dark_ = dark;
    SetImageModel(STATE_NORMAL, ui::ImageModel::FromVectorIcon(icon, fg, 16));
    SchedulePaint();
  }

  void OnPaintBackground(gfx::Canvas* canvas) override {
    if (GetState() == STATE_HOVERED || GetState() == STATE_PRESSED) {
      cc::PaintFlags flags;
      flags.setAntiAlias(true);
      flags.setColor(SkColorSetA(SK_ColorWHITE, dark_ ? 0.12f * 255
                                                      : 0.62f * 255));
      canvas->DrawRoundRect(GetLocalBounds(), 6, flags);
    }
  }

 private:
  bool dark_ = false;
};

BEGIN_METADATA(PeekButton)
END_METADATA

// The page behind, dimmed, and the card's soft shadow on it.
class PeekDim : public views::View {
  METADATA_HEADER(PeekDim, views::View)

 public:
  void SetColor(SkColor color) {
    color_ = color;
    SchedulePaint();
  }
  void SetCard(const gfx::Rect& card) {
    card_ = card;
    SchedulePaint();
  }

  void OnPaint(gfx::Canvas* canvas) override {
    canvas->DrawColor(color_);
    cc::PaintFlags flags;
    flags.setAntiAlias(true);
    flags.setColor(SK_ColorBLACK);
    flags.setLooper(gfx::CreateShadowDrawLooper(
        {gfx::ShadowValue(gfx::Vector2d(0, 8), 40,
                          SkColorSetA(SK_ColorBLACK, 0.28f * 255))}));
    canvas->DrawRoundRect(gfx::RectF(card_), kCardRadius, flags);
  }

 private:
  SkColor color_ = SK_ColorTRANSPARENT;
  gfx::Rect card_;
};

BEGIN_METADATA(PeekDim)
END_METADATA

}  // namespace

// The bar: the site's icon and host, the rest of the address in quiet text,
// and the three buttons, on the space's colours (bg1 to bg2 across).
class ArclaPeekView::Bar : public views::View {
  METADATA_HEADER(Bar, views::View)

 public:
  explicit Bar(ArclaPeekView* peek) {
    auto* layout = SetLayoutManager(std::make_unique<views::BoxLayout>(
        views::BoxLayout::Orientation::kHorizontal, gfx::Insets::TLBR(0, 12, 0, 4),
        4));
    layout->set_cross_axis_alignment(
        views::BoxLayout::CrossAxisAlignment::kCenter);
    icon_ = AddChildView(std::make_unique<views::ImageView>());
    icon_->SetImageSize(gfx::Size(16, 16));
    icon_->SetProperty(views::kMarginsKey, gfx::Insets::TLBR(0, 0, 0, 4));
    const gfx::FontList font = gfx::FontList().DeriveWithSizeDelta(
        12 - gfx::FontList().GetFontSize());
    host_ = AddChildView(std::make_unique<views::Label>());
    host_->SetFontList(font);
    rest_ = AddChildView(std::make_unique<views::Label>());
    rest_->SetFontList(font);
    rest_->SetHorizontalAlignment(gfx::ALIGN_LEFT);
    rest_->SetElideBehavior(gfx::ELIDE_TAIL);
    layout->SetFlexForView(rest_, 1);
    for (views::Label* label : {host_.get(), rest_.get()}) {
      label->SetAutoColorReadabilityEnabled(false);
      label->SetSubpixelRenderingEnabled(false);
    }
    split_ = AddChildView(std::make_unique<PeekButton>(
        base::BindRepeating(&ArclaPeekView::Keep, base::Unretained(peek), true),
        u"Open in split view"));
    keep_ = AddChildView(std::make_unique<PeekButton>(
        base::BindRepeating(&ArclaPeekView::Keep, base::Unretained(peek),
                            false),
        u"Open as tab"));
    close_ = AddChildView(std::make_unique<PeekButton>(
        base::BindRepeating(&ArclaPeekView::Close, base::Unretained(peek),
                            true),
        u"Close"));
  }

  void Update(content::WebContents* contents, bool can_split) {
    const GURL url = contents->GetVisibleURL();
    host_->SetText(base::UTF8ToUTF16(SiteOf(url)));
    std::string rest(url.path());
    if (url.has_query()) {
      rest += "?" + std::string(url.query());
    }
    rest_->SetText(rest == "/" ? std::u16string() : base::UTF8ToUTF16(rest));
    const auto* favicons =
        favicon::ContentFaviconDriver::FromWebContents(contents);
    gfx::Image image = favicons && favicons->FaviconIsValid()
                           ? favicons->GetFavicon()
                           : favicon::GetDefaultFavicon();
    icon_->SetImage(ui::ImageModel::FromImage(image));
    split_->SetVisible(can_split);
    // The page's own title, for those who read the bar aloud.
    host_->GetViewAccessibility().SetName(contents->GetTitle());
  }

  void SetLook(const ArclaWindowLook& look) {
    look_ = look;
    const bool dark = IsDark(look);
    host_->SetEnabledColor(look.fg);
    rest_->SetEnabledColor(SkColorSetA(look.fg, 0.62f * 255));
    split_->SetLook(kSplitSceneIcon, look.fg, dark);
    keep_->SetLook(kOpenInFullIcon, look.fg, dark);
    close_->SetLook(vector_icons::kCloseIcon, look.fg, dark);
    SchedulePaint();
  }

  void OnPaintBackground(gfx::Canvas* canvas) override {
    const SkPoint points[2] = {SkPoint::Make(0, 0),
                               SkPoint::Make(width(), 0)};
    const SkColor4f colours[2] = {SkColor4f::FromColor(look_.bg1),
                                  SkColor4f::FromColor(look_.bg2)};
    cc::PaintFlags flags;
    flags.setShader(cc::PaintShader::MakeLinearGradient(
        points, colours, nullptr, 2, SkTileMode::kClamp));
    canvas->DrawRect(gfx::RectF(GetLocalBounds()), flags);
  }

 private:
  ArclaWindowLook look_ = ArclaWindowLook::Default();
  raw_ptr<views::ImageView> icon_ = nullptr;
  raw_ptr<views::Label> host_ = nullptr;
  raw_ptr<views::Label> rest_ = nullptr;
  raw_ptr<PeekButton> split_ = nullptr;
  raw_ptr<PeekButton> keep_ = nullptr;
  raw_ptr<PeekButton> close_ = nullptr;
};

BEGIN_METADATA(ArclaPeekView, Bar)
END_METADATA

ArclaPeekView::ArclaPeekView(BrowserView* browser_view)
    : browser_view_(browser_view) {
  SetPaintToLayer();
  layer()->SetFillsBoundsOpaquely(false);
  SetVisible(false);

  // The page behind, dimmed: black at 32% (50% in a dark space). A click on
  // it closes the Peek (OnMousePressed).
  dim_ = AddChildView(std::make_unique<PeekDim>());
  dim_->SetPaintToLayer();
  dim_->layer()->SetFillsBoundsOpaquely(false);
  dim_->SetCanProcessEventsWithinSubtree(false);

  card_ = AddChildView(std::make_unique<views::View>());
  card_->SetPaintToLayer();
  card_->layer()->SetFillsBoundsOpaquely(false);
  card_->layer()->SetRoundedCornerRadius(gfx::RoundedCornersF(kCardRadius));
  card_->layer()->SetIsFastRoundedCorner(true);
  bar_ = card_->AddChildView(std::make_unique<Bar>(this));
  web_view_ = card_->AddChildView(
      std::make_unique<views::WebView>(browser_view->browser()->GetProfile()));
  web_view_->holder()->SetNativeViewCornerRadii(
      gfx::RoundedCornersF(0, 0, kCardRadius, kCardRadius));

  browser_view_->browser()->GetTabStripModel()->AddObserver(this);
}

ArclaPeekView::~ArclaPeekView() {
  web_view_->SetWebContents(nullptr);
  if (contents_) {
    contents_->SetDelegate(nullptr);
  }
}

// Another site as Arc counts it: another registrable domain, so
// mail.google.com and accounts.google.com (a sign-in) are one site.
// static
bool ArclaPeekView::OtherSite(const GURL& from, const GURL& to) {
  return !net::registry_controlled_domains::SameDomainOrHost(
      from, to,
      net::registry_controlled_domains::INCLUDE_PRIVATE_REGISTRIES);
}

// static
bool ArclaPeekView::Wants(BrowserWindowInterface* browser,
                          content::WebContents* source,
                          const GURL& url,
                          WindowOpenDisposition disposition,
                          bool keeps_opener) {
  if (!browser || !source ||
      browser->GetType() != BrowserWindowInterface::Type::TYPE_NORMAL ||
      !url.SchemeIsHTTPOrHTTPS()) {
    return false;
  }
  TabStripModel* model = browser->GetTabStripModel();
  const int index = model->GetIndexOfWebContents(source);
  if (index == TabStripModel::kNoTab) {
    return false;
  }
  if (disposition == WindowOpenDisposition::kNewWindow) {
    return true;
  }
  if (disposition != WindowOpenDisposition::kNewForegroundTab) {
    return false;
  }
  const bool kept_above = model->IsTabPinned(index) ||
                          arcla::TabData::IsPinnedRow(source) ||
                          model->GetTabGroupForTab(index).has_value();
  return kept_above &&
         browser->GetProfile()->GetPrefs()->GetBoolean(
             arcla::kPeekPinnedLinksPref) &&
         (keeps_opener || OtherSite(source->GetLastCommittedURL(), url));
}

// static
bool ArclaPeekView::WantsInPlace(content::WebContents* source,
                                 const GURL& url) {
  tabs::TabInterface* from = tabs::TabInterface::MaybeGetFromContents(source);
  BrowserView* view =
      from && from->GetBrowserWindowInterface()
          ? BrowserView::GetBrowserViewForBrowser(
                from->GetBrowserWindowInterface())
          : nullptr;
  if (!view || !OtherSite(source->GetLastCommittedURL(), url) ||
      source->GetLastCommittedURL().is_empty() ||
      !source->GetLastCommittedURL().SchemeIsHTTPOrHTTPS()) {
    return false;
  }
  return Wants(view->browser(), source, url,
               WindowOpenDisposition::kNewForegroundTab, false);
}

// static
ArclaPeekView* ArclaPeekView::For(BrowserWindowInterface* browser) {
  BrowserView* view =
      browser ? BrowserView::GetBrowserViewForBrowser(browser) : nullptr;
  return view && view->multi_contents_view()
             ? view->multi_contents_view()->arcla_peek_view()
             : nullptr;
}

content::WebContents* ArclaPeekView::Open(const GURL& url,
                                          tabs::TabInterface* over,
                                          const content::Referrer& referrer) {
  // Signed in as the page the link is on (arcla/logins.h).
  Profile* const profile = browser_view_->browser()->GetProfile();
  content::WebContents::CreateParams params(
      profile, arcla::LoginsSiteInstance(
                   profile,
                   over && over->GetContents()
                       ? arcla::LoginsOf(over->GetContents())
                       : std::string(),
                   url));
  std::unique_ptr<content::WebContents> contents =
      content::WebContents::Create(params);
  content::NavigationController::LoadURLParams load(url);
  load.referrer = referrer;
  load.transition_type = ui::PAGE_TRANSITION_LINK;
  contents->GetController().LoadURLWithParams(load);
  content::WebContents* raw = contents.get();
  Show(std::move(contents), over);
  return raw;
}

void ArclaPeekView::Adopt(std::unique_ptr<content::WebContents> contents,
                          tabs::TabInterface* over) {
  Show(std::move(contents), over);
}

void ArclaPeekView::Show(std::unique_ptr<content::WebContents> contents,
                         tabs::TabInterface* over) {
  const bool replacing = IsOpen();
  TakeContents();
  ++generation_;
  favicon::CreateContentFaviconDriverForWebContents(contents.get());
  AttachHelpers(contents.get());
  contents_ = std::move(contents);
  contents_->SetDelegate(this);
  Observe(contents_.get());
  over_ = over ? over->GetHandle() : tabs::TabHandle();
  web_view_->SetWebContents(contents_.get());
  UpdateLook();
  UpdateBar();
  SetVisible(true);
  InvalidateLayout();
  // Opening: the card fades in (180 ms) as the page behind dims (150 ms).
  if (!replacing) {
    dim_->layer()->SetOpacity(0.0f);
    card_->layer()->SetOpacity(0.0f);
    views::AnimationBuilder()
        .Once()
        .SetDuration(kDimIn)
        .SetOpacity(dim_->layer(), 1.0f)
        .At(base::TimeDelta())
        .SetDuration(kOpen)
        .SetOpacity(card_->layer(), 1.0f);
  }
  web_view_->RequestFocus();
  contents_->Focus();
  Changed();
}

// What a page in Peek needs of what a tab's page gets (tab_features.cc): the
// passkey window and other dialogs over the page (with no dialog manager a
// passkey request waits forever), and filling saved passwords and addresses.
// A page that came from a tab has them already; each Create is a no-op then,
// and when the page becomes a tab again the tab sets the dialog delegate.
void ArclaPeekView::AttachHelpers(content::WebContents* contents) {
  // Without a delegate a dialog would have nowhere to show (and crash), so
  // no manager then: the request fails as before instead.
  if (BrowserWindowModalDialogDelegate* const dialogs =
          BrowserWindowModalDialogDelegate::From(browser_view_->browser())) {
    web_modal::WebContentsModalDialogManager::CreateForWebContents(contents);
    web_modal::WebContentsModalDialogManager::FromWebContents(contents)
        ->SetDelegate(dialogs);
  }
  Profile* const profile = browser_view_->browser()->GetProfile();
  autofill::AutofillClientProvider& autofill_client_provider =
      autofill::AutofillClientProviderFactory::GetForProfile(profile);
  autofill_client_provider.CreateClientForWebContents(contents);
  if (!autofill_client_provider.uses_platform_autofill()) {
    ChromePasswordManagerClient::CreateForWebContents(contents);
  }
}

std::unique_ptr<content::WebContents> ArclaPeekView::TakeContents() {
  Observe(nullptr);
  web_view_->SetWebContents(nullptr);
  if (contents_) {
    contents_->SetDelegate(nullptr);
  }
  over_ = tabs::TabHandle();
  return std::move(contents_);
}

void ArclaPeekView::Close(bool animate) {
  if (!IsOpen()) {
    return;
  }
  const int generation = ++generation_;
  if (!animate) {
    TakeContents();
    SetVisible(false);
    Changed();
    return;
  }
  // The page stays shown while the card fades away, then goes.
  views::AnimationBuilder()
      .OnEnded(base::BindOnce(
          [](base::WeakPtr<ArclaPeekView> self, int generation) {
            if (self && self->generation_ == generation) {
              self->TakeContents();
              self->SetVisible(false);
              self->dim_->layer()->SetOpacity(1.0f);
              self->card_->layer()->SetOpacity(1.0f);
              self->Changed();
            }
          },
          weak_factory_.GetWeakPtr(), generation))
      .Once()
      .SetDuration(kClose)
      .SetOpacity(dim_->layer(), 0.0f)
      .SetOpacity(card_->layer(), 0.0f);
  // Nothing in it takes the pointer any more.
  SetCanProcessEventsWithinSubtree(false);
}

void ArclaPeekView::Keep(bool split) {
  tabs::TabInterface* over = over_.Get();
  if (!IsOpen() || !keeper_) {
    return;
  }
  ++generation_;
  keeping_ = true;
  std::unique_ptr<content::WebContents> contents = TakeContents();
  SetVisible(false);
  Changed();
  keeper_.Run(std::move(contents), over, split);
  keeping_ = false;
}

base::CallbackListSubscription ArclaPeekView::AddChangedCallback(
    base::RepeatingClosure callback) {
  return changed_.Add(std::move(callback));
}

void ArclaPeekView::Changed() {
  SetCanProcessEventsWithinSubtree(IsOpen());
  changed_.Notify();
}

gfx::Rect ArclaPeekView::CardBounds() const {
  gfx::Rect card = GetLocalBounds();
  card.Inset(gfx::Insets::VH(kEndInset, kSideInset));
  return card;
}

void ArclaPeekView::Layout(PassKey) {
  dim_->SetBoundsRect(GetLocalBounds());
  const gfx::Rect card = CardBounds();
  static_cast<PeekDim*>(dim_.get())->SetCard(card);
  card_->SetBoundsRect(card);
  bar_->SetBounds(0, 0, card.width(), kBarHeight);
  web_view_->SetBounds(0, kBarHeight, card.width(),
                       std::max(0, card.height() - kBarHeight));
}

bool ArclaPeekView::OnMousePressed(const ui::MouseEvent& event) {
  // A click on the dimmed page closes it.
  if (IsOpen() && !CardBounds().Contains(event.location())) {
    Close(true);
    return true;
  }
  return false;
}

void ArclaPeekView::OnThemeChanged() {
  views::View::OnThemeChanged();
  UpdateLook();
}

void ArclaPeekView::UpdateLook() {
  const ArclaWindowLook look =
      ArclaWindowLook::For(browser_view_->browser(), GetWidget());
  static_cast<PeekDim*>(dim_.get())
      ->SetColor(
          SkColorSetA(SK_ColorBLACK, IsDark(look) ? 0.5f * 255 : 0.32f * 255));
  bar_->SetLook(look);
}

void ArclaPeekView::UpdateBar() {
  if (!contents_) {
    return;
  }
  // No split button over a favorite.
  TabStripModel* model = browser_view_->browser()->GetTabStripModel();
  tabs::TabInterface* over = over_.Get();
  const int index = over ? model->GetIndexOfTab(over) : TabStripModel::kNoTab;
  bar_->Update(contents_.get(),
               index != TabStripModel::kNoTab && !model->IsTabPinned(index));
}

content::WebContents* ArclaPeekView::OpenURLFromTab(
    content::WebContents* source,
    const content::OpenURLParams& params,
    base::OnceCallback<void(content::NavigationHandle&)>
        navigation_handle_callback) {
  // Shift+click inside it: a new Peek in its place, over the same tab.
  if (params.disposition == WindowOpenDisposition::kNewWindow) {
    return Open(params.url, over_.Get(), params.referrer);
  }
  // Links open inside it.
  if (params.disposition == WindowOpenDisposition::kCurrentTab) {
    content::NavigationController::LoadURLParams load(params);
    contents_->GetController().LoadURLWithParams(load);
    return contents_.get();
  }
  // A link it sends to a new tab opens one, and the Peek closes.
  BrowserWindowInterface* browser = browser_view_->browser();
  content::WebContents* opened = BrowserWebContentsDelegate::From(browser)
                                     ->OpenURLFromTab(
                                         nullptr, params,
                                         std::move(navigation_handle_callback));
  Close(true);
  return opened;
}

content::WebContents* ArclaPeekView::AddNewContents(
    content::WebContents* source,
    std::unique_ptr<content::WebContents> new_contents,
    const GURL& target_url,
    WindowOpenDisposition disposition,
    const blink::mojom::WindowFeatures& window_features,
    bool user_gesture,
    bool* was_blocked) {
  if (disposition == WindowOpenDisposition::kNewWindow && user_gesture) {
    content::WebContents* raw = new_contents.get();
    Adopt(std::move(new_contents), over_.Get());
    return raw;
  }
  BrowserWindowInterface* browser = browser_view_->browser();
  content::WebContents* added =
      BrowserWebContentsDelegate::From(browser)->AddNewContents(
          nullptr, std::move(new_contents), target_url, disposition,
          window_features, user_gesture, was_blocked);
  Close(true);
  return added;
}

content::KeyboardEventProcessingResult ArclaPeekView::PreHandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  // The window's own keys (Ctrl+W, Ctrl+T...) as from a tab.
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->PreHandleKeyboardEvent(source, event);
}

bool ArclaPeekView::HandleKeyboardEvent(
    content::WebContents* source,
    const input::NativeWebKeyboardEvent& event) {
  if (event.GetType() == blink::WebInputEvent::Type::kRawKeyDown) {
    const int modifiers = event.GetModifiers();
    // Esc the page did not use closes it; Ctrl+Enter keeps it as a tab (or
    // the keys the shortcut editor gave them).
    const std::optional<arcla::Hit> hit = arcla::MatchShortcut(
        browser_view_->browser()->GetProfile()->GetPrefs(),
        {.key_code = static_cast<ui::KeyboardCode>(event.windows_key_code),
         .ctrl = !!(modifiers & blink::WebInputEvent::kControlKey),
         .alt = !!(modifiers & blink::WebInputEvent::kAltKey),
         .shift = !!(modifiers & blink::WebInputEvent::kShiftKey),
         .meta = !!(modifiers & blink::WebInputEvent::kMetaKey),
         .altgr = !!(modifiers & blink::WebInputEvent::kAltGrKey)},
        /*peek=*/true);
    if (hit && hit->id == "peekClose") {
      Close(true);
      return true;
    }
    if (hit && hit->id == "peekKeep") {
      Keep(false);
      return true;
    }
  }
  return BrowserWebContentsDelegate::From(browser_view_->browser())
      ->HandleKeyboardEvent(source, event);
}

void ArclaPeekView::NavigationStateChanged(
    content::WebContents* source,
    content::InvalidateTypes changed_flags) {
  UpdateBar();
  changed_.Notify();
}

void ArclaPeekView::CloseContents(content::WebContents* source) {
  Close(false);
}

void ArclaPeekView::DidFinishNavigation(content::NavigationHandle* handle) {
  if (handle->IsInPrimaryMainFrame()) {
    UpdateBar();
  }
}

void ArclaPeekView::TitleWasSet(content::NavigationEntry* entry) {
  UpdateBar();
}

void ArclaPeekView::DidUpdateFaviconURL(
    content::RenderFrameHost* render_frame_host,
    const std::vector<blink::mojom::FaviconURLPtr>& candidates,
      blink::mojom::FaviconUpdateReason reason) {
  UpdateBar();
}

void ArclaPeekView::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  if (!IsOpen() || keeping_) {
    return;
  }
  // Picking another tab closes it; so does closing the tab it is over.
  if (!over_.Get() ||
      tab_strip_model->GetIndexOfTab(over_.Get()) == TabStripModel::kNoTab) {
    Close(false);
    return;
  }
  if (selection.active_tab_changed()) {
    Close(true);
  }
}

BEGIN_METADATA(ArclaPeekView)
END_METADATA
