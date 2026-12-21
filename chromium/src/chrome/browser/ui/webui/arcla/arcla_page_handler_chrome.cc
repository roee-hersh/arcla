// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// Import from Chrome: the Firefox build imported from Chrome with Firefox's
// own importer; here Chrome's files are read the way Arc's are (Arc is a
// Chromium browser too: chrome/browser/arcla/arc_data.h), from the profiles
// chosen: history, passwords, what forms are filled with (words typed into
// fields, saved addresses) and cookies. Chrome locks its passwords and cookies
// to itself (app-bound encryption): those cannot be read by another program,
// and the result says so and offers Chrome's own way, its password file.

#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "base/files/file_path.h"
#include "base/functional/bind.h"
#include "base/strings/string_number_conversions.h"
#include "base/task/thread_pool.h"
#include "build/build_config.h"
#include "chrome/browser/arcla/arc_import.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/navigator/browser_navigator.h"
#include "chrome/browser/ui/navigator/browser_navigator_params.h"
#include "chrome/browser/ui/views/frame/arcla_sheet.h"
#include "chrome/browser/ui/webui/arcla/arcla_page_handler.h"
#include "components/prefs/pref_service.h"
#include "ui/base/page_transition_types.h"
#include "ui/base/window_open_disposition.h"
#include "url/gurl.h"

namespace {

std::string Many(int n, const char* one, const char* many) {
  return base::NumberToString(n) + " " + (n == 1 ? one : many);
}

constexpr char kPasswordsPage[] = "chrome://password-manager/settings";

}  // namespace

ArclaPageHandler::ChromeImport::ChromeImport() = default;
ArclaPageHandler::ChromeImport::~ChromeImport() = default;

void ArclaPageHandler::ImportFromChrome() {
  if (browser_->GetProfile()->IsOffTheRecord() ||
      (chrome_ && chrome_->running)) {
    return;
  }
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce([] {
        auto read = std::make_unique<ChromeImport>();
        read->user_data = arcla::FindChrome();
        if (!read->user_data.empty()) {
          read->profiles = arcla::ChromeProfiles(read->user_data);
        }
        return read;
      }),
      base::BindOnce(&ArclaPageHandler::ShowChromeChooser,
                     weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::FindChromeSoon() {
  if (!browser_->GetProfile()->GetPrefs()->GetBoolean(
          arcla::kChromeOfferPref)) {
    return;
  }
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, {base::MayBlock(), base::TaskPriority::USER_VISIBLE},
      base::BindOnce([] {
        const base::FilePath user_data = arcla::FindChrome();
        return !user_data.empty() && !arcla::ChromeProfiles(user_data).empty();
      }),
      base::BindOnce(&ArclaPageHandler::OnChromeFound,
                     weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnChromeFound(bool found) {
  PrefService* prefs = browser_->GetProfile()->GetPrefs();
  ArclaSheet* sheet = Sheet();
  // Another sheet first (an update, Arc): Chrome waits for the next start.
  if (!found || !prefs->GetBoolean(arcla::kChromeOfferPref) || !sheet ||
      sheet->IsOpen() || chrome_) {
    return;
  }
  prefs->SetBoolean(arcla::kChromeOfferPref, false);
  ShowChromeOffer();
}

// The offer at a start, as Arc's (and as Firefox offers it on its first).
void ArclaPageHandler::ShowChromeOffer() {
  ArclaSheet* sheet = Sheet();
  if (!sheet || sheet->IsOpen()) {
    return;
  }
  ArclaSheet::Content content;
  content.logo = true;
  content.title = "Moving from Chrome?";
  content.paragraphs = {
      "Bring what Chrome knows: what you typed into forms, saved addresses "
      "and history. Passwords Chrome keeps locked to itself come through "
      "its own password file, and Arcla shows you how.",
      "Chrome stays as it is. Nothing is changed or deleted there."};
  content.buttons = {
      {.id = "chrome-later", .label = "Not now"},
      {.id = "chrome-start", .label = "Import from Chrome\u2026",
       .primary = true}};
  content.cancel = "chrome-later";
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnChromeSheet,
                                  weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ShowChromeChooser(std::unique_ptr<ChromeImport> read) {
  ArclaSheet* sheet = Sheet();
  if (!sheet || (chrome_ && chrome_->running)) {
    return;
  }
  chrome_ = std::move(read);
  ArclaSheet::Content content;
  content.title = "Import from Chrome";
  if (chrome_->profiles.empty()) {
    content.notes.push_back(
        "Chrome was not found on this computer, or it has no profile yet.");
    content.buttons = {
        {.id = "close", .label = "Close", .primary = true}};
    content.cancel = "close";
    sheet->Show(std::move(content),
                base::BindRepeating(&ArclaPageHandler::OnChromeSheet,
                                    weak_factory_.GetWeakPtr()));
    return;
  }
  for (size_t i = 0; i < chrome_->profiles.size(); ++i) {
    ArclaSheet::Item item;
    if (i == 0) {
      item.section = "Chrome profiles";
    }
    item.name = chrome_->profiles[i].name;
    item.pick = "profile:" + base::NumberToString(i);
    item.checked = i == 0;
    content.items.push_back(std::move(item));
  }
  ArclaSheet::Item autofill;
  autofill.section = "What to bring";
  autofill.name = "Form fill: what you typed into forms, saved addresses";
  autofill.pick = "autofill";
  autofill.checked = true;
  content.items.push_back(std::move(autofill));
#if BUILDFLAG(IS_WIN)
  ArclaSheet::Item passwords;
  passwords.name = "Saved passwords";
  passwords.pick = "passwords";
  passwords.checked = true;
  content.items.push_back(std::move(passwords));
#endif
  ArclaSheet::Item history;
  history.name = "History";
  history.pick = "history";
  history.checked = true;
  content.items.push_back(std::move(history));
#if !BUILDFLAG(IS_MAC)
  // (On a Mac the key is in the Keychain, which is not read yet.)
  ArclaSheet::Item cookies;
  cookies.name = "Stay signed in to sites (cookies)";
  cookies.pick = "cookies";
  cookies.checked = true;
  content.items.push_back(std::move(cookies));
#endif
  content.needs_pick = true;
  content.buttons = {
      {.id = "cancel", .label = "Cancel"},
      {.id = "chrome-import", .label = "Import", .primary = true}};
  content.cancel = "cancel";
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnChromeSheet,
                                  weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::OnChromeSheet(const std::string& button) {
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    return;
  }
  if (button == "chrome-start") {
    ImportFromChrome();
    return;
  }
  if (chrome_ && chrome_->running) {
    if (button == "chrome-stop") {
      chrome_->stop = true;
    }
    return;
  }
  if (button == "chrome-import" && chrome_ && !chrome_->done) {
    std::vector<std::string> folders;
    for (const std::string& pick : sheet->picked()) {
      size_t index = 0;
      if (pick == "history") {
        chrome_->history_step = 0;
      } else if (pick == "passwords") {
        chrome_->passwords_step = 0;
      } else if (pick == "autofill") {
        chrome_->autofill_step = 0;
      } else if (pick == "cookies") {
        chrome_->cookies_step = 0;
      } else if (pick.starts_with("profile:") &&
                 base::StringToSizeT(pick.substr(8), &index) &&
                 index < chrome_->profiles.size()) {
        folders.push_back(chrome_->profiles[index].folder);
      }
    }
    RunChromeImport(std::move(folders));
    return;
  }
  if (button == "chrome-passwords") {
    NavigateParams params(browser_, GURL(kPasswordsPage),
                          ui::PAGE_TRANSITION_AUTO_TOPLEVEL);
    params.disposition = ui::mojom::WindowOpenDisposition::kNewForegroundTab;
    Navigate(&params);
  }
  // Cancel, Close, Esc, and after the password page is open.
  chrome_.reset();
  sheet->Close();
}

void ArclaPageHandler::RunChromeImport(std::vector<std::string> folders) {
  ArclaSheet* sheet = Sheet();
  // (Each chosen kind was marked 0; now each gets its place in the list.)
  const auto step = [this](int& which, const char* label) {
    if (which < 0) {
      return;
    }
    chrome_->steps.push_back({.kind = "wait", .text = label, .note = ""});
    which = static_cast<int>(chrome_->steps.size()) - 1;
  };
  if (!folders.empty()) {
    step(chrome_->autofill_step, "Form fill");
    step(chrome_->passwords_step, "Passwords");
    step(chrome_->history_step, "History");
    step(chrome_->cookies_step, "Cookies");
  }
  if (chrome_->steps.empty()) {
    chrome_.reset();
    if (sheet) {
      sheet->Close();
    }
    return;
  }
  chrome_->running = true;
  chrome_->data = std::make_unique<ArclaArcData>(
      browser_->GetProfile(), chrome_->user_data, std::move(folders));
  ChromeAutofillStep();
}

void ArclaPageHandler::StartChromeStep(int step) {
  if (!chrome_ || step < 0) {
    return;
  }
  chrome_->steps[static_cast<size_t>(step)].kind = "now";
  ShowChromeProgress();
}

void ArclaPageHandler::FinishChromeStep(int step,
                                        bool ok,
                                        std::string text,
                                        std::string note) {
  if (!chrome_ || step < 0) {
    return;
  }
  ArcImport::Step& done = chrome_->steps[static_cast<size_t>(step)];
  done.kind = ok ? "ok" : "warn";
  done.text = std::move(text);
  done.note = std::move(note);
  ShowChromeProgress();
}

void ArclaPageHandler::ShowChromeProgress() {
  ArclaSheet* sheet = Sheet();
  if (!sheet || !chrome_) {
    return;
  }
  ArclaSheet::Content content;
  content.title = "Importing from Chrome…";
  int done = 0;
  for (const ArcImport::Step& step : chrome_->steps) {
    content.steps.push_back(
        {.kind = step.kind, .text = step.text, .note = step.note});
    done += step.kind == "ok" || step.kind == "warn" ? 1 : 0;
  }
  content.percent = 100 * done / static_cast<int>(chrome_->steps.size());
  content.buttons = {{.id = "chrome-stop", .label = "Stop"}};
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnChromeSheet,
                                  weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ChromeAutofillStep() {
  if (!chrome_ || chrome_->autofill_step < 0 || chrome_->stop) {
    ChromePasswordsStep();
    return;
  }
  StartChromeStep(chrome_->autofill_step);
  chrome_->data->ImportAutofill(base::BindOnce(
      [](base::WeakPtr<ArclaPageHandler> self, ArclaArcData::Autofill done) {
        if (!self || !self->chrome_) {
          return;
        }
        self->FinishChromeStep(
            self->chrome_->autofill_step, !done.failed,
            Many(done.entries, "form entry", "form entries") + ", " +
                Many(done.addresses, "address", "addresses") +
                (done.failed ? " (some could not be read)" : ""));
        self->ChromePasswordsStep();
      },
      weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ChromePasswordsStep() {
  if (!chrome_ || chrome_->passwords_step < 0 || chrome_->stop) {
    ChromeHistoryStep();
    return;
  }
  StartChromeStep(chrome_->passwords_step);
  chrome_->data->ImportPasswords(base::BindOnce(
      [](base::WeakPtr<ArclaPageHandler> self, int added, bool failed) {
        if (!self || !self->chrome_) {
          return;
        }
        const int locked = self->chrome_->data->passwords_app_bound();
        self->chrome_->passwords_locked = locked;
        if (locked && !added) {
          self->FinishChromeStep(
              self->chrome_->passwords_step, false,
              "Passwords: Chrome locks them to itself",
              "Chrome encrypts its " + Many(locked, "password", "passwords") +
                  " so that only Chrome can read them. Chrome can save "
                  "them to a file: in Chrome, Password Manager › "
                  "Settings › Export passwords. Then Import a password "
                  "file below, and delete the file: it is not encrypted.");
        } else {
          self->FinishChromeStep(
              self->chrome_->passwords_step, !failed && !locked,
              Many(added, "password", "passwords") +
                  (locked ? ", " + base::NumberToString(locked) +
                                " locked by Chrome"
                          : "") +
                  (failed ? ", some could not be read" : ""));
        }
        self->ChromeHistoryStep();
      },
      weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ChromeHistoryStep() {
  if (!chrome_ || chrome_->history_step < 0 || chrome_->stop) {
    ChromeCookiesStep();
    return;
  }
  StartChromeStep(chrome_->history_step);
  chrome_->data->ImportHistory(base::BindOnce(
      [](base::WeakPtr<ArclaPageHandler> self, int pages, bool failed) {
        if (!self || !self->chrome_) {
          return;
        }
        self->FinishChromeStep(
            self->chrome_->history_step, !failed,
            Many(pages, "history page", "history pages") +
                (failed ? ", some could not be read" : ""));
        self->ChromeCookiesStep();
      },
      weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ChromeCookiesStep() {
  if (!chrome_ || chrome_->cookies_step < 0 || chrome_->stop) {
    ShowChromeResult();
    return;
  }
  StartChromeStep(chrome_->cookies_step);
  chrome_->data->ImportCookies(base::BindOnce(
      [](base::WeakPtr<ArclaPageHandler> self, ArclaArcData::Cookies cookies) {
        if (!self || !self->chrome_) {
          return;
        }
        const int step = self->chrome_->cookies_step;
        if (cookies.busy && !cookies.added) {
          self->FinishChromeStep(
              step, false, "Cookies: Chrome is still open",
              "Quit Chrome and choose Import from Chrome… again, with "
              "only cookies ticked, to stay signed in.");
        } else if (cookies.app_bound && !cookies.added) {
          self->FinishChromeStep(
              step, false, "Cookies: Chrome locks them to itself",
              "Only Chrome can read them. Sign in to your sites again in "
              "Arcla; with your passwords here it is quick.");
        } else {
          const int bad = cookies.unreadable + cookies.app_bound;
          self->FinishChromeStep(
              step, !bad && !cookies.busy,
              Many(cookies.added, "cookie", "cookies") +
                  (bad ? ", " + base::NumberToString(bad) +
                             " could not be read"
                       : ""));
        }
        self->ShowChromeResult();
      },
      weak_factory_.GetWeakPtr()));
}

void ArclaPageHandler::ShowChromeResult() {
  if (!chrome_) {
    return;
  }
  chrome_->running = false;
  chrome_->done = true;
  ArclaSheet* sheet = Sheet();
  if (!sheet) {
    chrome_.reset();
    return;
  }
  ArclaSheet::Content content;
  bool any = false;
  for (const ArcImport::Step& step : chrome_->steps) {
    const bool ended = step.kind == "ok" || step.kind == "warn";
    any |= step.kind == "ok";
    content.steps.push_back({.kind = ended ? step.kind : "skip",
                             .text = step.text,
                             .note = step.note});
  }
  content.title = any ? "Chrome is in Arcla" : "Import from Chrome";
  if (chrome_->stop) {
    content.notes.push_back(
        "Stopped. What was imported is kept; import again for the rest.");
  }
  if (chrome_->passwords_locked) {
    content.buttons = {
        {.id = "close", .label = "Close"},
        {.id = "chrome-passwords",
         .label = "Import a password file…",
         .primary = true}};
  } else {
    content.buttons = {{.id = "close", .label = "Close", .primary = true}};
  }
  content.cancel = "close";
  sheet->Show(std::move(content),
              base::BindRepeating(&ArclaPageHandler::OnChromeSheet,
                                  weak_factory_.GetWeakPtr()));
}
