// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_adblock.h"

#include "chrome/browser/arcla/adblock_constants.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "components/prefs/pref_service.h"
#include "extensions/browser/disable_reason.h"
#include "extensions/browser/extension_registrar.h"
#include "extensions/browser/extension_registry.h"
#include "extensions/browser/pending_extension_manager.h"

ArclaAdblock::ArclaAdblock(BrowserWindowInterface* browser)
    : browser_(browser) {}

ArclaAdblock::~ArclaAdblock() = default;

ArclaAdblock::Presence ArclaAdblock::presence() const {
  // (A private window has the profile's own list of what is installed.)
  Profile* profile = browser_->GetProfile()->GetOriginalProfile();
  extensions::ExtensionRegistry* registry =
      extensions::ExtensionRegistry::Get(profile);
  if (registry->enabled_extensions().Contains(arcla::kAdblockId)) {
    return Presence::kOn;
  }
  if (registry->GetInstalledExtension(arcla::kAdblockId)) {
    return Presence::kOff;
  }
  if (!profile->GetPrefs()->GetBoolean(arcla::kAdblockInstalledPref)) {
    return Presence::kNone;
  }
  // Handed to the installer and not there yet (the first seconds of a new
  // profile): on its way, not removed.
  return extensions::PendingExtensionManager::Get(profile)->IsIdPending(
             arcla::kAdblockId)
             ? Presence::kOn
             : Presence::kRemoved;
}

void ArclaAdblock::SetOn(bool on) {
  Profile* profile = browser_->GetProfile()->GetOriginalProfile();
  if (!extensions::ExtensionRegistry::Get(profile)->GetInstalledExtension(
          arcla::kAdblockId)) {
    return;
  }
  extensions::ExtensionRegistrar* registrar =
      extensions::ExtensionRegistrar::Get(profile);
  if (on) {
    registrar->EnableExtension(arcla::kAdblockId);
  } else {
    registrar->DisableExtension(
        arcla::kAdblockId, {extensions::disable_reason::DISABLE_USER_ACTION});
  }
}
