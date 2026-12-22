// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_ARCLA_AI_H_
#define CHROME_BROWSER_ARCLA_AI_H_

#include <set>
#include <string>
#include <string_view>

#include "base/containers/span.h"
#include "url/gurl.h"

class PrefRegistrySimple;
class PrefService;

namespace arcla {

// The AI panel (docs/firefox-design.md, "AI panel"; AI_PROVIDERS, aiUrl and
// aiPrompt in the Firefox build's arcla.js): the providers a space can chat
// with, each in the person's own account on the provider's own page, and
// what is handed to them.

// {provider id: address}: the tests point the providers at stand-in pages
// they serve themselves (http and https only).
inline constexpr char kAiUrlsPref[] = "arcla.ai.urls";
// The panel's width, 320 to 640.
inline constexpr char kAiWidthPref[] = "arcla.ai.width";
// The popup over selected text (on until "Don't show this popup").
inline constexpr char kAiSelectionPopupPref[] = "arcla.ai.selectionPopup";
// The spaces whose panel is open in a window, kept with the window's
// session (the Firefox build's "arcla-ai-open"): ids, one per line.
inline constexpr char kAiOpenKey[] = "arcla-ai-open";

inline constexpr int kAiMinWidth = 320;
inline constexpr int kAiMaxWidth = 640;
inline constexpr int kAiDefaultWidth = 400;

// How a question reaches the provider's page.
enum class AiSend {
  // Typed into the page's box and sent, once the new chat has loaded.
  kSubmit,
  // In a request header of the new chat's page.
  kHeader,
  // In ?q= of the new chat's address.
  kQuery,
};

struct AiProvider {
  const char* id;
  const char* name;
  const char* url;
  AiSend send;
  // For kHeader.
  const char* header;
  // The longest prompt the provider takes, in UTF-16 units.
  size_t max;
};

base::span<const AiProvider> AiProviders();
// Null for "", "none" and anything unknown.
const AiProvider* AiProviderOf(std::string_view id);
// The provider's start address: its own, unless kAiUrlsPref names another.
GURL AiUrl(PrefService* prefs, const AiProvider& provider);

// What is asked. `kind`: "summarize" or "page" (the page on screen),
// "explain" or "selection" (text selected in it), "question" (text as
// typed).
struct AiRequest {
  std::string kind;
  std::u16string text;
  std::u16string title;
  std::string url;
  // The person's own words, in place of the kind's instruction.
  std::u16string question;
};
// What goes to the provider: a short instruction, the page's title and
// address, then the text, trimmed so that all of it fits in `max`.
std::u16string AiPrompt(const AiRequest& request, size_t max);

// The spaces whose panel is open in the window (by its session id).
const std::set<std::string>& AiOpen(int window_id);
void SetAiOpen(int window_id, std::set<std::string> spaces);
// As kept with the window's session.
std::string AiOpenText(int window_id);
void SetAiOpenText(int window_id, std::string_view text);
void ForgetAiWindow(int window_id);

void RegisterAiPrefs(PrefRegistrySimple* registry);

}  // namespace arcla

#endif  // CHROME_BROWSER_ARCLA_AI_H_
