// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_TEST_HOOKS_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_TEST_HOOKS_H_

namespace content {
class WebUIDataSource;
}

// What the interface tests (chromium/test/cdp.py) ask a window on a Mac, where
// nothing outside the browser can ask it without the person's mouse, keyboard
// or permission to record the screen. Only in a browser started with
// --arcla-test-hooks, and only for Arcla's own pages:
//
//   chrome://arcla/test/windows             its windows, as JSON
//   chrome://arcla/test/shot?id=N           a window as drawn: its width and
//                                           height (two 32-bit numbers), then
//                                           four bytes a pixel: B, G, R, A
//   chrome://arcla/test/hit?id=N&x=X&y=Y    "caption", "client" or a number
//   chrome://arcla/test/click?id=N&x=X&y=Y  a click, as an event of the window
//   chrome://arcla/test/keyup?id=N&vk=17    Control let go (answered once handled)
//   chrome://arcla/test/drag?id=N&x=X&y=Y&tox=X&toy=Y   a drag, likewise
//   chrome://arcla/test/key?id=N&vk=27      Escape, Enter, Tab or Space for it
//   chrome://arcla/test/close?id=N          its close button
//   chrome://arcla/test/popups              every window on the screen: bubbles
//                                           and menus too
//   chrome://arcla/test/menu                the open menu's items, as JSON
//   chrome://arcla/test/menu?vk=40          what an arrow, Enter or Escape
//                                           would do in it
//   chrome://arcla/test/mainmenu            the menu bar's items, as JSON:
//                                           [menu, item, enabled, M, I] each
//   chrome://arcla/test/mainmenu?menu=M&item=I   that item chosen
//
// `id` may be left out: the window that was opened first. x and y count from
// the window's top left.
namespace arcla_test_hooks {

inline constexpr char kSwitch[] = "arcla-test-hooks";

void AddTo(content::WebUIDataSource* source);

}  // namespace arcla_test_hooks

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_TEST_HOOKS_H_
