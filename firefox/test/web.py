#!/usr/bin/env python3
"""Checks against the live web: Google's sign-in page and an add-on install.

  web.py BINARY [--inject] [--ca FILE] [--out DIR]

1. accounts.google.com must show its normal sign-in form, not the
   "This browser or app may not be secure" refusal Google shows to embedded browsers.
   (Only the first page is checked: completing a login needs a real account.)
2. An add-on must install from addons.mozilla.org through the site's own button.

--ca trusts an extra certificate authority in the throwaway profile, for machines whose
outbound HTTPS goes through an inspecting proxy.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

ADDON_PAGE = "https://addons.mozilla.org/en-US/firefox/addon/ublock-origin/"
ADDON_ID = "uBlock0@raymondhill.net"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--ca")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    profile = tempfile.mkdtemp(prefix="arcla-web-")
    if args.ca:
        subprocess.run(["certutil", "-N", "-d", f"sql:{profile}", "--empty-password"], check=True)
        subprocess.run(["certutil", "-A", "-n", "test-proxy", "-t", "C,,", "-i", args.ca, "-d", f"sql:{profile}"], check=True)

    proc, m, _ = launch(args.binary, prefs=dict(ARCLA_PREFS) if args.inject else {}, profile=profile)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        print("user agent:", m.js("return navigator.userAgent"))

        print("step 1. Google sign-in page", flush=True)
        m.content()
        m.navigate("https://accounts.google.com/signin")
        m.wait("return document.readyState == 'complete'", timeout=40, what="Google page load")
        time.sleep(3)
        text = m.js("return document.body.innerText")
        url = m.js("return location.href")
        has_email = m.js("return !!document.querySelector('input[type=email], #identifierId')")
        m.chrome()
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        m.screenshot(os.path.join(args.out, "web-google.png"))
        print("  url:", url.split("?")[0])
        print("  email field present:", has_email)
        assert "may not be secure" not in text, "Google refused this browser: " + text[:300]
        assert has_email, "no sign-in form: " + text[:300]

        print("step 2. Install an add-on from addons.mozilla.org", flush=True)
        m.content()
        m.navigate(ADDON_PAGE)
        m.wait("return !!document.querySelector('.AMInstallButton-button')", timeout=40, what="AMO install button")
        label = m.js("return document.querySelector('.AMInstallButton-button').textContent")
        print("  button:", label.strip())
        m.js("document.querySelector('.AMInstallButton-button').click()")
        m.chrome()
        # Firefox asks for confirmation in its own panel; accept it like a user would.
        m.wait("""
          const n = document.querySelector("#notification-popup popupnotification:not([hidden])");
          return n && n.id.startsWith("addon-webext-permissions") && n.button && !n.button.disabled;
        """, timeout=60, what="install confirmation panel")
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        # The confirmation is a separate OS-level panel, so capture the whole display.
        if shutil.which("import"):
            time.sleep(0.5)
            subprocess.run(["import", "-window", "root", os.path.join(args.out, "web-addon-prompt.png")], check=False)
        m.js('document.querySelector("#notification-popup popupnotification:not([hidden])").button.click()')
        addon = m.js_async("""
          const [id, done] = arguments;
          const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
          let tries = 0;
          const poll = async () => {
            const a = await AddonManager.getAddonByID(id);
            if (a && a.isActive) { done({ name: a.name, version: a.version, signed: a.signedState, source: a.installTelemetryInfo?.source }); }
            else if (++tries > 200) { done(null); }
            else { setTimeout(poll, 300); }
          };
          poll();
        """, ADDON_ID, timeout_ms=90000)
        assert addon, "add-on did not become active"
        print("  installed:", addon)
        time.sleep(2)
        m.screenshot(os.path.join(args.out, "web-addon-installed.png"))
    finally:
        close(proc, m)
        shutil.rmtree(profile, ignore_errors=True)
    print("web checks passed")


if __name__ == "__main__":
    main()
