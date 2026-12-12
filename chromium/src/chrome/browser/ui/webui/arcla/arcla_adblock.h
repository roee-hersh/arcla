// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ADBLOCK_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ADBLOCK_H_

#include <memory>
#include <string>

#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "base/scoped_observation.h"
#include "chrome/browser/ui/toolbar/toolbar_actions_model.h"
#include "extensions/browser/extension_registry.h"
#include "extensions/browser/extension_registry_observer.h"

class BrowserWindowInterface;
class ExtensionsToolbarDesktop;
class ToolbarActionViewModel;

namespace gfx {
class Rect;
}

namespace views {
class MenuRunner;
}

// The ad blocker that comes with Arcla, in one window
// (docs/firefox-design.md, "Ad blocker"): its button in the sidebar's top
// row, which is the extension's own toolbar button shown there (its icon for
// the page on screen, its panel, its right-click menu), and the line "Block
// Ads and Trackers" of the sidebar's menu, which turns the extension off and
// on as its switch on the Extensions page does.
class ArclaAdblock : public ToolbarActionsModel::Observer,
                     public extensions::ExtensionRegistryObserver {
 public:
  // What the sidebar's menu says.
  enum class Presence {
    kNone,     // this build has none and the profile never had one: no line
    kOn,       // ticked
    kOff,      // not ticked
    kRemoved,  // "(uBlock Origin Lite was removed)", greyed
  };

  // The button: `icon` is a picture (a data: address) of the extension's
  // toolbar icon for the page on screen, its badge included.
  struct Button {
    bool shown = false;
    std::string icon;
    std::string title;
    bool operator==(const Button&) const = default;
  };

  ArclaAdblock(BrowserWindowInterface* browser, base::RepeatingClosure changed);
  ArclaAdblock(const ArclaAdblock&) = delete;
  ArclaAdblock& operator=(const ArclaAdblock&) = delete;
  ~ArclaAdblock() override;

  Presence presence() const;
  // The menu's line: off, or on again.
  void SetOn(bool on);

  Button button() const;
  // A press on the button, which is at `rect` of the sidebar: the extension's
  // panel under it, or away if it is open.
  void Press(const gfx::Rect& rect);
  // The button's right-click menu, the extension's own.
  void ShowMenu(const gfx::Rect& rect);

  // ToolbarActionsModel::Observer:
  void OnToolbarActionAdded(const ToolbarActionsModel::ActionId& id) override;
  void OnToolbarActionRemoved(const ToolbarActionsModel::ActionId& id) override;
  void OnToolbarActionUpdated(const ToolbarActionsModel::ActionId& id) override;
  void OnToolbarModelInitialized() override;
  void OnToolbarPinnedActionsChanged() override;

  // extensions::ExtensionRegistryObserver:
  void OnExtensionLoaded(content::BrowserContext* browser_context,
                         const extensions::Extension* extension) override;
  void OnExtensionUnloaded(content::BrowserContext* browser_context,
                           const extensions::Extension* extension,
                           extensions::UnloadedExtensionReason reason) override;
  void OnExtensionUninstalled(content::BrowserContext* browser_context,
                              const extensions::Extension* extension,
                              extensions::UninstallReason reason) override;

 private:
  ExtensionsToolbarDesktop* Container() const;
  ToolbarActionViewModel* Action() const;
  void Changed(const std::string& id);

  raw_ptr<BrowserWindowInterface> browser_;
  base::RepeatingClosure changed_;
  std::unique_ptr<views::MenuRunner> menu_runner_;
  base::ScopedObservation<ToolbarActionsModel, ToolbarActionsModel::Observer>
      actions_observation_{this};
  base::ScopedObservation<extensions::ExtensionRegistry,
                          extensions::ExtensionRegistryObserver>
      registry_observation_{this};
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_ADBLOCK_H_
