// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_test_hooks.h"

#import <AppKit/AppKit.h>
#include <Carbon/Carbon.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>

#include <algorithm>
#include <cmath>
#include <map>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include "base/command_line.h"
#include "base/functional/bind.h"
#include "base/json/json_writer.h"
#include "base/memory/ref_counted_memory.h"
#include "base/no_destructor.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_split.h"
#include "base/strings/sys_string_conversions.h"
#include "base/values.h"
#include "content/public/browser/web_ui_data_source.h"
#include "third_party/skia/include/core/SkBitmap.h"
#include "third_party/skia/include/core/SkImageInfo.h"
#include "ui/base/hit_test.h"
#include "ui/gfx/geometry/point.h"
#include "ui/gfx/geometry/rect.h"
#include "ui/gfx/geometry/size.h"
#include "ui/gfx/geometry/skia_conversions.h"
#include "ui/gfx/image/image.h"
#include "ui/gfx/native_ui_types.h"
#include "ui/snapshot/snapshot.h"
#include "ui/views/widget/widget.h"

namespace arcla_test_hooks {

namespace {

using Reply = content::WebUIDataSource::GotDataCallback;

constexpr std::string_view kPrefix = "test/";

// The menu that is open, and where the keys so far have left the highlight:
// the menus gone into, and the item in the last of them (-1 for none).
NSMenu* __strong g_menu = nil;
NSMutableArray<NSMenu*>* g_path = nil;
NSInteger g_item = -1;

void Send(Reply reply, std::string body) {
  std::move(reply).Run(
      base::MakeRefCounted<base::RefCountedString>(std::move(body)));
}

// The browser's windows a person sees, the first opened first.
// (With `bubbles`, those with a name too: they are windows on Windows.)
NSArray<NSWindow*>* Windows(bool bubbles = false) {
  NSMutableArray<NSWindow*>* windows = [NSMutableArray array];
  for (NSWindow* window in NSApp.windows) {
    if (window.visible && (bubbles || !window.parentWindow) &&
        ((window.styleMask & NSWindowStyleMaskTitled) ||
         (bubbles && window.title.length)) &&
        views::Widget::GetWidgetForNativeWindow(gfx::NativeWindow(window))) {
      [windows addObject:window];
    }
  }
  [windows sortUsingComparator:^NSComparisonResult(NSWindow* a, NSWindow* b) {
    return [@(a.windowNumber) compare:@(b.windowNumber)];
  }];
  return windows;
}

// Every window of the browser that is on the screen: bubbles and menus too.
NSArray<NSWindow*>* Popups() {
  NSMutableArray<NSWindow*>* windows = [NSMutableArray array];
  for (NSWindow* window in NSApp.windows) {
    if (window.visible) {
      [windows addObject:window];
    }
  }
  return windows;
}

NSWindow* WindowOf(const std::map<std::string, int>& args) {
  auto id = args.find("id");
  if (id == args.end()) {
    return Windows().firstObject;
  }
  for (NSWindow* window in Popups()) {
    if (window.windowNumber == id->second) {
      return window;
    }
  }
  return nil;
}

int Arg(const std::map<std::string, int>& args, const std::string& name) {
  auto it = args.find(name);
  return it == args.end() ? 0 : it->second;
}

std::string ListWindows(NSArray<NSWindow*>* windows, bool menus = false) {
  // (The screen's top is the top of its first display.)
  const CGFloat top = NSMaxY(NSScreen.screens.firstObject.frame);
  base::ListValue list;
  for (NSWindow* window in windows) {
    const NSRect frame = window.frame;
    base::DictValue entry;
    entry.Set("id", static_cast<int>(window.windowNumber));
    entry.Set("title", base::SysNSStringToUTF8(window.title));
    entry.Set("kind", base::SysNSStringToUTF8(NSStringFromClass(window.class)));
    entry.Set("child", window.parentWindow != nil);
    base::ListValue rect;
    rect.Append(static_cast<int>(NSMinX(frame)));
    rect.Append(static_cast<int>(top - NSMaxY(frame)));
    rect.Append(static_cast<int>(NSMaxX(frame)));
    rect.Append(static_cast<int>(top - NSMinY(frame)));
    entry.Set("rect", std::move(rect));
    list.Append(std::move(entry));
  }
  // A menu inside the open one, gone into with the keys (MenuKey): it is not
  // drawn, and stands here as a window of its own, as it is on Windows.
  for (NSUInteger depth = 2; menus && depth <= g_path.count; ++depth) {
    base::DictValue entry;
    entry.Set("id", -static_cast<int>(depth));
    entry.Set("title", "");
    entry.Set("kind", "menu");
    entry.Set("child", true);
    entry.Set("rect", base::ListValue().Append(0).Append(0).Append(0).Append(0));
    list.Append(std::move(entry));
  }
  return base::WriteJson(list).value_or("[]");
}

// The picture as the tests count: one pixel a point. A display with two or
// three pixels a point gives each point the mean of its own pixels, and of no
// others: an edge that is on a point's edge stays sharp, as it is on a display
// with one pixel a point.
void SendShot(Reply reply, gfx::Size points, gfx::Image image) {
  std::string body;
  if (!image.IsEmpty() && !points.IsEmpty()) {
    const SkBitmap bitmap = image.AsBitmap();
    const int by = std::max(1, bitmap.width() / points.width());
    const uint32_t size[2] = {static_cast<uint32_t>(bitmap.width() / by),
                              static_cast<uint32_t>(bitmap.height() / by)};
    std::vector<uint8_t> full(size_t{4} * bitmap.width() * bitmap.height());
    if (bitmap.readPixels(
            SkImageInfo::Make(bitmap.width(), bitmap.height(),
                              kBGRA_8888_SkColorType, kUnpremul_SkAlphaType),
            full.data(), size_t{4} * bitmap.width(), 0, 0)) {
      body.resize(sizeof(size) + size_t{size[0]} * size[1] * 4);
      UNSAFE_BUFFERS(memcpy(body.data(), size, sizeof(size)));
      size_t out = sizeof(size);
      for (uint32_t y = 0; y < size[1]; ++y) {
        for (uint32_t x = 0; x < size[0]; ++x) {
          for (int channel = 0; channel < 4; ++channel) {
            int sum = 0;
            for (int dy = 0; dy < by; ++dy) {
              for (int dx = 0; dx < by; ++dx) {
                sum += UNSAFE_BUFFERS(
                    full[(size_t{y} * by + dy) * bitmap.width() * 4 +
                         (size_t{x} * by + dx) * 4 + channel]);
              }
            }
            UNSAFE_BUFFERS(body[out++]) =
                static_cast<char>((sum + by * by / 2) / (by * by));
          }
        }
      }
    }
  }
  Send(std::move(reply), std::move(body));
}

// A bubble (a window inside another: the extensions menu, a restore bubble) is
// not one the system gives a picture of by itself. It is cut out of a picture
// of the window it belongs to, taken with the windows inside it.
void ShotOfChild(NSWindow* window, Reply reply) API_AVAILABLE(macos(14.4)) {
  NSWindow* root = window;
  while (root.parentWindow) {
    root = root.parentWindow;
  }
  const NSInteger number = root.windowNumber;
  // (From the root's top left, down.)
  const NSRect in_root =
      NSMakeRect(NSMinX(window.frame) - NSMinX(root.frame),
                 NSMaxY(root.frame) - NSMaxY(window.frame),
                 NSWidth(window.frame), NSHeight(window.frame));
  __block Reply held = std::move(reply);
  const gfx::Size points(NSWidth(in_root), NSHeight(in_root));
  const NSRect window_frame = window.frame;
  [SCShareableContent getCurrentProcessShareableContentWithCompletionHandler:^(
                          SCShareableContent* content, NSError* error) {
    SCWindow* found = nil;
    for (SCWindow* candidate in content.windows) {
      if (candidate.windowID == number) {
        found = candidate;
      }
    }
    if (!found) {
      dispatch_async(dispatch_get_main_queue(), ^{
        Send(std::move(held), std::string());
      });
      return;
    }
    SCContentFilter* filter =
        [[SCContentFilter alloc] initWithDesktopIndependentWindow:found];
    SCStreamConfiguration* config = [[SCStreamConfiguration alloc] init];
    // What the filter takes in is the root and the windows inside it; where
    // that is on the screen is the filter's to say. All of it is taken, and
    // the bubble cut out of it.
    const CGRect all = filter.contentRect;
    const CGFloat scale = filter.pointPixelScale;
    const CGFloat screen_top = NSMaxY(NSScreen.screens.firstObject.frame);
    const gfx::Rect cut((NSMinX(window_frame) - CGRectGetMinX(all)) * scale,
                        (screen_top - NSMaxY(window_frame) -
                         CGRectGetMinY(all)) *
                            scale,
                        NSWidth(window_frame) * scale,
                        NSHeight(window_frame) * scale);
    config.width = CGRectGetWidth(all) * scale;
    config.height = CGRectGetHeight(all) * scale;
    config.showsCursor = NO;
    config.ignoreShadowsSingleWindow = YES;
    config.ignoreGlobalClipSingleWindow = YES;
    config.includeChildWindows = YES;
    [SCScreenshotManager
        captureImageWithFilter:filter
                 configuration:config
             completionHandler:^(CGImageRef picture, NSError* error2) {
               NSImage* image =
                   picture ? [[NSImage alloc] initWithCGImage:picture
                                                         size:NSZeroSize]
                           : nil;
               dispatch_async(dispatch_get_main_queue(), ^{
                 SkBitmap part;
                 if (image) {
                   const SkBitmap whole = gfx::Image(image).AsBitmap();
                   gfx::Rect inside = cut;
                   inside.Intersect(gfx::Rect(whole.width(), whole.height()));
                   // (A bubble that stands out of what was taken has no
                   // picture: better none than a wrong one.)
                   if (inside == cut) {
                     whole.extractSubset(&part, gfx::RectToSkIRect(cut));
                   }
                 }
                 SendShot(std::move(held), points,
                          part.drawsNothing()
                              ? gfx::Image()
                              : gfx::Image::CreateFrom1xBitmap(part));
               });
             }];
  }];
}

// The mouse events posted here and not handled yet: IgnoreRealMouse lets
// these through and no other.
NSMutableArray<NSEvent*>* Posted() {
  static NSMutableArray<NSEvent*>* posted = [[NSMutableArray alloc] init];
  return posted;
}

// Events go to the application's queue with the window's number: they reach
// the window as a person's would, whatever is in front on the screen.
void Post(NSEvent* event) {
  if (event.type == NSEventTypeMouseMoved ||
      event.type == NSEventTypeLeftMouseDown ||
      event.type == NSEventTypeLeftMouseUp ||
      event.type == NSEventTypeLeftMouseDragged) {
    [Posted() addObject:event];
  }
  [NSApp postEvent:event atStart:NO];
}

// Replies held until the events posted before them have been handled: an
// event of the application's own follows them in the queue, and the reply goes
// when it is taken out. (The browser watches some keys, such as Control let go,
// as they are taken out: a test's next key must not come first.)
constexpr short kHandled = 0x4172;

std::map<NSInteger, Reply>& Waiting() {
  static base::NoDestructor<std::map<NSInteger, Reply>> waiting;
  return *waiting;
}

void ReplyWhenHandled(Reply reply) {
  static id monitor = [NSEvent
      addLocalMonitorForEventsMatchingMask:NSEventMaskApplicationDefined
                                   handler:^NSEvent*(NSEvent* event) {
                                     if (event.subtype != kHandled) {
                                       return event;
                                     }
                                     auto it = Waiting().find(event.data1);
                                     if (it != Waiting().end()) {
                                       Reply held = std::move(it->second);
                                       Waiting().erase(it);
                                       Send(std::move(held), "ok");
                                     }
                                     return nil;
                                   }];
  (void)monitor;
  static NSInteger next = 0;
  Waiting().emplace(++next, std::move(reply));
  Post([NSEvent otherEventWithType:NSEventTypeApplicationDefined
                          location:NSZeroPoint
                     modifierFlags:0
                         timestamp:0
                      windowNumber:0
                           context:nil
                           subtype:kHandled
                             data1:next
                             data2:0]);
}

// A test's mouse is CDP's and this file's alone: the real pointer, wherever it
// is, must not move into a test's window, end a drag the test is making (a
// sidebar grown under the pointer has the system send a move with no button
// down), or hover anything. An event posted here is known by its type and
// time (the queue keeps neither the event number it was made with nor
// every bit of its time).
void IgnoreRealMouse() {
  static id monitor = [NSEvent
      addLocalMonitorForEventsMatchingMask:
          NSEventMaskMouseMoved | NSEventMaskMouseEntered |
          NSEventMaskMouseExited | NSEventMaskLeftMouseDown |
          NSEventMaskLeftMouseUp | NSEventMaskLeftMouseDragged |
          NSEventMaskRightMouseDown | NSEventMaskRightMouseUp |
          NSEventMaskRightMouseDragged | NSEventMaskOtherMouseDown |
          NSEventMaskOtherMouseUp | NSEventMaskOtherMouseDragged |
          NSEventMaskScrollWheel | NSEventMaskCursorUpdate
                                   handler:^NSEvent*(NSEvent* event) {
                                     NSMutableArray<NSEvent*>* posted =
                                         Posted();
                                     for (NSUInteger i = 0; i < posted.count;
                                          ++i) {
                                       NSEvent* ours = posted[i];
                                       if (ours == event ||
                                           (ours.type == event.type &&
                                            std::abs(ours.timestamp -
                                                     event.timestamp) <
                                                1e-6)) {
                                         [posted removeObjectAtIndex:i];
                                         return event;
                                       }
                                     }
                                     return nil;
                                   }];
  (void)monitor;
}

void Click(NSWindow* window, int x, int y) {
  const NSPoint at = NSMakePoint(x, NSHeight(window.frame) - y);
  for (NSEventType type : {NSEventTypeMouseMoved, NSEventTypeLeftMouseDown,
                           NSEventTypeLeftMouseUp}) {
    Post([NSEvent mouseEventWithType:type
                            location:at
                       modifierFlags:0
                           timestamp:NSProcessInfo.processInfo.systemUptime
                        windowNumber:window.windowNumber
                             context:nil
                         eventNumber:0
                          clickCount:type == NSEventTypeMouseMoved ? 0 : 1
                            pressure:type == NSEventTypeLeftMouseDown ? 1 : 0]);
  }
}

void ControlUp(NSWindow* window) {
  Post([NSEvent keyEventWithType:NSEventTypeFlagsChanged
                        location:NSZeroPoint
                   modifierFlags:0
                       timestamp:NSProcessInfo.processInfo.systemUptime
                    windowNumber:window.windowNumber
                         context:nil
                      characters:@""
     charactersIgnoringModifiers:@""
                       isARepeat:NO
                         keyCode:kVK_Control]);
}

void Drag(NSWindow* window, int x, int y, int to_x, int to_y) {
  const CGFloat height = NSHeight(window.frame);
  const int steps = 10;
  for (int i = -2; i <= steps + 1; ++i) {
    const NSEventType type = i == -2   ? NSEventTypeMouseMoved
                             : i == -1 ? NSEventTypeLeftMouseDown
                             : i > steps ? NSEventTypeLeftMouseUp
                                         : NSEventTypeLeftMouseDragged;
    const int at = i < 0 ? 0 : i > steps ? steps : i;
    Post([NSEvent
        mouseEventWithType:type
                  location:NSMakePoint(x + (to_x - x) * at / steps,
                                       height - (y + (to_y - y) * at / steps))
             modifierFlags:0
                 timestamp:NSProcessInfo.processInfo.systemUptime
              windowNumber:window.windowNumber
                   context:nil
               eventNumber:0
                clickCount:type == NSEventTypeMouseMoved ? 0 : 1
                  pressure:type == NSEventTypeLeftMouseUp ? 0 : 1]);
  }
}

// A key for a window, named as Windows names it. False for one not known.
bool Key(NSWindow* window, int vk) {
  int code = 0;
  NSString* characters = @"";
  switch (vk) {
    case 27:
      code = kVK_Escape;
      characters = @"\x1b";
      break;
    case 13:
      code = kVK_Return;
      characters = @"\r";
      break;
    case 9:
      code = kVK_Tab;
      characters = @"\t";
      break;
    case 32:
      code = kVK_Space;
      characters = @" ";
      break;
    case 37:
      code = kVK_LeftArrow;
      characters = [NSString stringWithFormat:@"%C", (unichar)NSLeftArrowFunctionKey];
      break;
    case 38:
      code = kVK_UpArrow;
      characters = [NSString stringWithFormat:@"%C", (unichar)NSUpArrowFunctionKey];
      break;
    case 39:
      code = kVK_RightArrow;
      characters = [NSString stringWithFormat:@"%C", (unichar)NSRightArrowFunctionKey];
      break;
    case 40:
      code = kVK_DownArrow;
      characters = [NSString stringWithFormat:@"%C", (unichar)NSDownArrowFunctionKey];
      break;
    default:
      return false;
  }
  for (NSEventType type : {NSEventTypeKeyDown, NSEventTypeKeyUp}) {
    Post([NSEvent keyEventWithType:type
                          location:NSZeroPoint
                     modifierFlags:vk >= 37 && vk <= 40
                                       ? NSEventModifierFlagFunction |
                                             NSEventModifierFlagNumericPad
                                       : 0
                         timestamp:NSProcessInfo.processInfo.systemUptime
                      windowNumber:window.windowNumber
                           context:nil
                        characters:characters
       charactersIgnoringModifiers:characters
                         isARepeat:NO
                           keyCode:code]);
  }
  return true;
}

// --- Menus. Arcla's are the system's (views::MenuRunner::CONTEXT_MENU), which
// take no events but a person's while they are open. The tests name the keys a
// person would press; what those would choose is done to the menu itself.

void WatchMenus() {
  static bool watching = false;
  if (watching) {
    return;
  }
  watching = true;
  NSNotificationCenter* center = NSNotificationCenter.defaultCenter;
  [center addObserverForName:NSMenuDidBeginTrackingNotification
                      object:nil
                       queue:nil
                  usingBlock:^(NSNotification* note) {
                    NSMenu* menu = note.object;
                    // (Not the menu bar, and not a menu inside the open one.)
                    if (menu == NSApp.mainMenu || menu.supermenu) {
                      return;
                    }
                    g_menu = menu;
                    g_path = [NSMutableArray arrayWithObject:menu];
                    g_item = -1;
                  }];
  [center addObserverForName:NSMenuDidEndTrackingNotification
                      object:nil
                       queue:nil
                  usingBlock:^(NSNotification* note) {
                    if (note.object == g_menu) {
                      g_menu = nil;
                      g_path = nil;
                    }
                  }];
}

base::ListValue ItemsOf(NSMenu* menu) {
  base::ListValue items;
  for (NSMenuItem* item in menu.itemArray) {
    if (item.hidden) {
      continue;
    }
    base::DictValue entry;
    entry.Set("title", base::SysNSStringToUTF8(item.title));
    entry.Set("separator", static_cast<bool>(item.separatorItem));
    entry.Set("enabled", static_cast<bool>(item.enabled));
    entry.Set("checked", item.state == NSControlStateValueOn);
    if (item.submenu) {
      [item.submenu update];
      entry.Set("items", ItemsOf(item.submenu));
    }
    items.Append(std::move(entry));
  }
  return items;
}

bool CanHave(NSMenuItem* item) {
  return !item.hidden && !item.separatorItem && item.enabled;
}

// One key, as a person's in the open menu. False once the menu is gone.
bool MenuKey(int vk) {
  if (!g_menu) {
    return false;
  }
  NSMenu* menu = g_path.lastObject;
  const NSInteger count = menu.numberOfItems;
  if (vk == 40 || vk == 38) {  // Down, Up
    const NSInteger step = vk == 40 ? 1 : -1;
    NSInteger at = g_item;
    for (NSInteger tries = 0; tries < count; ++tries) {
      at = at < 0 ? (step > 0 ? 0 : count - 1) : (at + step + count) % count;
      if (CanHave([menu itemAtIndex:at])) {
        g_item = at;
        break;
      }
    }
    return true;
  }
  if (vk == 27 || vk == 37) {  // Escape, Left
    if (g_path.count > 1) {
      NSMenu* inner = g_path.lastObject;
      [g_path removeLastObject];
      g_item = [g_path.lastObject indexOfItemWithSubmenu:inner];
    } else if (vk == 27) {
      [g_menu cancelTrackingWithoutAnimation];
    }
    return true;
  }
  if (g_item < 0 || (vk != 13 && vk != 39 && vk != 32)) {
    return true;
  }
  NSMenuItem* item = [menu itemAtIndex:g_item];
  if (item.submenu) {  // Enter, Right
    [item.submenu update];
    [g_path addObject:item.submenu];
    g_item = -1;
    // (As the keyboard does: the first item of a menu gone into is lit.)
    MenuKey(40);
    return true;
  }
  if (vk != 39) {
    NSMenu* root = g_menu;
    [menu performActionForItemAtIndex:g_item];
    [root cancelTrackingWithoutAnimation];
  }
  return true;
}

bool ShouldHandle(const std::string& path) {
  return path.starts_with(kPrefix);
}

void Handle(const std::string& path, Reply reply) {
  const std::string_view rest = std::string_view(path).substr(kPrefix.size());
  const size_t mark = rest.find('?');
  const std::string_view verb = rest.substr(0, mark);
  std::map<std::string, int> args;
  if (mark != std::string_view::npos) {
    base::StringPairs pairs;
    base::SplitStringIntoKeyValuePairs(rest.substr(mark + 1), '=', '&',
                                       &pairs);
    for (const auto& [name, value] : pairs) {
      int number = 0;
      if (base::StringToInt(value, &number)) {
        args[name] = number;
      }
    }
  }

  if (verb == "windows") {
    Send(std::move(reply), ListWindows(Windows(args.contains("bubbles"))));
    return;
  }
  if (verb == "popups") {
    Send(std::move(reply), ListWindows(Popups(), /*menus=*/true));
    return;
  }
  if (verb == "menu") {
    // What is open, then the key if one is named.
    if (!g_menu) {
      Send(std::move(reply), "null");
      return;
    }
    if (args.contains("vk")) {
      MenuKey(Arg(args, "vk"));
      Send(std::move(reply), "ok");
      return;
    }
    [g_menu update];
    Send(std::move(reply), base::WriteJson(ItemsOf(g_menu)).value_or("null"));
    return;
  }
  if (verb == "mainmenu") {
    // The menu bar's menus and items: [[menu, item, enabled for the window,
    // the menu's place, the item's place], ...]. With menu=M&item=I, that item is chosen for the window, as a
    // click on it would (no real mouse).
    NSWindow* window = WindowOf(args);
    NSMenu* bar = NSApp.mainMenu;
    // (The window's own commands, else the app's: AppController's.)
    auto target_of = [&](NSMenuItem* item) -> id {
      if (!window || !item.action) {
        return nil;
      }
      id target = [NSApp targetForAction:item.action to:window from:item];
      return [target respondsToSelector:item.action]
                 ? target
                 : [NSApp targetForAction:item.action to:nil from:item];
    };
    auto enabled = [&](NSMenuItem* item) {
      id target = target_of(item);
      if (!item.action || !target) {
        return false;
      }
      return ![target respondsToSelector:@selector(validateUserInterfaceItem:)] ||
             static_cast<bool>([target validateUserInterfaceItem:item]);
    };
    if (args.contains("menu") && args.contains("item")) {
      const NSInteger m = Arg(args, "menu");
      const NSInteger i = Arg(args, "item");
      NSMenu* menu = m >= 0 && m < bar.numberOfItems
                         ? [bar itemAtIndex:m].submenu
                         : nil;
      NSMenuItem* item =
          menu && i >= 0 && i < menu.numberOfItems ? [menu itemAtIndex:i] : nil;
      if (!item || !enabled(item)) {
        Send(std::move(reply), "disabled");
        return;
      }
      [NSApp sendAction:item.action to:target_of(item) from:item];
      Send(std::move(reply), "ok");
      return;
    }
    base::ListValue out;
    for (NSInteger m = 0; m < bar.numberOfItems; ++m) {
      NSMenu* menu = [bar itemAtIndex:m].submenu;
      [menu update];
      for (NSInteger i = 0; i < menu.numberOfItems; ++i) {
        NSMenuItem* item = [menu itemAtIndex:i];
        out.Append(base::ListValue()
                       .Append(base::SysNSStringToUTF8(menu.title))
                       .Append(base::SysNSStringToUTF8(item.title))
                       .Append(!item.separatorItem && enabled(item))
                       .Append(static_cast<int>(m))
                       .Append(static_cast<int>(i)));
      }
    }
    Send(std::move(reply), base::WriteJson(out).value_or("null"));
    return;
  }
  NSWindow* window = WindowOf(args);
  if (!window) {
    Send(std::move(reply), "no window");
    return;
  }
  if (verb == "shot") {
    // (One pixel a point, as the tests count, whatever the display has.)
    const gfx::Size size(NSWidth(window.frame), NSHeight(window.frame));
    if (window.parentWindow) {
      if (@available(macOS 14.4, *)) {
        ShotOfChild(window, std::move(reply));
      } else {
        Send(std::move(reply), std::string());
      }
      return;
    }
    ui::GrabWindowSnapshot(
        gfx::NativeWindow(window), gfx::Rect(size),
        base::BindOnce(&SendShot, std::move(reply), size));
    return;
  }
  if (verb == "hit") {
    views::Widget* widget =
        views::Widget::GetWidgetForNativeWindow(gfx::NativeWindow(window));
    // (A system menu, for one, is not a window of the browser's views.)
    if (!widget) {
      Send(std::move(reply), "no widget");
      return;
    }
    const int code = widget->GetNonClientComponent(
        gfx::Point(Arg(args, "x"), Arg(args, "y")));
    Send(std::move(reply), code == HTCAPTION  ? "caption"
                           : code == HTCLIENT ? "client"
                                              : base::NumberToString(code));
    return;
  }
  if (verb == "click") {
    Click(window, Arg(args, "x"), Arg(args, "y"));
  } else if (verb == "drag") {
    Drag(window, Arg(args, "x"), Arg(args, "y"), Arg(args, "tox"),
         Arg(args, "toy"));
  } else if (verb == "key" && Key(window, Arg(args, "vk"))) {
  } else if (verb == "close") {
    [window performClose:nil];
  } else if (verb == "keyup" && Arg(args, "vk") == 17) {
    ControlUp(window);
    ReplyWhenHandled(std::move(reply));
    return;
  } else {
    Send(std::move(reply), "unknown");
    return;
  }
  Send(std::move(reply), "ok");
}

}  // namespace

void AddTo(content::WebUIDataSource* source) {
  if (base::CommandLine::ForCurrentProcess()->HasSwitch(kSwitch)) {
    WatchMenus();
    IgnoreRealMouse();
    source->SetRequestFilter(base::BindRepeating(&ShouldHandle),
                             base::BindRepeating(&Handle));
  }
}

}  // namespace arcla_test_hooks
