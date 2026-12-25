// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/tab_data.h"

#include "base/no_destructor.h"
#include "base/strings/string_util.h"
#include "content/public/browser/web_contents.h"

namespace arcla {

namespace {

base::RepeatingCallbackList<void(content::WebContents*)>& Changed() {
  static base::NoDestructor<
      base::RepeatingCallbackList<void(content::WebContents*)>>
      list;
  return *list;
}

}  // namespace

TabData::TabData(content::WebContents* contents)
    : content::WebContentsUserData<TabData>(*contents) {}

TabData::~TabData() = default;

// static
std::string TabData::Get(content::WebContents* contents,
                         std::string_view key) {
  const auto& values = All(contents);
  const auto found = values.find(std::string(key));
  return found == values.end() ? std::string() : found->second;
}

// static
void TabData::Set(content::WebContents* contents,
                  std::string_view key,
                  std::string_view value) {
  if (!contents) {
    return;
  }
  CreateForWebContents(contents);
  auto& values = FromWebContents(contents)->values_;
  const auto found = values.find(std::string(key));
  if (value.empty()) {
    if (found == values.end()) {
      return;
    }
    values.erase(found);
  } else {
    if (found != values.end() && found->second == value) {
      return;
    }
    values[std::string(key)] = std::string(value);
  }
  Changed().Notify(contents);
}

// static
bool TabData::IsPlaceholder(content::WebContents* contents) {
  return Get(contents, kPlaceholderKey) == "1";
}

// static
base::CallbackListSubscription TabData::AddChangedCallback(
    base::RepeatingCallback<void(content::WebContents*)> callback) {
  return Changed().Add(std::move(callback));
}

// static
bool TabData::IsPinnedRow(content::WebContents* contents) {
  return Get(contents, kPinnedKey) == "1";
}

// static
bool TabData::IsHolder(content::WebContents* contents) {
  return Get(contents, kHolderKey) == "1";
}

// static
const std::map<std::string, std::string>& TabData::All(
    content::WebContents* contents) {
  static const base::NoDestructor<std::map<std::string, std::string>> none;
  const TabData* data = contents ? FromWebContents(contents) : nullptr;
  return data ? data->values_ : *none;
}

// static
void TabData::RestoreFromExtraData(
    content::WebContents* contents,
    const std::map<std::string, std::string>& extra_data) {
  for (const auto& [key, value] : extra_data) {
    if (base::StartsWith(key, "arcla.")) {
      Set(contents, key, value);
    }
  }
}

WEB_CONTENTS_USER_DATA_KEY_IMPL(TabData);

}  // namespace arcla
