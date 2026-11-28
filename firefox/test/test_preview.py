#!/usr/bin/env python3
"""Where preview.py puts each file, on fake Firefox folders: a macOS bundle, Windows and Linux.

  python firefox/test/test_preview.py

Runs anywhere, without Firefox: the macOS commands (ditto, xattr, codesign) are recorded, not run.
"""
import contextlib
import io
import json
import os
import plistlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import preview  # noqa: E402

INFO = {"CFBundleExecutable": "firefox", "CFBundleIdentifier": "org.mozilla.firefox", "CFBundleName": "Firefox",
        "CFBundleIconFile": "firefox", "CFBundleIconName": "AppIcon", "CFBundleShortVersionString": preview.PINNED}


def write(path, data=b""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def snapshot(folder):
    out = {}
    for base, _, files in os.walk(folder):
        for name in files:
            path = os.path.join(base, name)
            with open(path, "rb") as f:
                out[os.path.relpath(path, folder)] = f.read()
    return out


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


class Mac(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arcla-preview-test-")
        self.volume = os.path.join(self.tmp, "Volumes", "Firefox")
        self.stock = os.path.join(self.volume, "Firefox.app")
        contents = os.path.join(self.stock, "Contents")
        write(os.path.join(contents, "MacOS", "firefox"), b"binary")
        write(os.path.join(contents, "Info.plist"), plistlib.dumps(INFO))
        write(os.path.join(contents, "Resources", "application.ini"),
              f"[App]\nName=Firefox\nVersion={preview.PINNED}\n".encode())
        write(os.path.join(contents, "Resources", "defaults", "pref", "channel-prefs.js"), b"// release\n")
        write(os.path.join(contents, "Resources", "firefox.icns"), b"firefox icon")
        write(os.path.join(contents, "Resources", "omni.ja"), b"omni")
        write(os.path.join(contents, "Resources", "browser", "omni.ja"), b"browser omni")
        write(os.path.join(contents, "Resources", "en-US.lproj", "InfoPlist.strings"),
              'CFBundleName = "Firefox";\nCFBundleGetInfoString = "Firefox 160";\n'.encode("utf-16"))
        self.before = snapshot(self.stock)
        self.dest = os.path.join(self.tmp, "home", "arcla-preview")
        self.commands = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, cmd):
        self.commands.append(list(cmd))
        if cmd[0] == "ditto":
            shutil.copytree(cmd[1], cmd[2], symlinks=True)
        if cmd[:2] == ["codesign", "--force"]:
            # Everything must be in place before the bundle is signed, or the signature is broken again.
            res = os.path.join(cmd[-1], "Contents", "Resources")
            for name in ["arcla-preview.cfg", "arcla-preview.manifest", "defaults/pref/arcla-preview.js",
                         "distribution/policies.json"]:
                self.assertTrue(os.path.exists(os.path.join(res, name)), name + " written after signing")
            with open(os.path.join(cmd[-1], "Contents", "Info.plist"), "rb") as f:
                self.assertEqual(plistlib.load(f)["CFBundleName"], "Arcla Preview")

    def build(self, stock=None):
        return quiet(preview.build, stock or self.stock, self.dest, platform="darwin", run=self.run_cmd)

    def test_files_go_into_the_bundle(self):
        app = self.build()
        self.assertEqual(app, os.path.join(os.path.abspath(self.dest), "Arcla Preview.app"))
        res = os.path.join(app, "Contents", "Resources")
        with open(os.path.join(res, "defaults", "pref", "arcla-preview.js"), encoding="utf-8") as f:
            self.assertEqual(f.read(), preview.AUTOCONFIG)
        with open(os.path.join(res, "distribution", "policies.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"policies": {"DisableAppUpdate": True}})
        with open(os.path.join(res, "arcla-preview.cfg"), encoding="utf-8") as f:
            cfg = f.read()
        content = json.dumps(preview.pathlib.Path(preview.CONTENT).resolve().as_uri() + "/")
        self.assertIn(f'newURI({content})', cfg)
        self.assertIn(json.dumps(os.path.join(res, "arcla-preview.manifest")), cfg)
        self.assertIn('const icon = "";', cfg)  # the Windows icon calls stay off
        self.assertIn('lockPref(name, value)', cfg)
        with open(os.path.join(res, "arcla-preview.manifest"), encoding="utf-8") as f:
            self.assertIn("override chrome://branding/content/icon32.png file:", f.read())
        # Nothing at the top of the bundle or beside it, where Firefox would not read it.
        for wrong in [os.path.join(app, "defaults"), os.path.join(app, "Contents", "defaults"),
                      os.path.join(app, "distribution"), os.path.join(app, "Contents", "distribution"),
                      os.path.join(app, "arcla-preview.cfg"), os.path.join(self.dest, "defaults")]:
            self.assertFalse(os.path.exists(wrong), wrong)
        self.assertEqual(snapshot(self.stock), self.before, "stock Firefox was changed")

    def test_name_and_icon(self):
        app = self.build()
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        self.assertEqual(info["CFBundleName"], "Arcla Preview")
        self.assertEqual(info["CFBundleDisplayName"], "Arcla Preview")
        self.assertNotIn("CFBundleIconName", info)
        self.assertEqual(info["CFBundleIdentifier"], "org.mozilla.firefox")
        self.assertEqual(info["CFBundleExecutable"], "firefox")
        with open(os.path.join(preview.BRANDING, "firefox.icns"), "rb") as f:
            icns = f.read()
        with open(os.path.join(app, "Contents", "Resources", "firefox.icns"), "rb") as f:
            self.assertEqual(f.read(), icns)
        with open(os.path.join(app, "Contents", "Resources", "en-US.lproj", "InfoPlist.strings"), "rb") as f:
            strings = f.read().decode("utf-16")
        self.assertIn('CFBundleName = "Arcla Preview";', strings)
        self.assertIn('CFBundleGetInfoString = "Firefox 160";', strings)

    def test_commands(self):
        app = self.build()
        self.assertEqual(self.commands, [
            ["ditto", self.stock, app],
            ["xattr", "-cr", app],
            ["codesign", "--force", "--deep", "--sign", "-", app],
            ["codesign", "--verify", "--deep", "--strict", app],
            ["touch", app],
        ])
        self.assertEqual(preview.launch_command(app, "darwin", "/Users/me/arcla-preview/profile"),
                         ["open", "-n", "-a", app, "--args", "--no-remote", "--profile",
                          "/Users/me/arcla-preview/profile"])

    def test_second_run_refreshes_and_signs_again(self):
        app = self.build()
        self.commands.clear()
        self.build()
        self.assertEqual([c[0] for c in self.commands], ["xattr", "codesign", "codesign", "touch"])
        self.assertTrue(os.path.exists(os.path.join(app, "Contents", "Resources", "arcla-preview.cfg")))

    def test_stock_given_as_the_mounted_volume(self):
        app = self.build(self.volume)
        self.assertEqual(self.commands[0], ["ditto", self.stock, app])

    def test_dest_ending_in_app(self):
        self.dest = os.path.join(self.tmp, "Somewhere", "Mine.app")
        self.assertEqual(self.build(), os.path.abspath(self.dest))

    def test_refuses_to_write_over_stock(self):
        for dest in [self.stock, os.path.join(self.stock, "Contents")]:
            self.dest = dest
            with self.assertRaises(SystemExit):
                self.build()
        self.assertEqual(snapshot(self.stock), self.before)

    def test_refuses_a_disk_image_or_a_folder_without_firefox(self):
        with self.assertRaises(SystemExit):
            preview.find_stock(os.path.join(self.tmp, "Firefox 160.0.1.dmg"), "darwin")
        with self.assertRaises(SystemExit):
            preview.find_stock(self.tmp, "darwin")


class WindowsAndLinux(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="arcla-preview-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, exe):
        stock = os.path.join(self.tmp, "stock")
        write(os.path.join(stock, exe), b"binary")
        write(os.path.join(stock, "application.ini"), f"[App]\nVersion={preview.PINNED}\n".encode())
        write(os.path.join(stock, "defaults", "pref", "channel-prefs.js"), b"")
        return stock

    def check(self, platform, exe, icon):
        stock = self.make(exe)
        dest = os.path.join(self.tmp, "copy")
        root = quiet(preview.build, stock, dest, platform=platform, run=self.fail)
        self.assertEqual(root, os.path.abspath(dest))
        self.assertTrue(os.path.exists(os.path.join(dest, exe)))
        for name in ["defaults/pref/arcla-preview.js", "arcla-preview.cfg", "arcla-preview.manifest",
                     "distribution/policies.json"]:
            self.assertTrue(os.path.exists(os.path.join(dest, name)), name)
        with open(os.path.join(dest, "arcla-preview.cfg"), encoding="utf-8") as f:
            self.assertIn(f"const icon = {icon};", f.read())
        self.assertFalse(os.path.exists(os.path.join(stock, "distribution")))
        self.assertEqual(preview.launch_command(root, platform, "P"),
                         [os.path.join(root, exe), "--no-remote", "--profile", "P"])

    def test_windows(self):
        self.check("win32", "firefox.exe", json.dumps(os.path.join(os.path.abspath(preview.BRANDING), "firefox.ico")))

    def test_linux(self):
        self.check("linux", "firefox", '""')

    def test_policies_are_merged_into_an_existing_file(self):
        stock = self.make("firefox")
        write(os.path.join(stock, "distribution", "policies.json"),
              json.dumps({"policies": {"DisableTelemetry": True, "DisableAppUpdate": False}}).encode())
        dest = os.path.join(self.tmp, "copy")
        quiet(preview.build, stock, dest, platform="linux", run=self.fail)
        with open(os.path.join(dest, "distribution", "policies.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"policies": {"DisableTelemetry": True, "DisableAppUpdate": True}})

    def test_version_warning(self):
        stock = self.make("firefox")
        write(os.path.join(stock, "application.ini"), b"[App]\nVersion=161.0\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            preview.build(stock, os.path.join(self.tmp, "copy"), platform="linux", run=self.fail)
        self.assertIn(f"this Firefox is 161.0, Arcla is pinned to {preview.PINNED}", out.getvalue())


if __name__ == "__main__":
    unittest.main()
