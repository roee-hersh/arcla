// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_command_handler.h"

#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/profiles/profile.h"
#include "components/prefs/pref_service.h"

#include <utility>
#include <vector>

#include "base/strings/escape.h"
#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/autocomplete/autocomplete_classifier_factory.h"
#include "chrome/browser/autocomplete/chrome_autocomplete_provider_client.h"
#include "chrome/browser/autocomplete/chrome_autocomplete_scheme_classifier.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/search_engines/template_url_service_factory.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/navigator/browser_navigator.h"
#include "chrome/browser/ui/navigator/browser_navigator_params.h"
#include "components/omnibox/browser/autocomplete_classifier.h"
#include "components/omnibox/browser/autocomplete_controller_config.h"
#include "components/omnibox/browser/autocomplete_input.h"
#include "components/omnibox/browser/autocomplete_match.h"
#include "components/omnibox/browser/autocomplete_result.h"
#include "components/search_engines/template_url.h"
#include "components/search_engines/template_url_service.h"
#include "chrome/browser/ui/views/frame/arcla_peek_view.h"  // nogncheck
#include "components/url_formatter/url_formatter.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/common/referrer.h"
#include "third_party/metrics_proto/omnibox_event.pb.h"
#include "ui/base/mojom/window_open_disposition.mojom.h"
#include "url/gurl.h"

namespace {

// A row's title in pieces, bold where it matches what was typed.
std::vector<arcla::mojom::TextPiecePtr> Pieces(
    const std::u16string& text,
    const ACMatchClassifications& classes) {
  std::vector<arcla::mojom::TextPiecePtr> pieces;
  if (classes.empty()) {
    pieces.push_back(
        arcla::mojom::TextPiece::New(base::UTF16ToUTF8(text), false));
    return pieces;
  }
  for (size_t i = 0; i < classes.size(); ++i) {
    const size_t from = std::min(classes[i].offset, text.size());
    const size_t to = i + 1 < classes.size()
                          ? std::min(classes[i + 1].offset, text.size())
                          : text.size();
    if (to <= from) {
      continue;
    }
    pieces.push_back(arcla::mojom::TextPiece::New(
        base::UTF16ToUTF8(text.substr(from, to - from)),
        (classes[i].style & ACMatchClassification::MATCH) != 0));
  }
  return pieces;
}

// The page's icon as the browser keeps it, without asking any server.
GURL IconFor(const GURL& page) {
  return GURL("chrome://favicon2/?size=16&scaleFactor=1x&pageUrl=" +
              base::EscapeQueryParamValue(page.spec(), /*use_plus=*/false) +
              "&allowGoogleServerFallback=0");
}

}  // namespace

ArclaCommandHandler::ArclaCommandHandler(
    mojo::PendingReceiver<arcla::mojom::CommandHandler> receiver,
    mojo::PendingRemote<arcla::mojom::CommandPage> page,
    BrowserWindowInterface* browser,
    ArclaCommandBar* bar)
    : receiver_(this, std::move(receiver)),
      page_(std::move(page)),
      browser_(browser),
      bar_(bar) {
  Profile* profile = browser_->GetProfile();
  controller_ = std::make_unique<AutocompleteController>(
      std::make_unique<ChromeAutocompleteProviderClient>(profile),
      AutocompleteControllerConfig{
          .provider_types = AutocompleteClassifier::DefaultOmniboxProviders()});
  controller_->AddObserver(this);
  if (bar_) {
    bar_->SetClient(this);
  }
}

ArclaCommandHandler::~ArclaCommandHandler() {
  controller_->RemoveObserver(this);
  if (bar_) {
    bar_->SetClient(nullptr);
  }
}

void ArclaCommandHandler::Open(bool centered, const std::string& text) {
  controller_->Stop(AutocompleteStopReason::kClobbered);
  input_.clear();
  // In the colours of the window's space.
  std::string color = "lavender";
  std::string mode = "auto";
  for (const arcla::Space& space :
       arcla::LoadSpaces(browser_->GetProfile()->GetPrefs())) {
    if (space.id == arcla::ActiveSpace(browser_->GetSessionID().id())) {
      color = space.color;
      mode = space.mode;
    }
  }
  page_->Open(centered, text, color, mode);
}

void ArclaCommandHandler::BarDestroying() {
  bar_ = nullptr;
}

void ArclaCommandHandler::Place(int x, int y, int width) {
  page_->Place(x, y, width);
}

void ArclaCommandHandler::Query(const std::string& text) {
  input_ = base::UTF8ToUTF16(text);
  if (input_.empty()) {
    controller_->Stop(AutocompleteStopReason::kClobbered);
    page_->SuggestionsChanged(text, {});
    return;
  }
  Profile* profile = browser_->GetProfile();
  AutocompleteInput input(input_, metrics::OmniboxEventProto::OTHER,
                          ChromeAutocompleteSchemeClassifier(profile));
  // What is typed stays as typed; the first row is what Enter does.
  input.set_prevent_inline_autocomplete(true);
  controller_->Start(input);
}

void ArclaCommandHandler::OnResultChanged(AutocompleteController* controller,
                                          bool default_match_changed) {
  std::u16string engine = u"Search";
  if (const TemplateURLService* urls =
          TemplateURLServiceFactory::GetForProfile(browser_->GetProfile())) {
    if (const TemplateURL* provider = urls->GetDefaultSearchProvider()) {
      engine = provider->short_name();
    }
  }
  std::vector<arcla::mojom::SuggestionPtr> list;
  for (const AutocompleteMatch& match : controller_->result()) {
    auto row = arcla::mojom::Suggestion::New();
    row->url = match.destination_url;
    if (AutocompleteMatch::IsSearchType(match.type)) {
      row->kind = "search";
      row->title = Pieces(match.contents, match.contents_class);
      row->detail = "Search with " + base::UTF16ToUTF8(engine);
    } else {
      const bool tab = match.has_tab_match.value_or(false);
      row->kind = tab ? "tab" : "page";
      // The page's title, with its address beside it; a page with no title
      // shows its address alone.
      if (!match.description.empty()) {
        row->title = Pieces(match.description, match.description_class);
        row->detail = base::UTF16ToUTF8(match.contents);
        row->detail_is_url = true;
      } else {
        row->title = Pieces(match.contents, match.contents_class);
      }
      if (tab) {
        row->detail = "Switch to Tab";
        row->detail_is_url = false;
      }
      row->icon = IconFor(match.destination_url);
    }
    list.push_back(std::move(row));
  }
  page_->SuggestionsChanged(base::UTF16ToUTF8(input_), std::move(list));
}

void ArclaCommandHandler::Choose(const std::string& text,
                                 int32_t index,
                                 bool in_new_tab) {
  const std::u16string typed = base::UTF8ToUTF16(text);
  AutocompleteMatch match;
  const AutocompleteResult& result = controller_->result();
  if (index >= 0 && typed == input_ &&
      static_cast<size_t>(index) < result.size()) {
    match = result.match_at(index);
  } else {
    // The text itself: an address is gone to, anything else is searched for.
    AutocompleteClassifierFactory::GetForProfile(browser_->GetProfile())
        ->Classify(typed, /*in_keyword_mode=*/false,
                   /*allow_exact_keyword_match=*/true,
                   metrics::OmniboxEventProto::OTHER, &match,
                   /*alternate_nav_url=*/nullptr);
  }
  controller_->Stop(AutocompleteStopReason::kInteraction);
  if (bar_) {
    bar_->Hide(/*refocus_page=*/true);
  }
  if (!match.destination_url.is_valid()) {
    return;
  }
  // With a Peek open, its page goes there (Ctrl+L edits its address).
  ArclaPeekView* peek = ArclaPeekView::For(browser_);
  if (!in_new_tab && peek && peek->IsOpen()) {
    peek->contents()->GetController().LoadURL(
        match.destination_url, content::Referrer(), match.transition,
        std::string());
    return;
  }
  NavigateParams params(browser_, match.destination_url, match.transition);
  if (match.has_tab_match.value_or(false) && !in_new_tab) {
    params.disposition = ui::mojom::WindowOpenDisposition::kSwitchToTab;
  } else {
    params.disposition =
        in_new_tab ? ui::mojom::WindowOpenDisposition::kNewForegroundTab
                   : ui::mojom::WindowOpenDisposition::kCurrentTab;
  }
  // The window is on screen already; it is not brought to the front.
  params.window_action = NavigateParams::WindowAction::kNoAction;
  Navigate(&params);
}

void ArclaCommandHandler::Dismiss(bool refocus_page) {
  controller_->Stop(AutocompleteStopReason::kInteraction);
  if (bar_) {
    bar_->Hide(refocus_page);
  }
}

void ArclaCommandHandler::SetBoxHeight(int32_t height) {
  if (bar_) {
    bar_->SetBoxHeight(height);
  }
}
