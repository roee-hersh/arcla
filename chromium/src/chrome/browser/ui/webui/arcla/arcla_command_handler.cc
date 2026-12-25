// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_command_handler.h"

#include "chrome/browser/arcla/spaces.h"
#include "chrome/browser/ui/webui/arcla/arcla_space_history.h"
#include "chrome/browser/profiles/profile.h"
#include "components/prefs/pref_service.h"

#include <array>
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
#include "components/split_tabs/split_tab_visual_data.h"
#include "components/tabs/public/split_tab_data.h"
#include "chrome/app/chrome_command_ids.h"
#include "chrome/browser/ui/browser_commands.h"
#include "chrome/browser/ui/views/frame/arcla_keys.h"  // nogncheck
#include "chrome/browser/ui/views/frame/browser_view.h"  // nogncheck
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "chrome/browser/arcla/shortcuts.h"
#include "chrome/browser/arcla/tab_data.h"
#include "base/strings/string_split.h"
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

// Arc's menu actions that its command bar finds as they are typed (the
// titles, and the second names after them, are those of Arc's MainMenu.nib),
// for what Arcla has. Each is a browser command, one of Arcla's shortcuts
// (arcla_keys::Run), a sidebar action (arcla::RunAction), or Copy URL as
// Markdown.
enum class How { kCommand, kKey, kSidebar, kMarkdown };
struct Action {
  const char* title;
  // Other names it is found by, "|" between them.
  const char* also;
  How how;
  int command;
  const char* id;
  // The icon in chrome://arcla/icons/.
  const char* icon;
};
constexpr auto kActions = std::to_array<Action>({
    {"New Tab", "", How::kCommand, IDC_NEW_TAB, "", "new-tab"},
    {"New Window", "Create Window", How::kCommand, IDC_NEW_WINDOW, "", "plus"},
    {"New Incognito Window", "Private Window", How::kCommand,
     IDC_NEW_INCOGNITO_WINDOW, "", "security"},
    {"New Little Arcla Window",
     "Quick Lookup|Mini Window|Floating Window|Little Arc", How::kKey, 0,
     "littleArc", "plus"},
    {"New Space", "Create New Space", How::kSidebar, 0, "newSpace",
     "new-space"},
    {"New Profile", "Create a New Profile", How::kSidebar, 0, "newProfile",
     "plus"},
    {"Change Profile", "Switch Profile|Move Space to Profile", How::kSidebar,
     0, "changeProfile", "edit"},
    {"Profiles", "Profile Settings|Manage Profiles", How::kSidebar, 0,
     "profiles", "settings"},
    {"New Folder", "", How::kSidebar, 0, "newFolder", "folder"},
    {"New Boost", "", How::kSidebar, 0, "boost", "boost"},
    {"Capture", "Screenshot|Snapshot|Cut Out", How::kKey, 0, "capture",
     "camera"},
    {"Add Split View", "", How::kSidebar, 0, "newSplit", "split"},
    {"Separate Page from Split View", "Close Split View", How::kSidebar, 0,
     "separateSplit", "split"},
    {"Close this Split Pane", "Close Split View Pane", How::kSidebar, 0,
     "closeSplitPane", "close"},
    {"Convert to Horizontal Split View", "Flip Split View", How::kSidebar, 0,
     "splitStacked", "split"},
    {"Convert to Vertical Split View", "Flip Split View", How::kSidebar, 0,
     "splitSideBySide", "split"},
    {"Next Space", "Focus Next Space", How::kKey, 0, "nextSpace", "forward"},
    {"Previous Space", "Focus Previous Space", How::kKey, 0, "previousSpace",
     "back"},
    {"Rename Space", "Edit Theme", How::kSidebar, 0, "editSpace", "edit"},
    {"Next Tab", "", How::kCommand, IDC_SELECT_NEXT_TAB, "", "forward"},
    {"Previous Tab", "", How::kCommand, IDC_SELECT_PREVIOUS_TAB, "", "back"},
    {"Copy URL", "Copy Link", How::kKey, 0, "copyLink", "link"},
    {"Copy URL as Markdown", "", How::kMarkdown, 0, "", "link"},
    {"Pin Tab", "", How::kSidebar, 0, "pin", "plus"},
    {"Unpin Tab", "", How::kSidebar, 0, "pin", "close"},
    {"Reset Tab to Original URL", "Back to Pinned URL", How::kSidebar, 0,
     "resetTab", "undo"},
    {"Reload Page", "Refresh the Page", How::kCommand, IDC_RELOAD, "",
     "reload"},
    {"Force Refresh the Page", "Hard Reload", How::kCommand,
     IDC_RELOAD_BYPASSING_CACHE, "", "reload"},
    {"Stop Loading", "", How::kCommand, IDC_STOP, "", "close"},
    {"Go Back", "", How::kCommand, IDC_BACK, "", "back"},
    {"Go Forward", "", How::kCommand, IDC_FORWARD, "", "forward"},
    {"Reopen Closed Tab", "Restore Last Closed Tab", How::kCommand,
     IDC_RESTORE_TAB, "", "undo"},
    {"Duplicate", "Duplicate Tab", How::kCommand, IDC_DUPLICATE_TAB, "",
     "new-tab"},
    {"Archive Tab", "Close Tab", How::kSidebar, 0, "archiveTab", "close"},
    {"Clear Unpinned Tabs", "", How::kSidebar, 0, "clear", "delete"},
    {"Collapse All Folders", "", How::kSidebar, 0, "collapseFolders",
     "folder"},
    {"Expand All Folders", "", How::kSidebar, 0, "expandFolders", "folder"},
    {"View Archive", "Archive", How::kSidebar, 0, "archive", "history"},
    {"View Downloads", "Downloads", How::kSidebar, 0, "downloads",
     "downloads"},
    {"View History", "History", How::kCommand, IDC_SHOW_HISTORY, "",
     "history"},
    {"Preferences", "Settings", How::kCommand, IDC_OPTIONS, "", "settings"},
    {"Manage Extensions", "Extensions", How::kCommand, IDC_MANAGE_EXTENSIONS,
     "", "extension"},
    {"Toggle Sidebar", "Hide Sidebar|Show Sidebar", How::kKey, 0, "sidebar",
     "sidebar-expanded"},
    {"Developer Tools", "", How::kCommand, IDC_DEV_TOOLS, "", "settings"},
    {"JavaScript Console", "", How::kCommand, IDC_DEV_TOOLS_CONSOLE, "",
     "settings"},
    {"Inspect Elements", "", How::kCommand, IDC_DEV_TOOLS_INSPECT, "",
     "settings"},
    {"View Source", "", How::kCommand, IDC_VIEW_SOURCE, "", "settings"},
    {"Open Task Manager", "", How::kCommand, IDC_TASK_MANAGER, "", "settings"},
    {"Find", "Find in Page", How::kCommand, IDC_FIND, "", "search-glass"},
    {"Find Next", "", How::kCommand, IDC_FIND_NEXT, "", "search-glass"},
    {"Find Previous", "", How::kCommand, IDC_FIND_PREVIOUS, "",
     "search-glass"},
    {"Zoom In", "", How::kCommand, IDC_ZOOM_PLUS, "", "plus"},
    {"Zoom Out", "", How::kCommand, IDC_ZOOM_MINUS, "", "close"},
    {"Zoom to Actual Size", "Reset Zoom", How::kCommand, IDC_ZOOM_NORMAL, "",
     "search-glass"},
    {"Print", "Print Page", How::kCommand, IDC_PRINT, "", "settings"},
    {"Save Page As", "", How::kCommand, IDC_SAVE_PAGE, "", "downloads"},
    {"Cast", "", How::kCommand, IDC_ROUTE_MEDIA, "", "settings"},
    {"Toggle Full Screen", "Full Screen", How::kCommand, IDC_FULLSCREEN, "",
     "plus"},
    {"Switch to Dark Mode", "Dark", How::kSidebar, 0, "mode:dark", "settings"},
    {"Switch to Light Mode", "Light", How::kSidebar, 0, "mode:light",
     "settings"},
    {"Switch to Automatic Appearance", "Automatic", How::kSidebar, 0,
     "mode:auto", "settings"},
    {"Minimize Window", "", How::kCommand, IDC_MINIMIZE_WINDOW, "", "close"},
    {"Close Window", "Exit Window", How::kCommand, IDC_CLOSE_WINDOW, "",
     "close"},
});

// How well `typed` (lower case, trimmed) finds `name`: 2 when the name starts
// with it, 1 when each typed word starts a word of the name, else 0.
int Finds(const std::string& name, const std::string& typed) {
  const std::string low = base::ToLowerASCII(name);
  if (low.starts_with(typed)) {
    return 2;
  }
  const std::vector<std::string> words = base::SplitString(
      low, " ", base::TRIM_WHITESPACE, base::SPLIT_WANT_NONEMPTY);
  for (const std::string& part : base::SplitString(
           typed, " ", base::TRIM_WHITESPACE, base::SPLIT_WANT_NONEMPTY)) {
    if (!std::ranges::any_of(words, [&](const std::string& word) {
          return word.starts_with(part);
        })) {
      return 0;
    }
  }
  return 1;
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
  // Arc's menu actions (kActions): one the typed text starts the name of
  // goes first, where Enter does it; one it finds by the start of its words
  // goes after the first row. Not for what looks like an address.
  const std::string find = base::ToLowerASCII(typed);
  if (find.size() >= 2 && find.find_first_of("./:") == std::string::npos) {
    TabStripModel* model = browser_->GetTabStripModel();
    content::WebContents* page = model->GetActiveWebContents();
    const int active = model->active_index();
    const std::optional<split_tabs::SplitTabId> split =
        active >= 0 ? model->GetSplitForTab(active) : std::nullopt;
    const bool in_split = split.has_value();
    // A split holds up to four pages, all side by side or all stacked.
    const bool split_full =
        in_split && model->GetSplitData(*split)->ListTabs().size() >=
                        split_tabs::kMaxTabsInSplit;
    const bool split_stacked =
        in_split && model->GetSplitData(*split)->visual_data()->split_layout() ==
                        split_tabs::SplitTabLayout::kStacked;
    // A pinned row, a tab in a folder (pinned there) or a favorite.
    const bool kept =
        page && (arcla::TabData::IsPinnedRow(page) ||
                 model->GetTabGroupForTab(active).has_value() ||
                 model->IsTabPinned(active));
    std::vector<std::pair<int, int>> found;  // score, index
    for (size_t i = 0; i < kActions.size(); ++i) {
      const Action& action = kActions[i];
      const std::string id = action.id;
      // Only what can be done here.
      if (action.how == How::kCommand &&
          !chrome::IsCommandEnabled(browser_, action.command)) {
        continue;
      }
      if (((id == "separateSplit" || id == "closeSplitPane") && !in_split) ||
          (id == "newSplit" && split_full) ||
          (id == "splitStacked" && (!in_split || split_stacked)) ||
          (id == "splitSideBySide" && (!in_split || !split_stacked)) ||
          (id == "resetTab" &&
           (!page || !ArclaPageHandler::AwayFromHome(page))) ||
          ((std::string(action.title) == "Pin Tab" || id == "archiveTab") &&
           (!page || kept)) ||
          (std::string(action.title) == "Unpin Tab" &&
           (!page || !arcla::TabData::IsPinnedRow(page) ||
            model->IsTabPinned(active))) ||
          ((id == "littleArc" || id == "newProfile" ||
            id == "changeProfile" || id == "profiles") &&
           browser_->GetProfile()->IsOffTheRecord())) {
        continue;
      }
      int score = Finds(action.title, find);
      for (const std::string& other : base::SplitString(
               action.also, "|", base::TRIM_WHITESPACE,
               base::SPLIT_WANT_NONEMPTY)) {
        score = std::max(score, Finds(other, find));
      }
      if (score) {
        found.emplace_back(score, static_cast<int>(i));
      }
    }
    std::ranges::stable_sort(found, std::greater<>(),
                             &std::pair<int, int>::first);
    if (found.size() > 5) {
      found.resize(5);
    }
    size_t first = 0;
    size_t after = std::min<size_t>(1, list.size());
    for (const auto& [score, index] : found) {
      const Action& action = kActions[index];
      auto row = arcla::mojom::Suggestion::New();
      row->kind = "action";
      const std::string title = action.title;
      if (score == 2 && base::ToLowerASCII(title).starts_with(find)) {
        row->title.push_back(
            arcla::mojom::TextPiece::New(title.substr(0, find.size()), true));
        if (find.size() < title.size()) {
          row->title.push_back(
              arcla::mojom::TextPiece::New(title.substr(find.size()), false));
        }
      } else {
        row->title.push_back(arcla::mojom::TextPiece::New(title, false));
      }
      row->icon = GURL(std::string("chrome://arcla/icons/") + action.icon +
                       ".svg");
      const size_t at = score == 2 && find.size() >= 3 ? first++ : after;
      list.insert(list.begin() + at, std::move(row));
      rows_.insert(rows_.begin() + at, {.match = -1, .action = index});
      ++after;  // (whether it went before the first row or after it)
    }
  }
  page_->SuggestionsChanged(base::UTF16ToUTF8(input_), std::move(list));
}

void ArclaCommandHandler::RunAction(int index) {
  const Action& action = kActions[index];
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  switch (action.how) {
    case How::kCommand:
      chrome::ExecuteCommand(browser_, action.command);
      break;
    case How::kKey:
      if (view) {
        arcla_keys::Run(view, {.id = action.id, .digit = 0});
      }
      break;
    case How::kSidebar:
      arcla::RunAction(browser_->GetSessionID().id(), action.id);
      break;
    case How::kMarkdown:
      if (view) {
        arcla_keys::CopyLink(view, /*markdown=*/true);
      }
      break;
  }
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
  if (row && row->action >= 0) {
    // One of Arc's menu actions: done once the bar is gone and the page has
    // the keyboard again (Find opens over the page).
    const int action = row->action;
    controller_->Stop(AutocompleteStopReason::kInteraction);
    if (bar_) {
      bar_->Hide(/*refocus_page=*/true);
    }
    RunAction(action);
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
