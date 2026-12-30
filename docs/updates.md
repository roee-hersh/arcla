# Updates

How a new Arcla reaches people, and the maintainer's steps for a release. The point is security: Chromium
ships security fixes every few weeks, and Arcla is only as safe as the Chromium it is built on.

## What people see

About 15 seconds after each start and then every hour, Arcla reads `update-chromium-mac.xml` (Windows:
`update-chromium-win64.xml`) beside the latest release,
`https://github.com/roee-hersh/arcla/releases/latest/download/`, without cookies (`update.py`;
`chromium/README.md`, "Updates"). When it names a newer Arcla than the one running, a card above the sidebar's
bottom row offers it.

On a Mac, from 1.3.0, Arcla updates itself as Arc does. It downloads the new `.dmg` in the background, checks
it against the release's `SHA256SUMS-mac.txt` and checks the app in it (Arcla's bundle id, a signature that
verifies), and sets that app aside; nothing shows meanwhile. Then the card says **Arcla 1.3.1 is ready**,
"Relaunch to update now, or it updates when you quit.", with **Relaunch** and **Later**. Relaunch quits Arcla,
puts the new version in place and opens it; without it, the new version is put in place when Arcla quits, and
is there at the next start. Later hides the card in that window until the next start. The profile, with every
space and tab, stays where it is. The first start of a new version, macOS asks once for the login password
(the app's signature is ad hoc, so the Keychain sees a new program). Chromium's own updater is Google's and is
not built.

When Arcla cannot replace itself (run from the `.dmg`, or from a folder its user cannot write to), when the
download or a check fails, on Windows, and in versions before 1.3.0, the card says **New Arcla version**,
"Arcla 1.0.1" (with ", based on Chromium …" when that changes too), **Download** and **Later**; Download opens
the release's page in a tab, where the new `.dmg` is. Installing it by hand: quit Arcla, open the `.dmg`, drag
Arcla to Applications and replace the old one.

Arcla 0.1.x, the Firefox build, reads other files (`update-mac.xml`, `update-win64.xml`), which releases from
1.0 on do not have: it finds no update, and moving to 1.0 is by hand.

## A release's files

| File | What |
|---|---|
| `Arcla-<version>-mac-arm64.dmg` | the app, signed ad hoc, beside a link to Applications |
| `update-chromium-mac.xml` | the feed: `<update displayVersion="<version>" appVersion="<Chromium's version>" detailsURL="…/releases/tag/arcla-<version>"/>` |
| `SHA256SUMS-mac.txt` | the SHA-256 of the two (`<sha256>  <file>` lines); a Mac Arcla from 1.3.0 on installs only an image that matches it |

The Windows files, from the first Windows release on (1.0 and 1.1.0 are for the Mac only), are `chromium/scripts/package.ps1`'s (`Arcla-<version>-chromium-windows-setup.exe`,
`update-chromium-win64.xml`, `SHA256SUMS-chromium.txt`). Both feeds are read from the newest release, so every
release needs both: without one, that system's Arcla finds no update. The tag is `arcla-<version>`; the card only opens a
page whose address is such a tag's.

## Versions

Arcla's own version, `X.Y.Z`, is written once, in `chromium/src/chrome/browser/arcla/version.h`
(`kArclaVersion`); the update card compares the feed's `displayVersion` with it. The program's version is
Chromium's with two digits more in its last part, one per Arcla release on that Chromium (`159.0.8154.5909` on
Chromium 159.0.8154.59): `PATCH` in `chrome/VERSION`, through `patches/arcla.patch`. A release raises both.

## Making a release (the maintainer)

A build takes hours and a 100 GB Chromium tree, so releases are built on the maintainer's Mac and Windows PC, not by CI.

1. On `main`, raise `kArclaVersion` and `PATCH` in the tree, `sh chromium/scripts/export.sh`, and merge that
   change as any other (CLAUDE.md).
2. `ARCLA_RELEASE=1 sh chromium/scripts/build.sh` (below, "The release build"), then run the interface tests on
   that build, `out/ArclaRelease` (`docs/chromium-mac.md`, "The tests on a Mac").
3. `sh chromium/scripts/package.sh` builds again what changed since (if anything did, run the tests again) and
   writes the three files to `~/cr/release`.
   On Windows: `chromium/scripts/build.ps1 -Release -Target mini_installer`, the same tests on `out/ArclaRelease/chrome.exe`, and
   `chromium/scripts/package.ps1`, which also builds what changed and writes the Windows files to `C:/cr/release`.
4. Open the `.dmg` on the Mac, start the app from it, and check that it opens a page.
5. `gh release create arcla-<version> ~/cr/release/Arcla-<version>-mac-arm64.dmg ~/cr/release/update-chromium-mac.xml ~/cr/release/SHA256SUMS-mac.txt --title "Arcla <version>" --notes-file <notes>`, with the
   three Windows files named too (the newest release is the one both feeds are read from).

## The release build

What people download is built with Chromium's own release optimizations (`chromium/args.release.gn`), as Chrome
is; up to 1.3.2 it was the everyday build, without them. They are:

- link-time optimization of the whole program (ThinLTO), and the rest of `is_official_build`;
- optimization by profiles Chromium records while its own builds browse (PGO), for the browser and for V8's
  built-in functions. `build.sh` and `build.ps1` download the profiles made for the pinned Chromium, and stop
  when they cannot: without V8's the build would only be slower and say nothing.

It is safer too: Chromium counts every other build as an "unsafe developer build", which may have weaker
protection and is not to be given to people (`is_unsafe_developer_build`, `base/BUILD.gn`).

It is slower to build, so it has a folder of its own, `out/ArclaRelease`, and everyday work stays in `out/Arcla`.
The first one builds everything again. `package.sh` and `package.ps1` pack only from `out/ArclaRelease`.
A failed internal check (`CHECK`) still closes the browser there, but without writing what failed: to look into
such a crash, use the everyday build.

`chromium/test/speed.py` compares two builds, here on a Mac (from `~/cr/chromium/src`, with the path to this
repository's `speed.py`):

    python3 speed.py out/Arcla/Arcla.app/Contents/MacOS/Arcla out/ArclaRelease/Arcla.app/Contents/MacOS/Arcla

On an M5 Pro (2026-12-31, 1.3.2) making and laying out a page took 40% less time in the release build (35 ms, not
59). JavaScript alone and the start were the same within the noise: one build measured twice differed by up to 9%.
The program is smaller too, 363 MB instead of 569. That first release build took under two hours, the
last link about four minutes of it, on a Mac with 24 GB of memory.

A Mac release is best built with Xcode: without it ANGLE compiles its shaders at every start of the graphics
process (`docs/chromium-mac.md`, "Building without Xcode").

## A new Chromium

A new Chromium release (`chromium/upstream.conf`) is a change of its own: fetch it, apply the patch, fix what no
longer applies, build and test; `PATCH` starts again at `<Chromium's patch>01`.
