// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_ARC_DATA_H_
#define CHROME_BROWSER_ARCLA_ARC_DATA_H_

#include <map>
#include <string>
#include <vector>

#include "base/files/file_path.h"
#include "base/time/time.h"
#include "url/gurl.h"

namespace arcla {

// Import from Arc: Arc's browser data (docs/firefox-design.md, "Import from
// Arc"). Arc is a Chromium browser: each of its profiles, under "User Data",
// keeps History, Login Data, Network/Cookies and Favicons as Chromium does.
//
// Everything here blocks. Arc's files are only ever read: a database is
// copied to a temporary folder (with its write-ahead log or journal) and the
// copy is opened.

// A page of Arc's history.
struct ArcPage {
  GURL url;
  std::u16string title;
  int visits = 0;
  int typed = 0;
  base::Time last_visit;
  bool hidden = false;
};
struct ArcPages {
  ArcPages();
  ArcPages(ArcPages&&);
  ArcPages& operator=(ArcPages&&);
  ~ArcPages();

  // False when the history could not be read.
  bool ok = false;
  std::vector<ArcPage> pages;
};
ArcPages ReadArcHistory(const base::FilePath& user_data,
                        const std::string& profile);

// A saved password of Arc's (or a site it was told never to save for).
struct ArcLogin {
  ArcLogin();
  ArcLogin(const ArcLogin&);
  ArcLogin(ArcLogin&&);
  ArcLogin& operator=(ArcLogin&&);
  ~ArcLogin();

  GURL url;
  GURL action;
  std::string realm;
  std::u16string username_element;
  std::u16string username;
  std::u16string password_element;
  std::u16string password;
  base::Time created;
  // Chromium's PasswordForm::Scheme, as a number.
  int scheme = 0;
  bool blocked = false;
};
struct ArcLogins {
  ArcLogins();
  ArcLogins(ArcLogins&&);
  ArcLogins& operator=(ArcLogins&&);
  ~ArcLogins();

  // False when the passwords could not be read at all.
  bool ok = false;
  std::vector<ArcLogin> logins;
  // Locked to the browser that saved them (Chromium's app-bound encryption,
  // Chrome's since 2025): only that browser can read them.
  int app_bound = 0;
  // Passwords that could not be decrypted.
  int unreadable = 0;
};
ArcLogins ReadArcLogins(const base::FilePath& user_data,
                        const std::string& profile);

// What a Chromium browser fills in forms with (its Web Data): the words typed
// into fields, by field name, and the saved addresses. Import from Chrome.
struct ArcFormEntry {
  std::u16string name;
  std::u16string value;
  base::Time created;
  base::Time last_used;
};
struct ArcAddress {
  ArcAddress();
  ArcAddress(const ArcAddress&);
  ArcAddress(ArcAddress&&);
  ArcAddress& operator=(ArcAddress&&);
  ~ArcAddress();

  std::string guid;
  // (Chromium's autofill::FieldType number, value, verification status.)
  struct Token {
    int type = 0;
    std::u16string value;
    int status = 0;
  };
  std::vector<Token> tokens;
  int use_count = 0;
  base::Time use_date;
  base::Time modified;
};
struct ArcAutofill {
  ArcAutofill();
  ArcAutofill(ArcAutofill&&);
  ArcAutofill& operator=(ArcAutofill&&);
  ~ArcAutofill();

  bool ok = false;
  std::vector<ArcFormEntry> entries;
  std::vector<ArcAddress> addresses;
};
ArcAutofill ReadArcAutofill(const base::FilePath& user_data,
                            const std::string& profile);

// A cookie of Arc's.
struct ArcCookie {
  ArcCookie();
  ArcCookie(const ArcCookie&);
  ArcCookie(ArcCookie&&);
  ArcCookie& operator=(ArcCookie&&);
  ~ArcCookie();

  std::string host;
  std::string name;
  std::string value;
  std::string path;
  // Null: until the browser closes.
  base::Time expires;
  bool secure = false;
  bool http_only = false;
  // Chromium's own numbers (net::CookieSameSite, net::CookieSourceScheme);
  // -1 when Arc's file does not say.
  int same_site = -1;
  int source_scheme = -1;
  int source_port = -1;
};
struct ArcCookies {
  ArcCookies();
  ArcCookies(ArcCookies&&);
  ArcCookies& operator=(ArcCookies&&);
  ~ArcCookies();

  // Arc holds the file (it is open): nothing was read.
  bool busy = false;
  std::vector<ArcCookie> cookies;
  // Cookies whose value could not be decrypted, and those Arc locks to
  // itself (Chromium's app-bound encryption).
  int unreadable = 0;
  int app_bound = 0;
};
ArcCookies ReadArcCookies(const base::FilePath& user_data,
                          const std::string& profile);

// A page's icon as Arc has it.
struct ArcIcon {
  // The icon's own address.
  GURL icon_url;
  // PNG.
  std::string data;
};
// The icons of `urls` in the given Arc profiles, by page address, or by
// origin ("https://example.com") when Arc has one for another page of the
// same site only.
std::map<std::string, ArcIcon> ReadArcIcons(
    const base::FilePath& user_data,
    const std::vector<std::string>& profiles,
    const std::vector<std::string>& urls);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_ARC_DATA_H_
