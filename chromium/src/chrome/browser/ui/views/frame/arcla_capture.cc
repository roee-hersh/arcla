// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/views/frame/arcla_capture.h"

#include <optional>
#include <string>
#include <vector>

#include "base/command_line.h"
#include "base/files/file_path.h"
#include "base/files/file_util.h"
#include "base/functional/bind.h"
#include "base/task/bind_post_task.h"
#include "base/task/thread_pool.h"
#include "base/time/time.h"
#include "chrome/browser/arcla/clean_link.h"
#include "chrome/browser/profiles/profile.h"
#include "chrome/browser/ui/views/frame/arcla_capture_script.h"
#include "chrome/browser/ui/views/frame/arcla_toast.h"
#include "chrome/browser/ui/views/frame/arcla_window_background.h"
#include "chrome/browser/ui/views/frame/browser_view.h"
#include "chrome/browser/ui/views/frame/multi_contents_view.h"
#include "chrome/common/chrome_isolated_world_ids.h"
#include "chrome/common/webui_url_constants.h"
#include "components/vector_icons/vector_icons.h"
#include "components/viz/common/frame_sinks/copy_output_result.h"
#include "content/public/browser/render_frame_host.h"
#include "content/public/browser/visibility.h"
#include "content/public/browser/web_contents.h"
#include "third_party/skia/include/core/SkBitmap.h"
#include "ui/base/clipboard/clipboard_buffer.h"
#include "ui/base/clipboard/scoped_clipboard_writer.h"
#include "ui/gfx/codec/png_codec.h"
#include "ui/gfx/geometry/rect_conversions.h"
#include "ui/gfx/geometry/rect_f.h"
#include "url/gurl.h"

namespace {

// How often the page is asked whether a part was chosen (as Zap's).
constexpr base::TimeDelta kTake = base::Milliseconds(120);

bool WritePng(const base::FilePath& path, const std::vector<uint8_t>& png) {
  return base::WriteFile(path, png);
}

}  // namespace

// static
bool ArclaCapture::Start(BrowserView* view) {
  content::WebContents* contents = view->GetActiveWebContents();
  if (!contents || !contents->GetPrimaryMainFrame()->IsRenderFrameLive() ||
      !contents->GetRenderWidgetHostView()) {
    return false;
  }
  // Arcla's blank page, under the command bar, has nothing to capture.
  const GURL& url = contents->GetLastCommittedURL();
  if (url.IsAboutBlank() || url == GURL(chrome::kChromeUIArclaBlankURL)) {
    return false;
  }
  if (!FromWebContents(contents)) {
    CreateForWebContents(contents);
  }
  return true;
}

ArclaCapture::ArclaCapture(content::WebContents* contents)
    : content::WebContentsUserData<ArclaCapture>(*contents),
      contents_(contents->GetWeakPtr()) {
  contents->GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
      kArclaCaptureStart, base::NullCallback(),
      ISOLATED_WORLD_ID_CHROME_INTERNAL);
  timer_.Start(FROM_HERE, kTake,
               base::BindRepeating(&ArclaCapture::Take, base::Unretained(this)));
}

ArclaCapture::~ArclaCapture() {
  // (Not while the page itself is being destroyed: its frames are gone.)
  if (!contents_) {
    return;
  }
  content::RenderFrameHost* frame = contents_->GetPrimaryMainFrame();
  if (frame && frame->IsRenderFrameLive()) {
    frame->ExecuteJavaScriptInIsolatedWorld(kArclaCaptureEnd,
                                            base::NullCallback(),
                                            ISOLATED_WORLD_ID_CHROME_INTERNAL);
  }
}

void ArclaCapture::Take() {
  content::WebContents& contents = GetWebContents();
  // Another tab on screen, or the window hidden: Capture ends, as in Arc.
  if (!contents.GetPrimaryMainFrame()->IsRenderFrameLive() ||
      contents.GetVisibility() != content::Visibility::VISIBLE) {
    End();
    return;
  }
  contents.GetPrimaryMainFrame()->ExecuteJavaScriptInIsolatedWorld(
      kArclaCaptureTake,
      base::BindOnce(&ArclaCapture::Took, weak_factory_.GetWeakPtr()),
      ISOLATED_WORLD_ID_CHROME_INTERNAL);
}

void ArclaCapture::Took(base::Value result) {
  if (copying_) {
    return;
  }
  const base::DictValue* dict = result.GetIfDict();
  const std::string* state = dict ? dict->FindString("state") : nullptr;
  if (!state || *state == "ended") {
    // Esc, or not in this document any more.
    End();
    return;
  }
  if (*state != "chosen") {
    return;
  }
  content::RenderWidgetHostView* view =
      GetWebContents().GetRenderWidgetHostView();
  const std::optional<double> x = dict->FindDouble("x");
  const std::optional<double> y = dict->FindDouble("y");
  const std::optional<double> width = dict->FindDouble("width");
  const std::optional<double> height = dict->FindDouble("height");
  const std::optional<double> ratio = dict->FindDouble("ratio");
  if (!view || !x || !y || !width || !height || !ratio || *ratio <= 0) {
    End();
    return;
  }
  // The page's pixels to the view's: its zoom is the page's pixel ratio over
  // the screen's.
  const float scale =
      static_cast<float>(*ratio / view->GetDeviceScaleFactor());
  gfx::Rect part = gfx::ToEnclosingRect(
      gfx::ScaleRect(gfx::RectF(*x, *y, *width, *height), scale));
  part.Intersect(gfx::Rect(view->GetViewBounds().size()));
  if (part.IsEmpty()) {
    End();
    return;
  }
  copying_ = true;
  timer_.Stop();
  // (At the screen's own size, every pixel of it.)
  view->CopyFromSurface(
      part, gfx::Size(), base::Seconds(5),
      base::BindPostTaskToCurrentDefault(base::BindOnce(
          &ArclaCapture::Copied, weak_factory_.GetWeakPtr())));
}

void ArclaCapture::Copied(const content::CopyFromSurfaceResult& result) {
  if (!result.has_value() || result->bitmap.drawsNothing()) {
    End();
    return;
  }
  const SkBitmap& bitmap = result->bitmap;
  content::WebContents& contents = GetWebContents();
  const base::CommandLine* command_line =
      base::CommandLine::ForCurrentProcess();
  if (command_line->HasSwitch(arcla::kTestClipboardSwitch)) {
    // The tests' clipboard: a file, with the picture as a PNG.
    std::optional<std::vector<uint8_t>> png =
        gfx::PNGCodec::EncodeBGRASkBitmap(bitmap,
                                          /*discard_transparency=*/false);
    if (png) {
      base::ThreadPool::PostTask(
          FROM_HERE, {base::MayBlock()},
          base::BindOnce(
              base::IgnoreResult(&WritePng),
              command_line->GetSwitchValuePath(arcla::kTestClipboardSwitch),
              std::move(*png)));
    }
  } else {
    ui::ScopedClipboardWriter writer(ui::ClipboardBuffer::kCopyPaste);
    writer.WriteImage(bitmap);
    // A private window's capture is kept out of the system's clipboard
    // history.
    if (Profile::FromBrowserContext(contents.GetBrowserContext())
            ->IsOffTheRecord()) {
      writer.MarkAsConfidential();
    }
  }
  if (BrowserView* view = BrowserView::GetBrowserViewForNativeWindow(
          contents.GetTopLevelNativeWindow())) {
    if (MultiContentsView* pages = view->multi_contents_view()) {
      if (ArclaToast* toast = pages->arcla_toast()) {
        // Arc's words.
        toast->Show(u"Screenshot Copied to Clipboard",
                    ArclaWindowLook::For(view->browser(), view->GetWidget())
                        .dark,
                    &vector_icons::kPhotoIcon);
      }
    }
  }
  End();
}

void ArclaCapture::End() {
  timer_.Stop();
  // (Destroys `this`.)
  GetWebContents().RemoveUserData(UserDataKey());
}

WEB_CONTENTS_USER_DATA_KEY_IMPL(ArclaCapture);
