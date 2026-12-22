// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_little_handler.h"

#include <algorithm>
#include <optional>
#include <utility>

#include "base/functional/bind.h"
#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/arcla/links.h"
#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/autocomplete/autocomplete_classifier_factory.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_little.h"
#include "chrome/common/webui_url_constants.h"
#include "components/omnibox/browser/autocomplete_classifier.h"
#include "components/omnibox/browser/autocomplete_match.h"
#include "components/prefs/pref_service.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/web_contents.h"
#include "third_party/metrics_proto/omnibox_event.pb.h"
#include "ui/base/mojom/menu_source_type.mojom.h"
#include "ui/color/color_provider_key.h"
#include "ui/gfx/geometry/point.h"
#include "ui/gfx/geometry/rect.h"
#include "ui/views/controls/menu/menu_runner.h"
#include "ui/views/view.h"
#include "ui/views/widget/widget.h"
#include "url/gurl.h"
#include "url/url_constants.h"

namespace {

// A page with nothing in it yet: the quick search's.
bool IsBlank(const GURL& url) {
  return url.is_empty() || url == GURL(url::kAboutBlankURL) ||
         url == GURL(chrome::kChromeUIArclaBlankURL);
}

}  // namespace

ArclaLittleHandler::ArclaLittleHandler(
    mojo::PendingReceiver<arcla::mojom::LittleHandler> receiver,
    mojo::PendingRemote<arcla::mojom::LittlePage> page,
    BrowserWindowInterface* browser,
    ArclaLittleBar* bar)
    : receiver_(this, std::move(receiver)),
      page_(std::move(page)),
      browser_(browser),
      bar_(bar) {
  browser_->GetTabStripModel()->AddObserver(this);
  Observe(browser_->GetTabStripModel()->GetActiveWebContents());
  prefs_.Init(browser_->GetProfile()->GetPrefs());
  prefs_.Add(arcla::kSpacesPref,
             base::BindRepeating(&ArclaLittleHandler::Send,
                                 base::Unretained(this)));
  // The main window went to another space.
  space_changed_ = arcla::AddActiveSpaceCallback(base::BindRepeating(
      [](ArclaLittleHandler* self, int window_id) { self->Send(); },
      base::Unretained(this)));
  Send();
}

ArclaLittleHandler::~ArclaLittleHandler() {
  menu_runner_.reset();
  browser_->GetTabStripModel()->RemoveObserver(this);
}

void ArclaLittleHandler::Go(const std::string& text) {
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetActiveWebContents();
  if (!contents) {
    return;
  }
  // What the address bar would do with the same text: an address is gone to,
  // anything else is searched for with the default search engine.
  AutocompleteMatch match;
  AutocompleteClassifierFactory::GetForProfile(browser_->GetProfile())
      ->Classify(base::UTF8ToUTF16(text), /*in_keyword_mode=*/false,
                 /*allow_exact_keyword_match=*/true,
                 metrics::OmniboxEventProto::INVALID_SPEC, &match,
                 /*alternate_nav_url=*/nullptr);
  if (!match.destination_url.is_valid() ||
      !match.destination_url.SchemeIsHTTPOrHTTPS()) {
    return;
  }
  contents->GetController().LoadURL(match.destination_url, content::Referrer(),
                                    match.transition, std::string());
  contents->Focus();
}

void ArclaLittleHandler::OpenIn(const std::string& space) {
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetActiveWebContents();
  BrowserWindowInterface* main =
      arcla_little::MainWindow(browser_->GetProfile());
  if (!contents || !main) {
    return;
  }
  // The window closes once its page is gone: nothing of this is used after.
  arcla::SendPage(main->GetSessionID().id(), contents, space);
}

void ArclaLittleHandler::ShowSpaces(int32_t x, int32_t y) {
  menu_model_ = std::make_unique<ui::SimpleMenuModel>(this);
  menu_spaces_.clear();
  for (const arcla::Space& space :
       arcla::LoadSpaces(browser_->GetProfile()->GetPrefs())) {
    menu_model_->AddItem(
        static_cast<int>(menu_spaces_.size()),
        u"Open in " +
            base::UTF8ToUTF16(space.name.empty() ? "Space" : space.name));
    menu_spaces_.push_back(space.id);
  }
  gfx::Point at(x, y);
  views::View::ConvertPointToScreen(bar_, &at);
  menu_runner_ = std::make_unique<views::MenuRunner>(
      menu_model_.get(), views::MenuRunner::CONTEXT_MENU);
  menu_runner_->RunMenuAt(bar_->GetWidget(), nullptr,
                          gfx::Rect(at, gfx::Size()),
                          views::MenuAnchorPosition::kTopRight,
                          ui::mojom::MenuSourceType::kMouse);
}

void ArclaLittleHandler::FocusPage() {
  if (content::WebContents* contents =
          browser_->GetTabStripModel()->GetActiveWebContents()) {
    contents->Focus();
  }
}

void ArclaLittleHandler::OnTabStripModelChanged(
    TabStripModel* tab_strip_model,
    const TabStripModelChange& change,
    const TabStripSelectionChange& selection) {
  content::WebContents* active = tab_strip_model->GetActiveWebContents();
  if (active != web_contents()) {
    Observe(active);
  }
  if (active) {
    Send();
  }
}

void ArclaLittleHandler::PrimaryPageChanged(content::Page& page) {
  Send();
}

void ArclaLittleHandler::DidFinishNavigation(
    content::NavigationHandle* handle) {
  if (handle->IsInPrimaryMainFrame()) {
    Send();
  }
}

void ArclaLittleHandler::ExecuteCommand(int command_id, int event_flags) {
  if (command_id >= 0 &&
      command_id < static_cast<int>(menu_spaces_.size())) {
    OpenIn(menu_spaces_[command_id]);
  }
}

void ArclaLittleHandler::Send() {
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetActiveWebContents();
  if (!contents) {
    return;
  }
  auto state = arcla::mojom::LittleState::New();
  const GURL url = contents->GetVisibleURL();
  state->empty = IsBlank(url);
  if (!state->empty) {
    state->url = url.spec();
    state->page_url = url.spec();
  }
  // The space on screen in the main window: its name on the button, its
  // colours and light or dark on the bar.
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  const std::vector<arcla::Space> spaces = arcla::LoadSpaces(prefs);
  BrowserWindowInterface* main =
      arcla_little::MainWindow(browser_->GetProfile());
  std::string id =
      main ? arcla::ActiveSpace(main->GetSessionID().id()) : std::string();
  if (id.empty()) {
    id = prefs->GetString(arcla::kActiveSpacePref);
  }
  auto here = std::ranges::find_if(
      spaces, [&](const arcla::Space& sp) { return sp.id == id; });
  if (here == spaces.end()) {
    here = spaces.begin();
  }
  state->has_main = main != nullptr;
  state->space_name = here->name;
  state->color = here->color;
  if (views::Widget* widget = bar_->GetWidget()) {
    std::optional<ui::ColorProviderKey::ColorMode> mode;
    if (here->mode == "dark") {
      mode = ui::ColorProviderKey::ColorMode::kDark;
    } else if (here->mode == "light") {
      mode = ui::ColorProviderKey::ColorMode::kLight;
    }
    widget->SetColorModeOverride(mode);
  }
  // The quick search: the address box takes the cursor, once.
  state->focus = arcla::TakeLittleQuick(browser_->GetSessionID().id());
  if (state->focus) {
    bar_->RequestFocus();
  }
  page_->StateChanged(std::move(state));
}
