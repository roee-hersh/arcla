// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ARC_DATA_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ARC_DATA_H_

#include <map>
#include <string>
#include <vector>

#include "base/files/file_path.h"
#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "chrome/browser/arcla/arc_data.h"
#include "components/password_manager/core/browser/password_store/password_store_consumer.h"
#include "net/cookies/canonical_cookie.h"

class Profile;

// Import from Arc: Arc's browser data into this profile (docs/
// firefox-design.md, "Import from Arc"). chrome/browser/arcla/arc_data.h
// reads Arc's files; this puts what was read into the profile's history,
// passwords, cookies and site icons. What the profile already has is kept as
// it is.
class ArclaArcData : public password_manager::PasswordStoreConsumer {
 public:
  // `profiles`: the Arc profiles to take from (folders under `user_data`).
  ArclaArcData(Profile* profile,
               base::FilePath user_data,
               std::vector<std::string> profiles);
  ArclaArcData(const ArclaArcData&) = delete;
  ArclaArcData& operator=(const ArclaArcData&) = delete;
  ~ArclaArcData() override;

  // The pages brought over; `failed` when some profile's history could not
  // be read.
  using HistoryDone = base::OnceCallback<void(int pages, bool failed)>;
  void ImportHistory(HistoryDone done);

  // The passwords added; `failed` when some could not be read.
  using PasswordsDone = base::OnceCallback<void(int added, bool failed)>;
  void ImportPasswords(PasswordsDone done);
  // Of the last ImportPasswords: those the browser locks to itself (app-bound
  // encryption), which no other program can read. Not counted as failed.
  int passwords_app_bound() const { return logins_app_bound_; }

  // Words typed into forms and saved addresses (Import from Chrome). What is
  // here is kept: an address here already (the same one) is not added again.
  struct Autofill {
    int entries = 0;
    int addresses = 0;
    bool failed = false;
  };
  using AutofillDone = base::OnceCallback<void(Autofill)>;
  void ImportAutofill(AutofillDone done);

  struct Cookies {
    int added = 0;
    int kept = 0;
    int unreadable = 0;
    int app_bound = 0;
    // Arc is open and holds a cookie file.
    bool busy = false;
  };
  using CookiesDone = base::OnceCallback<void(Cookies)>;
  void ImportCookies(CookiesDone done);

  // Arc's icons for these pages, kept for them until each is first visited.
  // (The tabs come over unloaded, so without these they would all show a
  // letter until clicked.) `done` gets how many pages have one.
  void ImportIcons(std::vector<std::string> urls,
                   base::OnceCallback<void(int)> done);

  // password_manager::PasswordStoreConsumer:
  void OnGetPasswordStoreResultsOrErrorFrom(
      password_manager::PasswordStoreInterface* store,
      base::expected<std::vector<password_manager::StoredCredential>,
                     password_manager::PasswordStoreBackendError>
          results_or_error) override;

 private:
  void OnHistoryRead(HistoryDone done, std::vector<arcla::ArcPages> read);
  void OnLoginsRead(std::vector<arcla::ArcLogins> read);
  void OnAutofillRead(AutofillDone done, std::vector<arcla::ArcAutofill> read);
  void OnCookiesRead(CookiesDone done, std::vector<arcla::ArcCookies> read);
  void OnCookiesHere(CookiesDone done,
                     std::vector<arcla::ArcCookie> cookies,
                     Cookies result,
                     const std::vector<net::CanonicalCookie>& here);
  void OnIconsRead(std::vector<std::string> urls,
                   base::OnceCallback<void(int)> done,
                   std::map<std::string, arcla::ArcIcon> icons);

  const raw_ptr<Profile> profile_;
  const base::FilePath user_data_;
  const std::vector<std::string> profiles_;
  // Passwords read from Arc, until the ones here are known.
  std::vector<arcla::ArcLogin> logins_;
  bool logins_failed_ = false;
  int logins_app_bound_ = 0;
  PasswordsDone passwords_done_;
  base::WeakPtrFactory<ArclaArcData> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ARC_DATA_H_
