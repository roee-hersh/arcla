// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_arc_data.h"

#include <algorithm>
#include <memory>
#include <optional>
#include <set>
#include <tuple>
#include <utility>

#include "base/barrier_closure.h"
#include "base/containers/span.h"
#include "base/functional/bind.h"
#include "base/functional/callback_helpers.h"
#include "base/memory/ref_counted.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/task/thread_pool.h"
#include "chrome/browser/autofill/personal_data_manager_factory.h"
#include "chrome/browser/favicon/favicon_service_factory.h"
#include "chrome/browser/history/history_service_factory.h"
#include "chrome/browser/password_manager/factories/profile_password_store_factory.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/webdata_services/web_data_service_factory.h"
#include "components/autofill/core/browser/data_manager/addresses/address_data_manager.h"
#include "components/autofill/core/browser/data_manager/personal_data_manager.h"
#include "components/autofill/core/browser/data_model/addresses/autofill_profile.h"
#include "components/autofill/core/browser/data_model/addresses/autofill_structured_address_component.h"
#include "components/autofill/core/browser/field_types.h"
#include "components/autofill/core/browser/webdata/autocomplete/autocomplete_entry.h"
#include "components/autofill/core/browser/webdata/autofill_webdata_service.h"
#include "components/favicon/core/favicon_service.h"
#include "components/favicon_base/favicon_types.h"
#include "components/history/core/browser/history_service.h"
#include "components/history/core/browser/history_types.h"
#include "components/history/core/browser/url_row.h"
#include "components/keyed_service/core/service_access_type.h"
#include "components/password_manager/core/browser/password_form.h"
#include "components/password_manager/core/browser/password_store/password_store_interface.h"
#include "components/password_manager/core/browser/password_store/stored_credential.h"
#include "content/public/browser/storage_partition.h"
#include "net/cookies/cookie_constants.h"
#include "net/cookies/cookie_options.h"
#include "net/cookies/cookie_util.h"
#include "services/network/public/mojom/cookie_manager.mojom.h"
#include "ui/gfx/image/image.h"
#include "url/origin.h"

namespace {

constexpr base::TaskTraits kReading = {base::MayBlock(),
                                       base::TaskPriority::USER_VISIBLE};

// Each of Arc's profiles, read with `read`.
template <typename T>
std::vector<T> ReadEach(
    T (*read)(const base::FilePath&, const std::string&),
    const base::FilePath& user_data,
    const std::vector<std::string>& profiles) {
  std::vector<T> out;
  for (const std::string& profile : profiles) {
    out.push_back(read(user_data, profile));
  }
  return out;
}

// What makes a saved password one and the same (the store's own key).
using LoginKey = std::tuple<std::string,
                            std::string,
                            std::u16string,
                            std::u16string,
                            std::u16string>;

// The page a cookie is set from, for the store's checks.
GURL CookieSource(const arcla::ArcCookie& cookie) {
  std::string host = cookie.host;
  if (host.starts_with(".")) {
    host.erase(0, 1);
  }
  return GURL((cookie.secure ? "https://" : "http://") + host + cookie.path);
}

struct CookieCount {
  int added = 0;
};

}  // namespace

ArclaArcData::ArclaArcData(Profile* profile,
                           base::FilePath user_data,
                           std::vector<std::string> profiles)
    : profile_(profile),
      user_data_(std::move(user_data)),
      profiles_(std::move(profiles)) {}

ArclaArcData::~ArclaArcData() = default;

void ArclaArcData::ImportHistory(HistoryDone done) {
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, kReading,
      base::BindOnce(&ReadEach<arcla::ArcPages>, &arcla::ReadArcHistory,
                     user_data_, profiles_),
      base::BindOnce(&ArclaArcData::OnHistoryRead, weak_factory_.GetWeakPtr(),
                     std::move(done)));
}

void ArclaArcData::OnHistoryRead(HistoryDone done,
                                 std::vector<arcla::ArcPages> read) {
  history::HistoryService* service = HistoryServiceFactory::GetForProfile(
      profile_, ServiceAccessType::EXPLICIT_ACCESS);
  bool failed = !service;
  history::URLRows rows;
  for (const arcla::ArcPages& pages : read) {
    failed |= !pages.ok;
    for (const arcla::ArcPage& page : pages.pages) {
      history::URLRow row(page.url);
      row.set_title(page.title);
      row.set_visit_count(page.visits);
      row.set_typed_count(page.typed);
      row.set_last_visit(page.last_visit);
      row.set_hidden(page.hidden);
      rows.push_back(std::move(row));
    }
  }
  if (service && !rows.empty()) {
    // (The nearest of the sources history has for "from another browser".)
    service->AddPagesWithDetails(rows, history::SOURCE_FIREFOX_IMPORTED);
  }
  std::move(done).Run(service ? static_cast<int>(rows.size()) : 0, failed);
}

void ArclaArcData::ImportAutofill(AutofillDone done) {
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, kReading,
      base::BindOnce(&ReadEach<arcla::ArcAutofill>, &arcla::ReadArcAutofill,
                     user_data_, profiles_),
      base::BindOnce(&ArclaArcData::OnAutofillRead, weak_factory_.GetWeakPtr(),
                     std::move(done)));
}

void ArclaArcData::OnAutofillRead(AutofillDone done,
                                  std::vector<arcla::ArcAutofill> read) {
  Autofill result;
  std::vector<autofill::AutocompleteEntry> entries;
  std::vector<autofill::AutofillProfile> addresses;
  for (arcla::ArcAutofill& autofill : read) {
    result.failed |= !autofill.ok;
    for (arcla::ArcFormEntry& entry : autofill.entries) {
      entries.emplace_back(
          autofill::AutocompleteKey(std::move(entry.name),
                                    std::move(entry.value)),
          entry.created, entry.last_used);
    }
    for (const arcla::ArcAddress& from : autofill.addresses) {
      std::u16string country;
      for (const arcla::ArcAddress::Token& token : from.tokens) {
        if (token.type == autofill::ADDRESS_HOME_COUNTRY) {
          country = token.value;
        }
      }
      autofill::AutofillProfile address(
          from.guid, autofill::AutofillProfile::RecordType::kLocalOrSyncable,
          autofill::AddressCountryCode(base::UTF16ToUTF8(country)));
      bool any = false;
      for (const arcla::ArcAddress::Token& token : from.tokens) {
        const std::optional<autofill::FieldType> type =
            autofill::ToSafeFieldType(token.type);
        if (!type ||
            !autofill::AutofillProfile::kDatabaseStoredTypes.contains(*type)) {
          continue;
        }
        const std::optional<autofill::VerificationStatus> status =
            autofill::ToSafeVerificationStatus(token.status);
        address.SetRawInfoWithVerificationStatus(
            *type, token.value,
            status.value_or(autofill::VerificationStatus::kObserved));
        any = true;
      }
      if (!any || !address.FinalizeAfterImport()) {
        continue;
      }
      address.usage_history().set_use_count(
          static_cast<size_t>(std::max(from.use_count, 1)));
      if (!from.use_date.is_null()) {
        address.usage_history().set_use_date(from.use_date);
      }
      if (!from.modified.is_null()) {
        address.usage_history().set_modification_date(from.modified);
      }
      addresses.push_back(std::move(address));
    }
  }
  if (!entries.empty()) {
    scoped_refptr<autofill::AutofillWebDataService> web_data =
        WebDataServiceFactory::GetAutofillWebDataForProfile(
            profile_, ServiceAccessType::EXPLICIT_ACCESS);
    if (web_data) {
      result.entries = static_cast<int>(entries.size());
      web_data->UpdateAutocompleteEntries(entries);
    } else {
      result.failed = true;
    }
  }
  if (!addresses.empty()) {
    autofill::PersonalDataManager* data =
        autofill::PersonalDataManagerFactory::GetForBrowserContext(profile_);
    if (data) {
      autofill::AddressDataManager& manager = data->address_data_manager();
      for (const autofill::AutofillProfile& address : addresses) {
        // Imported before (Chrome's own id), or the same address already.
        if (manager.GetProfileByGUID(address.guid())) {
          continue;
        }
        bool same = false;
        for (const autofill::AutofillProfile* here : manager.GetProfiles()) {
          same |= here->Compare(address) == 0;
        }
        if (same) {
          continue;
        }
        manager.AddProfile(address);
        ++result.addresses;
      }
    } else {
      result.failed = true;
    }
  }
  std::move(done).Run(result);
}

void ArclaArcData::ImportPasswords(PasswordsDone done) {
  passwords_done_ = std::move(done);
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, kReading,
      base::BindOnce(&ReadEach<arcla::ArcLogins>, &arcla::ReadArcLogins,
                     user_data_, profiles_),
      base::BindOnce(&ArclaArcData::OnLoginsRead, weak_factory_.GetWeakPtr()));
}

void ArclaArcData::OnLoginsRead(std::vector<arcla::ArcLogins> read) {
  logins_.clear();
  logins_failed_ = false;
  logins_app_bound_ = 0;
  for (arcla::ArcLogins& logins : read) {
    logins_failed_ |= !logins.ok || logins.unreadable > 0;
    logins_app_bound_ += logins.app_bound;
    for (arcla::ArcLogin& login : logins.logins) {
      logins_.push_back(std::move(login));
    }
  }
  scoped_refptr<password_manager::PasswordStoreInterface> store =
      ProfilePasswordStoreFactory::GetForProfile(
          profile_, ServiceAccessType::EXPLICIT_ACCESS);
  if (!store) {
    logins_.clear();
    std::move(passwords_done_).Run(0, true);
    return;
  }
  // The ones here are kept as they are: only what is not here is added.
  store->GetAllLogins(weak_factory_.GetWeakPtr());
}

void ArclaArcData::OnGetPasswordStoreResultsOrErrorFrom(
    password_manager::PasswordStoreInterface* store,
    base::expected<std::vector<password_manager::StoredCredential>,
                   password_manager::PasswordStoreBackendError>
        results_or_error) {
  if (!passwords_done_) {
    return;
  }
  if (!results_or_error.has_value()) {
    logins_.clear();
    std::move(passwords_done_).Run(0, true);
    return;
  }
  std::set<LoginKey> here;
  for (const password_manager::StoredCredential& login :
       results_or_error.value()) {
    here.emplace(login.signon_realm, login.url.spec(), login.username_element,
                 login.username_value, login.password_element);
  }
  int added = 0;
  for (arcla::ArcLogin& from : logins_) {
    if (!here
             .emplace(from.realm, from.url.spec(), from.username_element,
                      from.username, from.password_element)
             .second) {
      continue;
    }
    password_manager::StoredCredential login;
    using Scheme = password_manager::PasswordForm::Scheme;
    login.scheme = from.scheme >= static_cast<int>(Scheme::kMinValue) &&
                           from.scheme <= static_cast<int>(Scheme::kMaxValue)
                       ? static_cast<Scheme>(from.scheme)
                       : Scheme::kHtml;
    login.signon_realm = from.realm;
    login.url = from.url;
    login.action = from.action;
    login.username_element = from.username_element;
    login.username_value = from.username;
    login.password_element = from.password_element;
    login.password_value =
        password_manager::PasswordString(std::move(from.password));
    login.date_created =
        from.created.is_null() ? base::Time::Now() : from.created;
    login.blocked_by_user = from.blocked;
    login.type = password_manager::PasswordForm::Type::kImported;
    store->AddLogin(std::move(login));
    added += from.blocked ? 0 : 1;
  }
  logins_.clear();
  std::move(passwords_done_).Run(added, logins_failed_);
}

void ArclaArcData::ImportCookies(CookiesDone done) {
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, kReading,
      base::BindOnce(&ReadEach<arcla::ArcCookies>, &arcla::ReadArcCookies,
                     user_data_, profiles_),
      base::BindOnce(&ArclaArcData::OnCookiesRead, weak_factory_.GetWeakPtr(),
                     std::move(done)));
}

void ArclaArcData::OnCookiesRead(CookiesDone done,
                                 std::vector<arcla::ArcCookies> read) {
  Cookies result;
  std::vector<arcla::ArcCookie> cookies;
  for (arcla::ArcCookies& from : read) {
    result.busy |= from.busy;
    result.unreadable += from.unreadable;
    result.app_bound += from.app_bound;
    for (arcla::ArcCookie& cookie : from.cookies) {
      cookies.push_back(std::move(cookie));
    }
  }
  if (cookies.empty()) {
    std::move(done).Run(result);
    return;
  }
  // A cookie Arcla already has is left as it is.
  profile_->GetDefaultStoragePartition()
      ->GetCookieManagerForBrowserProcess()
      ->GetAllCookies(base::BindOnce(&ArclaArcData::OnCookiesHere,
                                     weak_factory_.GetWeakPtr(),
                                     std::move(done), std::move(cookies),
                                     result));
}

void ArclaArcData::OnCookiesHere(
    CookiesDone done,
    std::vector<arcla::ArcCookie> cookies,
    Cookies result,
    const std::vector<net::CanonicalCookie>& here) {
  std::set<std::tuple<std::string, std::string, std::string>> have;
  for (const net::CanonicalCookie& cookie : here) {
    if (!cookie.IsPartitioned()) {
      have.emplace(cookie.Domain(), cookie.Path(), cookie.Name());
    }
  }
  network::mojom::CookieManager* manager =
      profile_->GetDefaultStoragePartition()
          ->GetCookieManagerForBrowserProcess();
  const base::Time now = base::Time::Now();
  std::vector<std::pair<std::unique_ptr<net::CanonicalCookie>, GURL>> add;
  for (const arcla::ArcCookie& from : cookies) {
    if (!have.emplace(from.host, from.path, from.name).second) {
      ++result.kept;
      continue;
    }
    const net::CookieSameSite same_site =
        from.same_site >= 0 &&
                from.same_site <= static_cast<int>(net::CookieSameSite::kMaxValue)
            ? static_cast<net::CookieSameSite>(from.same_site)
            : net::CookieSameSite::UNSPECIFIED;
    const net::CookieSourceScheme scheme =
        from.source_scheme == 1   ? net::CookieSourceScheme::kNonSecure
        : from.source_scheme == 2 ? net::CookieSourceScheme::kSecure
        : from.secure             ? net::CookieSourceScheme::kSecure
                                  : net::CookieSourceScheme::kUnset;
    std::unique_ptr<net::CanonicalCookie> cookie =
        net::CanonicalCookie::FromStorage(
            from.name, from.value, from.host, from.path, /*creation=*/now,
            from.expires, /*last_access=*/now, /*last_update=*/now,
            from.secure, from.http_only, same_site,
            net::COOKIE_PRIORITY_DEFAULT, /*partition_key=*/std::nullopt,
            scheme, from.source_port > 0 && from.source_port < 65536
                        ? from.source_port
                        : -1,
            net::CookieSourceType::kOther,
            net::CanonicalCookieFromStorageCallSite::kCookieManager);
    if (!cookie) {
      ++result.unreadable;
      continue;
    }
    add.emplace_back(std::move(cookie), CookieSource(from));
  }
  if (add.empty()) {
    std::move(done).Run(result);
    return;
  }
  // Each one's answer says whether the store took it.
  auto counts = std::make_unique<Cookies>(result);
  Cookies* counting = counts.get();
  base::RepeatingClosure all = base::BarrierClosure(
      add.size(), base::BindOnce(
                      [](std::unique_ptr<Cookies> counts, CookiesDone done) {
                        std::move(done).Run(*counts);
                      },
                      std::move(counts), std::move(done)));
  for (auto& [cookie, source] : add) {
    // (`counting` lives until the last answer, in the barrier's callback.)
    manager->SetCanonicalCookie(
        *cookie, source, net::CookieOptions::MakeAllInclusive(),
        base::BindOnce(
            [](Cookies* counting, base::RepeatingClosure all,
               net::CookieAccessResult result) {
              if (result.status.IsInclude()) {
                ++counting->added;
              } else {
                ++counting->unreadable;
              }
              all.Run();
            },
            counting, all));
  }
}

void ArclaArcData::ImportIcons(std::vector<std::string> urls,
                               base::OnceCallback<void(int)> done) {
  // (Its own copy for the reader, made before `urls` is handed on.)
  base::OnceCallback<std::map<std::string, arcla::ArcIcon>()> read =
      base::BindOnce(&arcla::ReadArcIcons, user_data_, profiles_, urls);
  base::ThreadPool::PostTaskAndReplyWithResult(
      FROM_HERE, kReading, std::move(read),
      base::BindOnce(&ArclaArcData::OnIconsRead, weak_factory_.GetWeakPtr(),
                     std::move(urls), std::move(done)));
}

void ArclaArcData::OnIconsRead(std::vector<std::string> urls,
                               base::OnceCallback<void(int)> done,
                               std::map<std::string, arcla::ArcIcon> icons) {
  favicon::FaviconService* service = FaviconServiceFactory::GetForProfile(
      profile_, ServiceAccessType::EXPLICIT_ACCESS);
  // A page's own icon, or else its site's.
  std::vector<std::pair<GURL, const arcla::ArcIcon*>> found;
  std::set<std::string> seen;
  for (const std::string& url : urls) {
    if (!seen.insert(url).second) {
      continue;
    }
    auto icon = icons.find(url);
    if (icon == icons.end()) {
      icon = icons.find(url::Origin::Create(GURL(url)).Serialize());
    }
    if (icon != icons.end()) {
      found.emplace_back(GURL(url), &icon->second);
    }
  }
  if (!service || found.empty()) {
    std::move(done).Run(0);
    return;
  }
  const int count = static_cast<int>(found.size());
  base::RepeatingClosure all = base::BarrierClosure(
      found.size(), base::BindOnce(std::move(done), count));
  for (const auto& [page, icon] : found) {
    service->SetOnDemandFavicons(
        page, icon->icon_url, favicon_base::IconType::kFavicon,
        gfx::Image::CreateFrom1xPNGBytes(base::as_byte_span(icon->data)),
        base::BindOnce([](base::RepeatingClosure all, bool) { all.Run(); },
                       all));
  }
}
