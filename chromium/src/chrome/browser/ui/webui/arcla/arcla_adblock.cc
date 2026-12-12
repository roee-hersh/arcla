// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_adblock.h"

#include <utility>

#include "base/strings/utf_string_conversions.h"
#include "chrome/browser/arcla/adblock_constants.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/browser_window/public/browser_window_interface.h"
#include "chrome/browser/ui/extensions/extensions_toolbar_view_model.h"
#include "chrome/browser/ui/tabs/tab_strip_model.h"
#include "chrome/browser/ui/toolbar/toolbar_action_view_model.h"
#include "chrome/browser/ui/views/extensions/extensions_toolbar_desktop.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/vertical_tab_strip_region_view.h"
#include "chrome/browser/ui/views/toolbar/toolbar_view.h"
#include "components/prefs/pref_service.h"
#include "extensions/browser/disable_reason.h"
#include "extensions/browser/extension_registrar.h"
#include "extensions/browser/pending_extension_manager.h"
#include "ui/base/models/image_model.h"
#include "ui/base/models/menu_model.h"
#include "ui/base/mojom/menu_source_type.mojom.h"
#include "ui/base/webui/web_ui_util.h"
#include "ui/compositor/compositor.h"
#include "ui/gfx/geometry/rect.h"
#include "ui/gfx/geometry/size.h"
#include "ui/gfx/image/image_skia.h"
#include "ui/gfx/image/image_skia_rep.h"
#include "ui/views/controls/menu/menu_runner.h"
#include "ui/views/widget/widget.h"

namespace {

// The button is 28 x 28, as the browser's own toolbar buttons are.
constexpr int kButton = 28;

}  // namespace

ArclaAdblock::ArclaAdblock(BrowserWindowInterface* browser,
                           base::RepeatingClosure changed)
    : browser_(browser), changed_(std::move(changed)) {
  Profile* profile = browser_->GetProfile();
  if (ToolbarActionsModel* actions = ToolbarActionsModel::Get(profile)) {
    actions_observation_.Observe(actions);
  }
  // (A private window has the profile's own list of what is installed.)
  registry_observation_.Observe(
      extensions::ExtensionRegistry::Get(profile->GetOriginalProfile()));
}

ArclaAdblock::~ArclaAdblock() = default;

ArclaAdblock::Presence ArclaAdblock::presence() const {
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

ExtensionsToolbarDesktop* ArclaAdblock::Container() const {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  return view && view->toolbar() ? view->toolbar()->arcla_extensions_container()
                                 : nullptr;
}

ToolbarActionViewModel* ArclaAdblock::Action() const {
  ExtensionsToolbarDesktop* container = Container();
  return container && container->GetToolbarViewModel()
             ? container->GetToolbarViewModel()->GetActionModelForId(
                   arcla::kAdblockId)
             : nullptr;
}

ArclaAdblock::Button ArclaAdblock::button() const {
  Button button;
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  ToolbarActionViewModel* action = Action();
  content::WebContents* contents =
      browser_->GetTabStripModel()->GetActiveWebContents();
  if (!view || !action || !contents || !view->GetWidget()) {
    return button;
  }
  const ui::ImageModel model =
      action->GetIcon(contents, gfx::Size(kButton, kButton));
  const gfx::ImageSkia image = model.Rasterize(view->GetColorProvider());
  if (image.isNull()) {
    return button;
  }
  // At the screen's scale, so it is as sharp as in the browser's toolbar.
  const float scale =
      view->GetWidget()->GetCompositor()
          ? view->GetWidget()->GetCompositor()->device_scale_factor()
          : 1.0f;
  const gfx::ImageSkiaRep rep = image.GetRepresentation(scale);
  if (rep.is_null()) {
    return button;
  }
  button.shown = true;
  button.icon = webui::GetBitmapDataUrl(rep.GetBitmap());
  button.title = base::UTF16ToUTF8(action->GetTooltip(contents));
  return button;
}

void ArclaAdblock::Press(const gfx::Rect& rect) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  ExtensionsToolbarDesktop* container = Container();
  ToolbarActionViewModel* action = Action();
  if (!view || !view->arcla_sidebar_region() || !container || !action) {
    return;
  }
  if (action->IsShowingPopup()) {
    action->HidePopup();
    return;
  }
  container->ArclaSetPopupAnchor(
      view->arcla_sidebar_region()->ArclaPopupAnchorAt(rect));
  action->ExecuteUserAction(
      ToolbarActionViewModel::InvocationSource::kToolbarButton);
}

void ArclaAdblock::ShowMenu(const gfx::Rect& rect) {
  BrowserView* view = BrowserView::GetBrowserViewForBrowser(browser_);
  ToolbarActionViewModel* action = Action();
  if (!view || !view->arcla_sidebar_region() || !action) {
    return;
  }
  ui::MenuModel* model = action->GetContextMenu(
      extensions::ExtensionContextMenuModel::ContextMenuSource::kToolbarAction);
  if (!model) {
    return;
  }
  gfx::Rect at = rect;
  at.Offset(view->arcla_sidebar_region()->GetBoundsInScreen().OffsetFromOrigin());
  menu_runner_ = std::make_unique<views::MenuRunner>(
      model, views::MenuRunner::CONTEXT_MENU);
  menu_runner_->RunMenuAt(view->GetWidget(), nullptr, at,
                          views::MenuAnchorPosition::kTopLeft,
                          ui::mojom::MenuSourceType::kMouse);
}

void ArclaAdblock::Changed(const std::string& id) {
  if (id == arcla::kAdblockId) {
    changed_.Run();
  }
}

void ArclaAdblock::OnToolbarActionAdded(
    const ToolbarActionsModel::ActionId& id) {
  Changed(id);
}

void ArclaAdblock::OnToolbarActionRemoved(
    const ToolbarActionsModel::ActionId& id) {
  menu_runner_.reset();
  Changed(id);
}

void ArclaAdblock::OnToolbarActionUpdated(
    const ToolbarActionsModel::ActionId& id) {
  Changed(id);
}

void ArclaAdblock::OnToolbarModelInitialized() {
  changed_.Run();
}

void ArclaAdblock::OnToolbarPinnedActionsChanged() {}

void ArclaAdblock::OnExtensionLoaded(content::BrowserContext* browser_context,
                                     const extensions::Extension* extension) {
  Changed(extension->id());
}

void ArclaAdblock::OnExtensionUnloaded(
    content::BrowserContext* browser_context,
    const extensions::Extension* extension,
    extensions::UnloadedExtensionReason reason) {
  Changed(extension->id());
}

void ArclaAdblock::OnExtensionUninstalled(
    content::BrowserContext* browser_context,
    const extensions::Extension* extension,
    extensions::UninstallReason reason) {
  Changed(extension->id());
}
