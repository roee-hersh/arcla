// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SHEET_H_
#define CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SHEET_H_

#include <optional>
#include <string>
#include <vector>

#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "base/scoped_observation.h"
#include "ui/base/metadata/metadata_header_macros.h"
#include "ui/views/controls/webview/webview.h"
#include "ui/views/view_observer.h"

class BrowserView;

// A sheet over the window (the Firefox build's #arcla-arc: Export Spaces,
// Import Spaces, Import from Arc): chrome://arcla/sheet.html in a
// see-through WebView that covers the window. The page dims the window and
// draws the card, 400 wide, in the middle. A sheet says something and has
// buttons; it stays until one is chosen (Esc is the one marked `cancel`).
class ArclaSheet : public views::WebView, public views::ViewObserver {
  METADATA_HEADER(ArclaSheet, views::WebView)

 public:
  // A line of a list: a space's colour (or none), a name, and a count at
  // the end.
  struct Item {
    std::string swatch;
    std::string name;
    std::string count;
  };
  struct Button {
    std::string id;
    std::string label;
    bool primary = false;
  };
  // What a sheet shows, top to bottom.
  struct Content {
    Content();
    Content(const Content&);
    Content(Content&&);
    Content& operator=(const Content&);
    Content& operator=(Content&&);
    ~Content();

    std::string title;
    // A line with a mark: "ok" (a tick) or "warn" (!); empty for none.
    std::string status_kind;
    std::string status_text;
    // A file's name.
    std::string file;
    // A list: its heading, then its lines.
    std::string section;
    std::vector<Item> items;
    std::vector<std::string> paragraphs;
    std::vector<std::string> notes;
    // Something is being done: a bar, and Esc does nothing.
    bool busy = false;
    std::vector<Button> buttons;
    // The button Esc stands for; empty: Esc closes the sheet and nothing is
    // chosen.
    std::string cancel;
  };
  // The button chosen (its id); empty when the sheet was closed with Esc and
  // has no cancel button.
  using Chosen = base::RepeatingCallback<void(const std::string& id)>;

  // The page's side, in the browser (ArclaSheetHandler).
  class Client {
   public:
    virtual void ShowSheet(const Content& content) = 0;
    virtual void ShowShortcuts() = 0;
    virtual void SheetDestroying() = 0;

   protected:
    virtual ~Client() = default;
  };

  explicit ArclaSheet(BrowserView* browser_view);
  ArclaSheet(const ArclaSheet&) = delete;
  ArclaSheet& operator=(const ArclaSheet&) = delete;
  ~ArclaSheet() override;

  // Shows a sheet, in place of the one shown. `chosen` is run for a button;
  // the sheet stays until Close() or another Show().
  void Show(Content content, Chosen chosen);
  // The shortcut editor (docs/firefox-design.md, "Keyboard shortcuts"), in
  // place of a sheet: the page's own card, 560 wide. It closes itself (Done,
  // Esc).
  void ShowShortcuts();
  bool shortcuts_open() const { return shortcuts_open_; }
  void Close();
  bool IsOpen() const { return GetVisible(); }
  const std::optional<Content>& content() const { return content_; }

  // From the page: a button, or Esc (empty).
  void Choose(const std::string& id);
  void SetClient(Client* client);

  // views::ViewObserver:
  void OnViewBoundsChanged(views::View* observed_view) override;
  void OnViewIsDeleting(views::View* observed_view) override;

  // views::WebView:
  bool HandleContextMenu(content::RenderFrameHost& render_frame_host,
                         const content::ContextMenuParams& params) override;

 private:
  const raw_ptr<BrowserView> browser_view_;
  raw_ptr<Client> client_ = nullptr;
  // Brings the view over the window, with the focus.
  void Reveal();

  std::optional<Content> content_;
  Chosen chosen_;
  bool shortcuts_open_ = false;
  base::ScopedObservation<views::View, views::ViewObserver> observation_{this};
};

#endif  // CHROME_BROWSER_UI_VIEWS_FRAME_ARCLA_SHEET_H_
