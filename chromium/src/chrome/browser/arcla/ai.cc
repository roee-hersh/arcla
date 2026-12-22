// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/arcla/ai.h"

#include <algorithm>
#include <map>
#include <utility>
#include <vector>

#include "base/no_destructor.h"
#include "base/strings/string_split.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/values.h"
#include "components/prefs/pref_registry_simple.h"
#include "components/prefs/pref_service.h"

namespace arcla {

namespace {

// AI_PROVIDERS in arcla.js.
constexpr AiProvider kProviders[] = {
    {"claude", "Claude", "https://claude.ai/new", AiSend::kSubmit, "", 14150},
    {"chatgpt", "ChatGPT", "https://chatgpt.com", AiSend::kSubmit, "", 9350},
    {"gemini", "Gemini", "https://gemini.google.com", AiSend::kHeader,
     "X-Firefox-Gemini", 45000},
    {"copilot", "Copilot", "https://copilot.microsoft.com/?form=MOZCMC",
     AiSend::kQuery, "", 3260},
    {"lechat", "Le Chat", "https://chat.mistral.ai/chat", AiSend::kQuery, "",
     13350},
};

std::map<int, std::set<std::string>>& OpenSets() {
  static base::NoDestructor<std::map<int, std::set<std::string>>> sets;
  return *sets;
}

std::u16string Join(const std::vector<std::u16string>& parts) {
  std::vector<std::u16string> kept;
  for (const std::u16string& part : parts) {
    if (!part.empty()) {
      kept.push_back(part);
    }
  }
  return base::JoinString(kept, u"\n\n");
}

}  // namespace

base::span<const AiProvider> AiProviders() {
  return kProviders;
}

const AiProvider* AiProviderOf(std::string_view id) {
  for (const AiProvider& provider : kProviders) {
    if (id == provider.id) {
      return &provider;
    }
  }
  return nullptr;
}

GURL AiUrl(PrefService* prefs, const AiProvider& provider) {
  if (const std::string* other =
          prefs->GetDict(kAiUrlsPref).FindString(provider.id)) {
    const GURL url(*other);
    if (url.is_valid() && url.SchemeIsHTTPOrHTTPS()) {
      return url;
    }
  }
  return GURL(provider.url);
}

std::u16string AiPrompt(const AiRequest& request, size_t max) {
  if (request.kind == "question") {
    return request.text.substr(0, max);
  }
  std::u16string lead = request.question;
  if (lead.empty()) {
    if (request.kind == "summarize") {
      lead = u"Summarize this page in short, scannable bullet points. Keep "
             u"the facts exact.";
    } else if (request.kind == "page") {
      lead = u"Here is the page I am reading. Read it, then answer my "
             u"questions about it.";
    } else if (request.kind == "explain") {
      lead = u"Explain this in plain words:";
    } else if (request.kind == "selection") {
      lead = u"Here is a passage I selected on a page. Read it, then answer "
             u"my questions about it.";
    }
  }
  std::vector<std::u16string> source_lines;
  if (!request.title.empty()) {
    source_lines.push_back(u"Page: " + request.title);
  }
  if (!request.url.empty()) {
    source_lines.push_back(base::UTF8ToUTF16(request.url));
  }
  const std::u16string source = base::JoinString(source_lines, u"\n");
  // The instruction and the source, with an empty place for the text: after
  // the instruction when explaining, last otherwise.
  const bool explain = request.kind == "explain";
  std::vector<std::u16string> parts =
      explain ? std::vector<std::u16string>{lead, u"", source}
              : std::vector<std::u16string>{lead, source, u""};
  const size_t used = base::JoinString(parts, u"\n\n").size();
  const size_t room = max > used ? max - used : 0;
  std::u16string body = request.text;
  if (body.size() > room) {
    body = body.substr(0, room > 0 ? room - 1 : 0) + u"…";
  }
  parts[explain ? 1 : 2] = body;
  return Join(parts);
}

const std::set<std::string>& AiOpen(int window_id) {
  return OpenSets()[window_id];
}

void SetAiOpen(int window_id, std::set<std::string> spaces) {
  OpenSets()[window_id] = std::move(spaces);
}

std::string AiOpenText(int window_id) {
  const std::set<std::string>& open = AiOpen(window_id);
  return base::JoinString(std::vector<std::string>(open.begin(), open.end()),
                          "\n");
}

void SetAiOpenText(int window_id, std::string_view text) {
  std::set<std::string> open;
  for (const std::string& id : base::SplitString(
           text, "\n", base::TRIM_WHITESPACE, base::SPLIT_WANT_NONEMPTY)) {
    open.insert(id);
  }
  SetAiOpen(window_id, std::move(open));
}

void ForgetAiWindow(int window_id) {
  OpenSets().erase(window_id);
}

void RegisterAiPrefs(PrefRegistrySimple* registry) {
  registry->RegisterDictionaryPref(kAiUrlsPref);
  registry->RegisterIntegerPref(kAiWidthPref, kAiDefaultWidth);
  registry->RegisterBooleanPref(kAiSelectionPopupPref, true);
}

}  // namespace arcla
