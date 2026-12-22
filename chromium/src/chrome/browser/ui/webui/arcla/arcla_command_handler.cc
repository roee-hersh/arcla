// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_command_handler.h"

#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/ui/webui/arcla/arcla_space_history.h"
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
#include "base/strings/string_util.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/views/frame/arcla_ai_panel.h"  // nogncheck
#include "chrome/browser/ui/views/frame/arcla_peek_view.h"  // nogncheck
#include "third_party/re2/src/re2/re2.h"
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
  rows_.clear();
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
  rows_.clear();
  // History per space (arcla_space_history.h): what this space may suggest
  // from the pages and searches of before.
  const arcla::SpaceHistory* history =
      arcla::SpaceHistory::For(browser_->GetProfile());
  const std::string space = arcla::ActiveSpace(browser_->GetSessionID().id());
  auto from_elsewhere = [&](const AutocompleteMatch& match) {
    if (!history || match.has_tab_match.value_or(false)) {
      return false;
    }
    switch (match.type) {
      case omnibox::AutocompleteMatchType::kHistoryUrl:
      case omnibox::AutocompleteMatchType::kHistoryTitle:
      case omnibox::AutocompleteMatchType::kHistoryBody:
      case omnibox::AutocompleteMatchType::kHistoryKeyword:
      case omnibox::AutocompleteMatchType::kNavsuggestPersonalized:
      case omnibox::AutocompleteMatchType::kHistoryCluster:
      case omnibox::AutocompleteMatchType::kHistoryEmbeddings:
      case omnibox::AutocompleteMatchType::kHistoryEmbeddingsAnswer:
        return !history->AllowsPage(space, match.destination_url);
      case omnibox::AutocompleteMatchType::kSearchHistory:
      case omnibox::AutocompleteMatchType::kSearchSuggestPersonalized:
        return !history->AllowsSearch(space, match.contents);
      default:
        return false;
    }
  };
  int place = 0;
  for (const AutocompleteMatch& match : controller_->result()) {
    const int index = place++;
    if (from_elsewhere(match)) {
      continue;
    }
    rows_.push_back({.match = index, .ai_kind = "", .ai_text = u""});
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
  // The AI panel's rows (aiSetUpCommandBar in the Firefox build), second and
  // third in the list: "ask ..." sends the question; the start of
  // "summarize this page" or "ask about this page" offers that, for the page
  // being edited in the pill (not for a new tab).
  ArclaAiPanel* ai = ArclaAiPanel::For(browser_);
  const std::string typed(base::TrimWhitespaceASCII(
      base::UTF16ToUTF8(input_), base::TRIM_ALL));
  if (ai && !ai->IsOff() && typed.size() >= 3) {
    size_t at = std::min<size_t>(1, list.size());
    auto add = [&](const std::string& title, const std::string& kind,
                   const std::string& text) {
      auto row = arcla::mojom::Suggestion::New();
      row->kind = "ai";
      row->title.push_back(arcla::mojom::TextPiece::New(title, false));
      at = std::min(at, list.size());
      list.insert(list.begin() + at, std::move(row));
      rows_.insert(rows_.begin() + at,
                   {.match = -1,
                    .ai_kind = kind,
                    .ai_text = base::UTF8ToUTF16(text)});
      ++at;
    };
    const std::string low = base::ToLowerASCII(typed);
    std::string question;
    if (re2::RE2::FullMatch(typed, "(?i)ask\\s+(\\S.*)", &question) &&
        base::ToLowerASCII(question) != "about this page") {
      add("Ask " + ai->ProviderName() + ": " + question, "question", question);
    }
    content::WebContents* page =
        browser_->GetTabStripModel()->GetActiveWebContents();
    if (ai->CanAskAbout(page) && bar_ && !bar_->centered()) {
      if (std::string("summarize this page").starts_with(low)) {
        add("Summarize this page", "summarize", "");
      }
      if (std::string("ask about this page").starts_with(low)) {
        add("Ask about this page", "page", "");
      }
    }
  }
  page_->SuggestionsChanged(base::UTF16ToUTF8(input_), std::move(list));
}

void ArclaCommandHandler::Choose(const std::string& text,
                                 int32_t index,
                                 bool in_new_tab) {
  const std::u16string typed = base::UTF8ToUTF16(text);
  AutocompleteMatch match;
  const AutocompleteResult& result = controller_->result();
  const Row* row = index >= 0 && typed == input_ &&
                           static_cast<size_t>(index) < rows_.size()
                       ? &rows_[index]
                       : nullptr;
  if (row && !row->ai_kind.empty()) {
    // One of the AI panel's rows: asked, in the panel.
    const std::string kind = row->ai_kind;
    const std::u16string question = row->ai_text;
    controller_->Stop(AutocompleteStopReason::kInteraction);
    if (bar_) {
      bar_->Hide(/*refocus_page=*/true);
    }
    if (ArclaAiPanel* ai = ArclaAiPanel::For(browser_)) {
      ai->Ask(kind, question);
    }
    return;
  }
  if (row && row->match >= 0 &&
      static_cast<size_t>(row->match) < result.size()) {
    match = result.match_at(row->match);
  } else {
    // The text itself: an address is gone to, anything else is searched for.
    AutocompleteClassifierFactory::GetForProfile(browser_->GetProfile())
        ->Classify(typed, /*in_keyword_mode=*/false,
                   /*allow_exact_keyword_match=*/true,
                   metrics::OmniboxEventProto::OTHER, &match,
                   /*alternate_nav_url=*/nullptr);
  }
  // Opened for a new tab (Ctrl+T): what is chosen opens in one.
  const bool new_tab = bar_ && bar_->for_new_tab();
  controller_->Stop(AutocompleteStopReason::kInteraction);
  if (bar_) {
    bar_->Hide(/*refocus_page=*/true);
  }
  if (!match.destination_url.is_valid()) {
    return;
  }
  // With a Peek open, its page goes there (Ctrl+L edits its address).
  ArclaPeekView* peek = ArclaPeekView::For(browser_);
  if (!in_new_tab && !new_tab && peek && peek->IsOpen()) {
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
        in_new_tab || new_tab
            ? ui::mojom::WindowOpenDisposition::kNewForegroundTab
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
