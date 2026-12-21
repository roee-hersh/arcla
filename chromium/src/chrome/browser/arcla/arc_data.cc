// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/arc_data.h"

#include <algorithm>
#include <array>
#include <map>
#include <optional>
#include <set>
#include <string_view>
#include <utility>

#include "base/base64.h"
#include "base/containers/span.h"
#include "base/files/file_util.h"
#include "base/files/scoped_temp_dir.h"
#include "base/json/json_reader.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/cstring_view.h"
#include "base/strings/strcat.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/values.h"
#include "build/build_config.h"
#include "crypto/aead.h"
#include "sql/database.h"
#include "sql/statement.h"
#include "url/origin.h"

#if BUILDFLAG(IS_WIN)
#include <windows.h>

#include <wincrypt.h>
#endif

namespace arcla {

namespace {

// History is brought over newest first, up to this many pages.
constexpr int kMaxPages = 50000;
// The longest a cookie may live (in Chromium, and so in Arc): 400 days.
constexpr base::TimeDelta kMaxCookieAge = base::Days(400);
#if BUILDFLAG(IS_WIN)
constexpr size_t kMaxLocalStateBytes = 64 * 1024 * 1024;
#endif

// Chromium counts time in microseconds from 1601-01-01.
base::Time FromChromium(int64_t microseconds) {
  return base::Time::FromDeltaSinceWindowsEpoch(
      base::Microseconds(microseconds));
}

// A copy of one of Arc's databases, opened. Arc keeps some of its files
// locked on Windows while it runs: then there is no copy.
class Copy {
 public:
  // (The tag is the one Chromium has for reading another browser's files;
  // tags are a fixed list.)
  Copy() : db_(sql::DatabaseOptions(), sql::Database::Tag("FirefoxImporter")) {}
  Copy(const Copy&) = delete;
  Copy& operator=(const Copy&) = delete;
  ~Copy() { db_.Close(); }

  enum class Result { kOpen, kMissing, kBusy, kBroken };
  Result Open(const base::FilePath& path) {
    if (!base::PathExists(path)) {
      return Result::kMissing;
    }
    if (!dir_.CreateUniqueTempDir()) {
      return Result::kBroken;
    }
    const base::FilePath copy = dir_.GetPath().AppendASCII("arc.sqlite");
    if (!base::CopyFile(path, copy)) {
      return Result::kBusy;
    }
    // What Arc has written but not yet folded into the file is in its
    // write-ahead log or journal.
    for (const std::string_view end : {"-wal", "-journal"}) {
      const base::FilePath beside = base::FilePath(
          path.value() + base::FilePath::StringType(end.begin(), end.end()));
      if (base::PathExists(beside) &&
          !base::CopyFile(beside,
                          dir_.GetPath().AppendASCII(
                              base::StrCat({"arc.sqlite", end})))) {
        return Result::kBusy;
      }
    }
    return db_.Open(copy) ? Result::kOpen : Result::kBroken;
  }

  sql::Database& db() { return db_; }

 private:
  base::ScopedTempDir dir_;
  sql::Database db_;
};

// Arc's key for passwords and cookies: in Local State, protected for this
// Windows account.
std::optional<std::vector<uint8_t>> ArcKey(const base::FilePath& user_data) {
#if BUILDFLAG(IS_WIN)
  std::string text;
  if (!base::ReadFileToStringWithMaxSize(
          user_data.Append(FILE_PATH_LITERAL("Local State")), &text,
          kMaxLocalStateBytes)) {
    return std::nullopt;
  }
  const std::optional<base::Value> state =
      base::JSONReader::Read(text, base::JSON_PARSE_RFC);
  const std::string* encoded =
      state && state->is_dict()
          ? state->GetDict().FindStringByDottedPath("os_crypt.encrypted_key")
          : nullptr;
  std::optional<std::vector<uint8_t>> wrapped =
      encoded ? base::Base64Decode(*encoded) : std::nullopt;
  constexpr std::string_view kPrefix = "DPAPI";
  if (!wrapped || wrapped->size() <= kPrefix.size() ||
      !std::equal(kPrefix.begin(), kPrefix.end(), wrapped->begin())) {
    return std::nullopt;
  }
  base::span<uint8_t> inner = base::span(*wrapped).subspan(kPrefix.size());
  DATA_BLOB in;
  in.pbData = inner.data();
  in.cbData = static_cast<DWORD>(inner.size());
  DATA_BLOB out = {};
  if (!CryptUnprotectData(&in, nullptr, nullptr, nullptr, nullptr, 0, &out)) {
    return std::nullopt;
  }
  // SAFETY: CryptUnprotectData gives `cbData` bytes at `pbData`.
  std::vector<uint8_t> key(out.pbData, UNSAFE_BUFFERS(out.pbData + out.cbData));
  LocalFree(out.pbData);
  return key.size() == 32 ? std::optional(std::move(key)) : std::nullopt;
#else
  return std::nullopt;
#endif
}

enum class Decrypted { kOk, kUnreadable, kAppBound };

// A value as Chromium encrypts it on this platform.
Decrypted Decrypt(base::span<const uint8_t> blob,
                  const std::optional<std::vector<uint8_t>>& key,
                  std::vector<uint8_t>& out) {
  constexpr size_t kHead = 3;
  constexpr size_t kNonce = 12;
  const std::string_view head(
      reinterpret_cast<const char*>(blob.data()),
      std::min(blob.size(), kHead));
  if (head == "v20") {
    // Chromium's app-bound encryption: only the browser itself can read
    // these.
    return Decrypted::kAppBound;
  }
  if (head == "v10" || head == "v11") {
    // AES-256-GCM: a 12-byte nonce, then the ciphertext and its tag.
    if (!key || blob.size() < kHead + kNonce) {
      return Decrypted::kUnreadable;
    }
    std::optional<std::vector<uint8_t>> plain = crypto::aead::Open(
        crypto::aead::AES_256_GCM, *key, blob.subspan(kHead + kNonce),
        blob.subspan(kHead, kNonce), {});
    if (!plain) {
      return Decrypted::kUnreadable;
    }
    out = std::move(*plain);
    return Decrypted::kOk;
  }
#if BUILDFLAG(IS_WIN)
  // Older: protected for this Windows account directly.
  DATA_BLOB in;
  in.pbData = const_cast<BYTE*>(blob.data());
  in.cbData = static_cast<DWORD>(blob.size());
  DATA_BLOB plain = {};
  if (CryptUnprotectData(&in, nullptr, nullptr, nullptr, nullptr, 0, &plain)) {
    // SAFETY: CryptUnprotectData gives `cbData` bytes at `pbData`.
    out.assign(plain.pbData, UNSAFE_BUFFERS(plain.pbData + plain.cbData));
    LocalFree(plain.pbData);
    return Decrypted::kOk;
  }
#endif
  return Decrypted::kUnreadable;
}

base::FilePath ProfileDir(const base::FilePath& user_data,
                          const std::string& profile) {
  return user_data.Append(base::FilePath::FromUTF8Unsafe(profile));
}

}  // namespace

ArcPages::ArcPages() = default;
ArcPages::ArcPages(ArcPages&&) = default;
ArcPages& ArcPages::operator=(ArcPages&&) = default;
ArcPages::~ArcPages() = default;

ArcLogin::ArcLogin() = default;
ArcLogin::ArcLogin(const ArcLogin&) = default;
ArcLogin::ArcLogin(ArcLogin&&) = default;
ArcLogin& ArcLogin::operator=(ArcLogin&&) = default;
ArcLogin::~ArcLogin() = default;

ArcLogins::ArcLogins() = default;
ArcLogins::ArcLogins(ArcLogins&&) = default;
ArcLogins& ArcLogins::operator=(ArcLogins&&) = default;
ArcLogins::~ArcLogins() = default;

ArcCookie::ArcCookie() = default;
ArcCookie::ArcCookie(const ArcCookie&) = default;
ArcCookie::ArcCookie(ArcCookie&&) = default;
ArcCookie& ArcCookie::operator=(ArcCookie&&) = default;
ArcCookie::~ArcCookie() = default;

ArcCookies::ArcCookies() = default;
ArcCookies::ArcCookies(ArcCookies&&) = default;
ArcCookies& ArcCookies::operator=(ArcCookies&&) = default;
ArcCookies::~ArcCookies() = default;

ArcPages ReadArcHistory(const base::FilePath& user_data,
                        const std::string& profile) {
  ArcPages out;
  Copy copy;
  const Copy::Result opened = copy.Open(
      ProfileDir(user_data, profile).Append(FILE_PATH_LITERAL("History")));
  if (opened == Copy::Result::kMissing) {
    out.ok = true;
    return out;
  }
  if (opened != Copy::Result::kOpen || !copy.db().DoesTableExist("urls")) {
    return out;
  }
  sql::Statement rows(copy.db().GetUniqueStatement(
      "SELECT url, title, visit_count, typed_count, last_visit_time, hidden "
      "FROM urls ORDER BY last_visit_time DESC LIMIT ?"));
  rows.BindInt(0, kMaxPages);
  while (rows.Step()) {
    ArcPage page;
    page.url = GURL(rows.ColumnString(0));
    // Pages of the web only; Arc's own pages mean nothing here.
    if (!page.url.is_valid() || !page.url.SchemeIsHTTPOrHTTPS()) {
      continue;
    }
    page.title = rows.ColumnString16(1);
    page.visits = std::max(1, rows.ColumnInt(2));
    page.typed = std::clamp(rows.ColumnInt(3), 0, page.visits);
    page.last_visit = std::min(FromChromium(rows.ColumnInt64(4)),
                               base::Time::Now());
    page.hidden = rows.ColumnBool(5);
    out.pages.push_back(std::move(page));
  }
  out.ok = rows.Succeeded();
  return out;
}

ArcLogins ReadArcLogins(const base::FilePath& user_data,
                        const std::string& profile) {
  ArcLogins out;
  Copy copy;
  const Copy::Result opened = copy.Open(
      ProfileDir(user_data, profile).Append(FILE_PATH_LITERAL("Login Data")));
  if (opened == Copy::Result::kMissing) {
    out.ok = true;
    return out;
  }
  if (opened != Copy::Result::kOpen || !copy.db().DoesTableExist("logins")) {
    return out;
  }
  const std::optional<std::vector<uint8_t>> key = ArcKey(user_data);
  sql::Statement rows(copy.db().GetUniqueStatement(
      "SELECT origin_url, action_url, username_element, username_value, "
      "password_element, password_value, signon_realm, date_created, "
      "blacklisted_by_user, scheme FROM logins"));
  while (rows.Step()) {
    ArcLogin login;
    login.url = GURL(rows.ColumnString(0));
    login.realm = rows.ColumnString(6);
    if (!login.url.is_valid() || login.realm.empty()) {
      continue;
    }
    login.action = GURL(rows.ColumnString(1));
    login.username_element = rows.ColumnString16(2);
    login.username = rows.ColumnString16(3);
    login.password_element = rows.ColumnString16(4);
    login.created = FromChromium(rows.ColumnInt64(7));
    login.blocked = rows.ColumnBool(8);
    login.scheme = rows.ColumnInt(9);
    if (!login.blocked) {
      std::vector<uint8_t> plain;
      const base::span<const uint8_t> blob = rows.ColumnBlob(5);
      const Decrypted decrypted =
          blob.empty() ? Decrypted::kUnreadable : Decrypt(blob, key, plain);
      if (decrypted == Decrypted::kAppBound) {
        ++out.app_bound;
        continue;
      }
      if (decrypted != Decrypted::kOk) {
        ++out.unreadable;
        continue;
      }
      const std::string text(plain.begin(), plain.end());
      if (!base::IsStringUTF8(text)) {
        ++out.unreadable;
        continue;
      }
      login.password = base::UTF8ToUTF16(text);
    }
    out.logins.push_back(std::move(login));
  }
  out.ok = rows.Succeeded();
  return out;
}

ArcAddress::ArcAddress() = default;
ArcAddress::ArcAddress(const ArcAddress&) = default;
ArcAddress::ArcAddress(ArcAddress&&) = default;
ArcAddress& ArcAddress::operator=(ArcAddress&&) = default;
ArcAddress::~ArcAddress() = default;

ArcAutofill::ArcAutofill() = default;
ArcAutofill::ArcAutofill(ArcAutofill&&) = default;
ArcAutofill& ArcAutofill::operator=(ArcAutofill&&) = default;
ArcAutofill::~ArcAutofill() = default;

ArcAutofill ReadArcAutofill(const base::FilePath& user_data,
                            const std::string& profile) {
  ArcAutofill out;
  Copy copy;
  const Copy::Result opened = copy.Open(
      ProfileDir(user_data, profile).Append(FILE_PATH_LITERAL("Web Data")));
  if (opened == Copy::Result::kMissing) {
    out.ok = true;
    return out;
  }
  if (opened != Copy::Result::kOpen) {
    return out;
  }
  sql::Database& db = copy.db();
  bool ok = true;
  // Words typed into fields (dates in seconds).
  if (db.DoesTableExist("autofill")) {
    sql::Statement rows(db.GetUniqueStatement(
        "SELECT name, value, date_created, date_last_used FROM autofill "
        "ORDER BY date_last_used DESC LIMIT 100000"));
    while (rows.Step()) {
      ArcFormEntry entry;
      entry.name = rows.ColumnString16(0);
      entry.value = rows.ColumnString16(1);
      if (entry.name.empty() || entry.value.empty() ||
          entry.value.size() > 1024) {
        continue;
      }
      entry.created = base::Time::FromTimeT(rows.ColumnInt64(2));
      entry.last_used = base::Time::FromTimeT(rows.ColumnInt64(3));
      out.entries.push_back(std::move(entry));
    }
    ok &= rows.Succeeded();
  }
  // Saved addresses: one row each, its parts as (type, value) tokens.
  if (db.DoesTableExist("addresses") &&
      db.DoesTableExist("address_type_tokens")) {
    std::map<std::string, size_t> index;
    sql::Statement rows(db.GetUniqueStatement(
        "SELECT guid, use_count, use_date, date_modified FROM addresses "
        "LIMIT 1000"));
    while (rows.Step()) {
      ArcAddress address;
      address.guid = rows.ColumnString(0);
      if (address.guid.empty() || index.contains(address.guid)) {
        continue;
      }
      address.use_count = rows.ColumnInt(1);
      address.use_date = base::Time::FromTimeT(rows.ColumnInt64(2));
      address.modified = base::Time::FromTimeT(rows.ColumnInt64(3));
      index[address.guid] = out.addresses.size();
      out.addresses.push_back(std::move(address));
    }
    ok &= rows.Succeeded();
    sql::Statement tokens(db.GetUniqueStatement(
        "SELECT guid, type, value, verification_status "
        "FROM address_type_tokens"));
    while (tokens.Step()) {
      const auto found = index.find(tokens.ColumnString(0));
      if (found == index.end()) {
        continue;
      }
      ArcAddress::Token token;
      token.type = tokens.ColumnInt(1);
      token.value = tokens.ColumnString16(2);
      token.status = tokens.ColumnInt(3);
      if (!token.value.empty() && token.value.size() <= 1024) {
        out.addresses[found->second].tokens.push_back(std::move(token));
      }
    }
    ok &= tokens.Succeeded();
  }
  out.ok = ok;
  return out;
}

ArcCookies ReadArcCookies(const base::FilePath& user_data,
                          const std::string& profile) {
  ArcCookies out;
  const base::FilePath dir = ProfileDir(user_data, profile);
  base::FilePath path =
      dir.Append(FILE_PATH_LITERAL("Network")).Append(FILE_PATH_LITERAL("Cookies"));
  if (!base::PathExists(path)) {
    path = dir.Append(FILE_PATH_LITERAL("Cookies"));
  }
  Copy copy;
  const Copy::Result opened = copy.Open(path);
  if (opened == Copy::Result::kBusy) {
    out.busy = true;
    return out;
  }
  if (opened != Copy::Result::kOpen || !copy.db().DoesTableExist("cookies")) {
    if (opened == Copy::Result::kBroken) {
      ++out.unreadable;
    }
    return out;
  }
  sql::Database& db = copy.db();
  int version = 0;
  if (db.DoesTableExist("meta")) {
    sql::Statement meta(
        db.GetUniqueStatement("SELECT value FROM meta WHERE key = 'version'"));
    if (meta.Step()) {
      base::StringToInt(meta.ColumnString(0), &version);
    }
  }
  const auto column = [&db](base::cstring_view name) {
    return db.DoesColumnExist("cookies", name) ? std::string(name)
                                               : std::string("NULL");
  };
  const std::string query =
      "SELECT host_key, name, value, encrypted_value, path, expires_utc, "
      "is_secure, is_httponly, is_persistent, " +
      column("samesite") + ", " + column("source_scheme") + ", " +
      column("source_port") + ", " + column("top_frame_site_key") +
      " FROM cookies";
  if (!db.IsSQLValid(query)) {
    ++out.unreadable;
    return out;
  }
  const std::optional<std::vector<uint8_t>> key = ArcKey(user_data);
  const base::Time now = base::Time::Now();
  sql::Statement rows(db.GetUniqueStatement(query));
  while (rows.Step()) {
    ArcCookie cookie;
    cookie.host = rows.ColumnString(0);
    cookie.name = rows.ColumnString(1);
    cookie.path = rows.ColumnString(4);
    if (cookie.path.empty()) {
      cookie.path = "/";
    }
    // Partitioned cookies belong to one site embedded in another; Arcla
    // leaves them.
    if (cookie.host.empty() || !rows.ColumnString(12).empty()) {
      continue;
    }
    if (rows.ColumnBool(8)) {
      cookie.expires = FromChromium(rows.ColumnInt64(5));
      if (cookie.expires <= now) {
        continue;
      }
      cookie.expires = std::min(cookie.expires, now + kMaxCookieAge);
    }
    cookie.value = rows.ColumnString(2);
    const base::span<const uint8_t> blob = rows.ColumnBlob(3);
    if (!blob.empty()) {
      std::vector<uint8_t> plain;
      const Decrypted result = Decrypt(blob, key, plain);
      if (result != Decrypted::kOk) {
        ++(result == Decrypted::kAppBound ? out.app_bound : out.unreadable);
        continue;
      }
      // From version 24 Chromium puts a SHA-256 of the host before the
      // value.
      constexpr size_t kHash = 32;
      if (version >= 24) {
        if (plain.size() < kHash) {
          ++out.unreadable;
          continue;
        }
        plain.erase(plain.begin(), plain.begin() + kHash);
      }
      cookie.value.assign(plain.begin(), plain.end());
    }
    cookie.secure = rows.ColumnBool(6);
    cookie.http_only = rows.ColumnBool(7);
    cookie.same_site =
        rows.GetColumnType(9) == sql::ColumnType::kNull ? -1 : rows.ColumnInt(9);
    cookie.source_scheme = rows.GetColumnType(10) == sql::ColumnType::kNull
                               ? -1
                               : rows.ColumnInt(10);
    cookie.source_port = rows.GetColumnType(11) == sql::ColumnType::kNull
                             ? -1
                             : rows.ColumnInt(11);
    out.cookies.push_back(std::move(cookie));
  }
  if (!rows.Succeeded()) {
    ++out.unreadable;
  }
  return out;
}

std::map<std::string, ArcIcon> ReadArcIcons(
    const base::FilePath& user_data,
    const std::vector<std::string>& profiles,
    const std::vector<std::string>& urls) {
  static constexpr std::array<uint8_t, 8> kPng = {0x89, 0x50, 0x4E, 0x47,
                                                  0x0D, 0x0A, 0x1A, 0x0A};
  const std::set<std::string> want(urls.begin(), urls.end());
  std::set<std::string> origins;
  for (const std::string& url : want) {
    origins.insert(url::Origin::Create(GURL(url)).Serialize());
  }
  std::map<std::string, ArcIcon> icons;
  for (const std::string& profile : profiles) {
    Copy copy;
    if (copy.Open(ProfileDir(user_data, profile)
                      .Append(FILE_PATH_LITERAL("Favicons"))) !=
            Copy::Result::kOpen ||
        !copy.db().DoesTableExist("icon_mapping") ||
        !copy.db().DoesTableExist("favicon_bitmaps") ||
        !copy.db().DoesTableExist("favicons")) {
      continue;
    }
    // The bitmap nearest 32 pixels for each page (16 and 32 are the usual
    // sizes).
    static constexpr char kQuery[] =
        "SELECT m.page_url, b.image_data, f.url "
        "FROM icon_mapping m JOIN favicon_bitmaps b ON b.icon_id = m.icon_id "
        "JOIN favicons f ON f.id = m.icon_id "
        "WHERE b.width BETWEEN 1 AND 128 AND length(b.image_data) < 65536 "
        "ORDER BY abs(b.width - 32), b.last_updated DESC";
    if (!copy.db().IsSQLValid(kQuery)) {
      continue;
    }
    sql::Statement rows(copy.db().GetUniqueStatement(kQuery));
    while (rows.Step()) {
      // For the page itself, and for its site (the first one found): a tab
      // whose own page Arc has no icon for gets its site's.
      const std::string page = rows.ColumnString(0);
      const std::string origin = url::Origin::Create(GURL(page)).Serialize();
      const bool for_page = want.contains(page) && !icons.contains(page);
      const bool for_site = origin != "null" && origins.contains(origin) &&
                            !icons.contains(origin);
      if (!for_page && !for_site) {
        continue;
      }
      const base::span<const uint8_t> data = rows.ColumnBlob(1);
      const GURL icon_url(rows.ColumnString(2));
      if (data.size() < kPng.size() ||
          !std::equal(kPng.begin(), kPng.end(), data.begin()) ||
          !icon_url.is_valid()) {
        continue;
      }
      const ArcIcon icon = {icon_url, std::string(data.begin(), data.end())};
      if (for_page) {
        icons[page] = icon;
      }
      if (for_site) {
        icons[origin] = icon;
      }
    }
  }
  return icons;
}

}  // namespace arcla
