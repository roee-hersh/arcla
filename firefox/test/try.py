#!/usr/bin/env python3
"""Open stock Firefox with the Arcla interface loaded in, to try it by hand.

  try.py BINARY [--profile DIR]

Loads arcla.css and arcla.js from this repository the same way --inject does in the tests, then
leaves the window to you. Close the window to end. Without --profile a throwaway profile is used
and deleted afterwards; with it, tabs, spaces and folders are kept between runs. Never point it at
your everyday Firefox profile: Arcla's preferences are written into the profile's user.js.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marionette import launch  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--profile", help="folder to keep the profile in between runs")
    args = ap.parse_args()
    if args.profile:
        os.makedirs(args.profile, exist_ok=True)

    proc, m, profile = launch(args.binary, prefs=dict(ARCLA_PREFS), profile=args.profile)
    try:
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        # Marionette marks a remote-controlled window with stripes in the address bar.
        m.js("document.documentElement.removeAttribute('remotecontrol')")
        print("Arcla interface loaded. Close the window to end.", flush=True)
        proc.wait()
    except KeyboardInterrupt:
        proc.kill()
    finally:
        if proc.poll() is None:
            proc.kill()
        if not args.profile:
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
