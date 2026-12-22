# Updates

How released Arcla keeps itself up to date, how a new Firefox release becomes an Arcla release, and
what the maintainer has to set up once. The point is security: Mozilla ships Firefox security fixes
every few weeks, and Arcla is only as safe as the Firefox it is built on.

## What people see

- **Windows and macOS.** Arcla uses Firefox's own updater. It checks shortly after each start and then every hour
  ([When it checks](#when-it-checks)), downloads an update in the
  background and checks its signature. When the update is ready, a card above the space switcher says
  **Update ready**, with the new version ("Arcla 0.1.3", or "Arcla 0.1.3, based on Firefox 162.0" when
  Firefox changes too), **Restart** and
  **Later**. Restart closes Arcla, installs the update and opens Arcla again with the same tabs. Later hides
  the card until the next start. The card stands in for Firefox's own prompt; the menu button keeps its badge.
  - A copy installed in Program Files asks for administrator permission when the update is installed.
    Firefox avoids that with its maintenance service, which only works with signed Windows binaries.
  - When an update cannot be installed, the card says **Update couldn't install**, and **Get it** opens the
    latest release's page.
  - On a Mac the update replaces the whole app with the release's app, signature included, so the
    updated app matches its signature ([Updates on a Mac](#updates-on-a-mac)). That is tried on one of
    GitHub's Macs before every release.
- **macOS, Arcla 0.1.5 and older** were built without Firefox's updater (issue #89 added it). Their card
  says **New Arcla version** and **Download** opens the release page, where the new `.dmg` is: install
  that one by hand, once. The release after it updates itself. Their card's text cannot be changed any
  more (it is in the installed app), so the release notes say it, on the page **Download** opens.
- **Arcla 0.1.0** was built without an updater. Everyone installs the first release after it by hand once.

## When it checks

Up to Arcla 0.1.5 a check came every 12 hours, counted from the last one even across restarts, so a release
published just after a check was not seen for half a day (issue #90). Now:

- **Windows and macOS, Firefox's updater.** `app.update.interval` is 3600: Firefox's update timer checks every hour,
  counted from its last check (`app.update.lastUpdateTime.background-update-timer`), and also catches up
  about 30 seconds after a start when the hour has passed. On top of that, about 10 seconds after each start,
  without holding up the start, Arcla asks the updater once (`askFirefoxForUpdates` in `arcla.js`, through
  Firefox's `checkForBackgroundUpdates`, the call its timer makes), and writes that time as the timer's last
  check, so the timer's next check is an hour later and not a few seconds after. Arcla does not ask:
  - more than once a run (`arcla.update.startCheckRun` holds the run's start time), or in a copy without an
    Arcla version (a preview copy made from stock Firefox);
  - when Firefox checked less than 10 minutes ago, or since this start (a quick restart);
  - when Firefox's last check failed (`app.update.backgroundErrors` above 0). That is Firefox's back-off:
    after a failed check it waits for its timer, an hour, and when it was offline for the network to come
    back; a restart does not hurry it. After 10 failed checks in a row Firefox shows its "couldn't update"
    notification, the card's **Update couldn't install**.
  Firefox's own rules still hold after Arcla asks: nothing while updates are off by policy, nothing while
  an update is downloading or a whole update is downloaded and waiting for a restart, and an offered update
  not newer than the one already downloaded is skipped. So the same update is never downloaded twice.
- **Arcla's own check (the Mac card of 0.1.5 and older, now only for tests).** Arcla 0.1.5 read its feed every 12 hours; the check in today's code runs only when the pref `arcla.update.feed` names a feed, as in `update.py`. It reads `update-mac.xml` 15 seconds after the start when the last read
  (`arcla.update.lastCheck`) was before this start, and then on an hourly tick when the last read is 55
  minutes old or more (55, not 60, so a window whose tick comes a few minutes before another's still reads).
  With several windows, the first to get there reads (`arcla.update.reading` marks it while it does); the others
  see the time. A failed read is not counted
  as a read, so the next tick, an hour later, tries again.

`update.py` checks the prefs, that Arcla asks Firefox's updater 5 to 25 seconds after a window is ready, that it
asks once a run and not after a recent or a failed check, that the timer is told, and when the Mac card
reads its feed (with the clock set by hand). Firefox's updater is replaced there by a stand-in that counts,
because a test must not ask a real server; asked for real in a test it refuses, as updates are off under
Marionette, and the test checks that too.

## How it works

```
GitHub release "arcla-X.Y.Z", published as the latest release
├── arcla-X.Y.Z-win64.complete.mar   the whole Windows app, signed with Arcla's update key
├── arcla-X.Y.Z-mac.complete.mar     the whole Mac app, the same way (its own Apple signature inside)
├── update-win64.xml                 says which version that is, and the .mar's address, size and SHA-512
├── update-mac.xml                   the same for the Mac .mar (0.1.5 and older read only the version)
├── Arcla-X.Y.Z-windows-setup.exe    the Windows installer
├── Arcla-X.Y.Z-windows.zip          the Windows app without an installer
├── Arcla-X.Y.Z-mac.dmg              the Mac app
└── SHA256SUMS.txt                   checksums of the other files
```

## A release's files

X.Y.Z in every name is Arcla's version, from `firefox/VERSION`. Up to 0.1.2 the three downloads were
named by Firefox's packaging after the Firefox version (`arcla-161.0.en-US.win64.installer.exe`), so two
Arcla releases on the same Firefox had the same file names (issue #62).

- `scripts/release-files.sh` is the one place the names are written. The release workflow's build takes
  what Firefox's packaging made and gives it its release name (`release-files.sh collect`); from there on
  every job uses that name.
- The four update files keep their names, because installed copies ask for them by name:
  `update-win64.xml` and `update-mac.xml` at the latest release's address (every Mac copy, with or
  without the updater, reads the same `update-mac.xml`), and the two `.mar` files they name.
- Before anything becomes a release, the workflow's job **release files** puts the eight files together
  and runs `release-files.sh check` on them: exactly those eight, none empty, and `SHA256SUMS.txt`
  listing the other seven with their real checksums. It does that on pull requests too, where the `.mar`
  are signed with a throwaway key and the artifact is called `release-files-throwaway-key-not-for-release`.
  `test/test_release_files.py` (in CI) checks the names and that the check refuses a missing file, a
  file under an old name, a wrong checksum and so on.
- Builds made by hand (`package.sh`) keep Firefox's names in `obj-<target>/dist/`.

## Arcla's version and Firefox's

The app's real version is Firefox's: `Version=161.0.1` in `application.ini`. Add-ons (which state the
Firefox versions they work with) and the updater (which compares versions and build numbers) go by it, and
websites by its major version (the user agent says `Firefox/161.0`), so it stays. What a person is shown as Arcla's
version is Arcla's own, with Firefox's only as what it is based on:

| Where | Shows | How |
|---|---|---|
| **About Arcla** | `0.1.2 (64-bit)`, and under it `Based on Firefox 161.0` | `arcla.js` changes Firefox's About window after it opens (`showVersionInAbout`), from the locked pref `arcla.version` that `apply.sh` writes into a build. |
| The update card | `Arcla 0.1.3`, or `Arcla 0.1.3, based on Firefox 162.0` when Firefox changes too | `describeUpdate` in `arcla.js`, from `displayVersion` and `appVersion` in the update feed. |
| The Windows installer's window | Title `Arcla 0.1.2 Setup` | `apply.sh` writes it into Firefox's installer strings (`SetupCaption` in `override.properties`; a `Caption` line in the installer script loses to that string). The small window that unpacks the installer first only says `7% Extracting`; the name it uses in its own messages was `Mozilla Firefox` and is now `Arcla 0.1.2` (`app.tag`, written by `apply.sh`), which nobody has seen. |
| Windows' list of installed apps | Name `Arcla`, version `0.1.2`, publisher `Arcla`; comment `Arcla 0.1.2, based on Firefox 161.0 (x64 en-US)` | Patch `0005`, with `ArclaVersion` that `apply.sh` defines in `branding.nsi`. An update writes them again, so a copy updated from 0.1.2 gets them too. |
| The downloads' names | `Arcla-0.1.2-windows-setup.exe` and so on | [A release's files](#a-releases-files). |

Not changed, and still Firefox's version:

- **Troubleshooting Information** (`about:support`) and the user agent: these are what support, websites
  and add-ons need, the real version.
- **The properties of `arcla.exe`** and of the installer file in Windows Explorer (product version
  161.0.1). The updater's helper programs and Windows read the same numbers from the program file.
- **Finder's Get Info for `Arcla.app`** (`CFBundleShortVersionString` 161.0.1). macOS uses it to tell
  copies of an app apart; it was left alone because nobody could try a change on a person's Mac.
- **The registry keys under `Software\Mozilla\Arcla`** and the name of the uninstall key
  (`Arcla 161.0.1 (x64 en-US)`), which nobody is shown and which the installer, uninstaller and updater
  look up by Firefox's version.
- A preview copy made from stock Firefox has no Arcla version, so its About window stays Firefox's.
- With no browser window open (possible on a Mac), nothing changes the About window, and it shows
  Firefox's version.

`update.py` (in CI, and on a Mac in the release workflow) checks the About window and the card's text.
The installer and Windows' list are checked by the release workflow on a real Windows
([below](#tested-on-windows-by-the-release-workflow)).

- Every Windows build's updater reads `https://github.com/roee-hersh/arcla/releases/latest/download/update-win64.xml`,
  and every macOS build's `update-mac.xml` from the same place (patch `0004-update-from-arcla-releases.patch`
  picks the name by platform). macOS builds up to 0.1.5 had no updater and read `update-mac.xml` in
  `arcla.js` instead; that code is still there for a build without the updater, and only a test turns
  it on in Arcla's own builds. "Latest" is the newest published release that is not a pre-release or a draft, so
  **publishing a release is what sends it out**, and marking an older release as latest again takes a bad one
  back (people who already installed it keep it).
- An update is offered when it is a newer Firefox, or the same Firefox built later (an Arcla-only
  release). Firefox's updater then installs it only if:
  - the `.mar` is signed by the key behind one of the two certificates built into the updater
    (`firefox/update/certs/primary.der` and `secondary.der`, put in place by `apply.sh`),
  - its channel is `arcla-release` (mozconfig `common`), so a Firefox or other update file is refused,
  - its Firefox version is not older than the running one, so an old signed update cannot be replayed.
- The `.xml` files themselves are not signed. Whoever could change them (only someone who can publish
  releases on this repository) could withhold updates or offer an old one, which the version check
  refuses, but not install anything without the signing key. The Mac card trusts the feed for what it
  says, and only opens pages under `https://github.com/roee-hersh/arcla/releases/tag/`.
- The pieces: `scripts/mar.py` makes and checks signed `.mar` files (Python's standard library and
  `openssl`); `scripts/make-update.sh` makes a release's update files from a build, using Firefox's own
  `tools/update-packaging/make_full_update.sh` (for the Mac, from the app `package.sh` signed);
  `scripts/make-mar-key.sh` makes the keys;
  `scripts/bump-firefox.sh` moves Arcla to another Firefox release; `scripts/macsign.py`,
  `scripts/get-rcodesign.sh` and `scripts/check-mac-dmg.sh` sign the Mac app and check its signature
  ([below](#the-mac-apps-signature)); `scripts/make-mac-update-test.sh`, `scripts/check-update-on-mac.sh`
  and `test/update_mac.py` try an update on a Mac ([below](#updates-on-a-mac)). Each script's header
  says how to run it.

## The Mac app's signature

The Mac app is **ad-hoc signed and not notarized**. Ad-hoc means signed without a certificate: the
signature says the app is whole and unchanged, not who made it. There is no Apple Developer ID yet
(issue #35), so macOS still asks before it opens Arcla the first time.

- **Why it is signed at all.** Firefox's packaging leaves `Arcla.app` with only the signature the linker
  puts on each program, and no seal over the app. Downloaded, such an app is what macOS on Apple Silicon
  calls "damaged": that happened with the `.dmg` of Arcla 0.1.1 (issue #55).
- **How.** `package.sh macos-cross` signs the packaged app (`dist/arcla/Arcla.app`) where it lies, then
  has Firefox's own packaging step make the `.dmg` again from it, so the `.dmg` and the update file both
  come from the signed app (the release workflow checks that the `.dmg` holds the app the update is
  made from, file for file). `scripts/macsign.py sign` does the signing with
  [rcodesign](https://github.com/indygreg/apple-platform-rs), which makes Apple signatures on Linux;
  `scripts/get-rcodesign.sh` downloads one pinned release of it and checks its SHA-256. Every program,
  library, the two frameworks, the three helper apps and the updater (`updater.app`, and its copy in
  `Contents/Library/LaunchServices`) are signed, then the app, in the way Firefox signs a
  build without a certificate (`taskcluster/config.yml`, `mac-signing`): with the hardened runtime, and
  with the entitlements from Firefox's own `security/mac/hardenedruntime/developer/` files: the JIT for
  the app and the page processes, camera, microphone, location, USB and smart cards for the app, and
  loading its own libraries without a team ID for every program. Two of Firefox's developer entitlements
  are left out, as in Firefox's released builds: letting a debugger attach (`get-task-allow`) and letting
  `DYLD_` variables load code into the app.
- **The check.** `scripts/macsign.py verify` checks a signature without Apple's tools: every Mach-O file
  has its own signature and each of its pages matches its hash; each app and framework is sealed, with
  its program bound to its `Info.plist` and its `CodeResources`, and `CodeResources` listing every file
  with its hash. `scripts/check-mac-dmg.sh` unpacks a `.dmg` and runs it on the app inside. The release
  workflow runs that on the `.dmg` it is about to upload and fails if anything is off; `package.sh` runs
  it too. `test/test_macsign.py` (in CI) signs a made-up app and checks that 20 kinds of change to it
  are each refused. The same check accepts Mozilla's own signed Firefox 161.0 for Mac, which is how it
  was compared with what Apple's `codesign` writes.
- **What that does not show.** Whether macOS opens the app: only a Mac can. The check covers what macOS
  checks in a signature, not macOS itself. For that the release workflow tries the `.dmg` on a Mac
  ([below](#tested-on-a-mac-by-the-release-workflow)).
- **Opening it the first time** (the release notes say the same, `firefox/release-notes.md`): drag Arcla
  to Applications and open it; macOS says it could not verify the app; choose **Done**; then **System
  Settings → Privacy & Security → Open Anyway**. On macOS 14 and older, Control-click the app and choose
  **Open** instead. If macOS still refuses or says the app is damaged: `xattr -cr /Applications/Arcla.app`
  in Terminal, which removes the mark macOS puts on downloads. Do not run `codesign --force --deep --sign -`
  on it, as releases up to 0.1.1 asked: it would replace the signature with one that has no entitlements.

## Updates on a Mac

Since issue #89 the Mac build has Firefox's updater, as the Windows build does: the same channel
(`arcla-release`), the same update signing key, the same kind of feed. What had kept it out: the updater
rewrites files inside `Arcla.app`, and an app whose files no longer match its signature can be refused by
macOS. Here is what Firefox's updater does on a Mac, read in the Firefox 161 source
(`toolkit/mozapps/update/updater/updater.cpp`, `tools/update-packaging/`), and why the result matches.

- **What the updater does.** Arcla checks `update-mac.xml`, downloads the `.mar` it names and has
  `updater.app` (inside the app) check the `.mar`'s signature against the two certificates built into
  it, its channel and its version. Then the updater copies the whole installed app into its own folder
  (`Updated.app`, next to the downloaded update in `~/Library/Caches/Mozilla/updates/`), removes from the
  copy every file the installed app's `precomplete` list names, and writes every file of the `.mar` into
  it, each with the permissions the `.mar` gives it. At **Restart** it moves the installed app's
  `Contents` folder aside, moves the copy's `Contents` folder in, deletes the old one and starts Arcla
  again: the `Arcla.app` folder itself stays where it was, with whatever macOS has recorded on it. The
  updater never signs anything and never looks at the app's Apple signature.
- **So the signature has to come in the update.** That is what Mozilla does: its Mac updates are made
  from the signed app, so the files the updater writes are the signed files, `_CodeSignature/CodeResources`
  and each program's own signature included. Arcla does the same. `make-update.sh mac` makes the `.mar`
  from the app `package.sh` signed ad-hoc, the app the `.dmg` holds (the workflow checks that the two are
  the same file for file). After an update every file of the old app that `precomplete` names is gone
  and every file of the new one is there: the updated app is the release's app, byte for byte, and its
  signature is the release's own. Nothing is signed again on the person's Mac, and nothing needs to be.
- **A file the old app's list does not name** stays: something a person or another program put inside
  `Arcla.app` (a `distribution/policies.json`, say) would still be there after the update, and macOS's
  check of the signature (`codesign --verify --strict`) would call the app changed. A fresh install would
  not have it either. Nothing of Arcla's own puts files there.
- **The update's folder is named after the app's path.** Firefox keeps a downloaded update in
  `~/Library/Caches/Arcla/updates/<the app's folder>/`, and at **Restart** the app started again (by
  LaunchServices) looks there under its real path. An app started through a symbolic link, such as
  `/var/folders/...` (really `/private/var/folders/...`), comes back under the other name, does not find
  the update it downloaded, and stays as it was. The first run of the Mac test did exactly that; the test
  now installs under the real path. An app in Applications, opened from the Finder or the Dock, has its
  real path, so this does not happen there.
- **Where the updater cannot write** (an app in Applications installed by another user of the Mac, so
  owned by them), Firefox asks for an administrator's permission through a helper that macOS installs
  only for an app signed with a Developer ID. Arcla's is ad-hoc signed, so there the update is expected
  to fail and the card to say **Update couldn't install**, with **Get it** opening the release page. Not
  tried: the update test installs where it can write, as an app dragged to Applications by the person
  using it is.
- **The download mark.** macOS asks before opening an app that is not notarized only while the app
  carries the mark it puts on downloads (`com.apple.quarantine`). When the updater starts Arcla again
  after an update (and after any restart from inside Arcla: the updater is what starts it again), it
  first removes that mark from the whole app (`xattr -dr com.apple.quarantine`, `StripQuarantineBit` in
  Firefox's `toolkit/mozapps/update/updater/launchchild_osx.mm`). So after an update nothing of the app is
  marked as downloaded, and the test below shows that on a Mac.
- **The first-open prompt after an update, on a person's Mac: not known, and not checkable on GitHub's
  Macs.** From the above, macOS should not ask again: the app it opens no longer carries the mark. But
  no runner can show it, because a runner cannot click **Open Anyway**, so it never has an Arcla that a
  person allowed, and macOS keeps more than the mark (its record of that permission, and on macOS 13 and
  later its "App Management" protection of apps it has checked, which could stop one app from changing
  another's files) in places a runner does not reach. If macOS does ask again, it is the same prompt as
  the first time, and **Open Anyway** again. What the runner does show is below: the mark is gone after
  the update, and a copy of the updated app marked as downloaded gets exactly the answers a fresh
  download gets, not worse.
- **Installed Macs on 0.1.5 and older** have no updater: they need the first release with it installed
  by hand, once ([What people see](#what-people-see)).

### Tried on a Mac by the release workflow

The release workflow's job **test on a Mac** runs, after the checks of the `.dmg`
([below](#tested-on-a-mac-by-the-release-workflow)), a real update with Firefox's updater on the same
Mac. Every update file of a release is made by the job that holds Arcla's key, which never runs on a
pull request; and the build's updater takes only files signed with that key. So the test is set up in
the build job (`scripts/make-mac-update-test.sh`):

- **The update:** the build's own signed app made into a `.mar` by `make-update.sh mac`, as the release's
  is, but signed with a throwaway key made for the run. The jobs that make the real `.mar` (with Arcla's
  key on `main`, with another throwaway key elsewhere) check with `mar.py same` that it holds exactly the
  files of the one tried on the Mac: only the signature differs.
- **The Arcla it updates ("old"):** the same build, one build number older (BuildID one lower on disk),
  with one extra pref file that its `precomplete` names as a file of an older version would be named,
  and with its updater built again with the throwaway key's certificates. It is then signed like a
  release. The release's app keeps the real certificates; the job checks both.
- Firefox offers an update when the feed's build number differs from the one compiled into the running
  program. The old app's program is the build's own, so the test's feed says one build later.

`scripts/check-update-on-mac.sh` then, on the Mac:

1. Unpacks the old app into a folder the job's user can write, checks its signature, and points it at
   the feed with the macOS policy `AppUpdateURL` (written to `/Library/Preferences` with `sudo`, removed
   afterwards), so nothing inside the app changes.
2. `test/update_mac.py`, with a window: serves the feed on 127.0.0.1, starts the old app on a new
   profile, and lets Arcla's check at start ask the updater (it starts the check itself only if that did
   not ask); the card has to say **Update ready**, Arcla X.Y.Z. It opens a tab, makes the feed offer
   nothing (as the real one would once this version is installed) and clicks **Restart**: Arcla has to close and come back by itself with the tab, without the card, with the
   updater's history saying the update succeeded, without the old build's pref (so the files running
   are the new ones) and with the build's BuildID on disk. Pictures: `update-1-ready.png` and
   `update-2-after.png` (Arcla's window), `-screen.png` (the whole screen).
3. The updated app: `codesign --verify --deep --strict` and `macsign.py verify` must pass, its CDHash
   must be the `.dmg` app's, and `diff -r` against the `.dmg`'s app must find nothing.
4. `smoke.py` on the updated app, headless.
5. Gatekeeper: `update_mac.py` marks every file of the old app as downloaded (`com.apple.quarantine`)
   while it runs, as on a person's Mac; afterwards nothing of the updated app may still carry the mark
   unnoticed (the summary says what is left). Then a copy of the updated
   app and a copy of the `.dmg`'s app, both marked as downloaded, through `spctl` and
   `syspolicy_check`: the updated one must get the same verdicts as the fresh one, and nothing may call
   it damaged. Last, the marked copy of the updated app is opened, and the system log must hold it back
   for the same reason as a fresh download, not call it damaged (`first-open-updated.png`).

Everything is in the run's `mac-test` artifact, in `update/`, and on the run's page.

## Tested on a Mac by the release workflow

The release workflow's job **test on a Mac** takes the `.dmg` the macOS build made and tries it on one of
GitHub's Macs with Apple Silicon (`macos-15`). `scripts/check-on-mac.sh DMG OUT-DIR` does all of it, and
runs the same way on any Apple Silicon Mac. The draft release is made only if it passes.

1. **Apple's own check.** It mounts the `.dmg`, copies `Arcla.app` out, and runs
   `codesign --verify --deep --strict --verbose=2` on it. That, `macsign.py verify`, or a signature that is
   not ad-hoc with the hardened runtime fails the job.
2. **Gatekeeper.** It marks a copy as a download, with the mark a browser writes
   (`com.apple.quarantine`), and records what `spctl --assess --type execute -vv` and
   `syspolicy_check distribution` say. Gatekeeper rejects an app that is not notarized, so "rejected" and
   "Notary Ticket Missing" are expected until there is a Developer ID (issue #35) and do not fail the
   job. An answer that calls the app damaged, modified, unsigned or its signature invalid does.
3. **Running it.** After `xattr -cr`, as the release notes tell people, it starts `Contents/MacOS/arcla`
   and runs `test/smoke.py`, `test/update.py` and `test/adblock.py` (the ad blocker shipped with the app:
   installed into a new profile, blocking, its switches), headless, each on a new profile; none asks a real
   site for anything. A failing test fails the job. `update.py` checks the card both for Arcla's own
   check and for Firefox's updater, and that the build has the updater. No other interface test is run
   on the Mac: the rest run on Linux in CI.
4. **A picture.** It starts the app once more with a window and takes a picture of the screen
   (`window.png`).
5. **First open.** It opens another copy still marked as a download, as a person would, and keeps two
   pictures of the screen (after 15 seconds and after a minute: `first-open-15s.png`, `first-open.png`)
   and the system log's lines about it (`first-open.txt`). Nobody is there to click, so macOS is expected
   not to start the app. A log that calls the app damaged fails the job.

6. **An update.** Then the same job installs an older copy of the build and lets Firefox's updater
   update it ([Tried on a Mac by the release workflow](#tried-on-a-mac-by-the-release-workflow)).

Everything is in the run's `mac-test` artifact, kept 30 days, and `summary.md` from it (and
`update/summary.md`) is shown on the run's page.

**Not covered: a person clicking through the first-open prompts** (Done, then System Settings → Privacy &
Security → Open Anyway). That needs someone at a Mac (issue #36).

**Without a new build.** Actions → Release → Run workflow, with **mac_test_run** set to the number of an
earlier run of the workflow (the digits at the end of its address): the build is left out and only this
job and the Windows one run, on that run's builds (build artifacts are kept 7 days). Nothing is signed or published by such
a run. The run has to be from after issue #89 (it needs that run's `mac-update-test` artifact). The job
takes about ten minutes; GitHub charges more for Mac minutes than for Linux ones in a
private repository, which is why it is in the release workflow only and not in CI.

**When it does not pass.** Every step that could wait (mounting, copying, `codesign`, Gatekeeper's tools,
starting the app, each test, the pictures) has its own time limit, and a step that runs into it fails
the job with `STOPPED after N seconds without finishing:` and the command. That is a real failure to look
into: the first version of this job hung for 30 minutes on `open`, which does not return while macOS shows
its prompt. Only one case is GitHub's and can simply be run again: the job ends as cancelled without
having run a single step, with the note "The job was not acquired by Runner of type hosted even after
multiple attempts". Then no Mac was free.

## Tested on Windows by the release workflow

The release workflow's job **test on Windows** takes the installer and the `.zip` the Windows build made
and tries them on one of GitHub's Windows machines (`windows-2025`). `scripts/check-on-windows.ps1` does
it. The draft release is made only if it passes.

1. **The real version.** `application.ini` in the `.zip` still says Firefox's version.
2. **The installer's window.** It starts the installer as a person would, reads the title of its window
   (`Arcla X.Y.Z Setup`), takes a picture of the screen (`installer-window.png`), and closes it without
   clicking anything.
3. **Windows' list of installed apps.** It installs silently (`/S`) into `C:\arcla-check` and reads the
   entry Windows keeps for the app: name `Arcla`, version X.Y.Z, publisher `Arcla`, and Firefox's version
   only in the comment, as "based on Firefox". Exactly one entry. The installed `application.ini` still
   says Firefox's version. **The ad blocker**: uBlock Origin is beside the installed program
   (`distribution\extensions\`), the file pinned in `firefox/ublock.conf`, and `test/adblock.py` passes on
   the installed app, headless (`adblock.txt`).
4. **Uninstall.** It runs the uninstaller and checks that the app and its entry are gone.

5. **Signatures**, when the files are signed ([Windows code signing](#windows-code-signing)): the
   installer, every file in the `.zip` whose product name is Arcla, and the same files once installed have
   to be signed by the expected name. For a release, Windows has to call each signature `Valid` and each
   needs a timestamp. On pull requests the job runs twice: on the files as built, and as **test on Windows
   (rehearsal)** on the files of the signing rehearsal, where Windows only has to find that each signature
   matches its file (the certificate is made up). `signatures.txt` lists what Windows said about each file.

Everything is in the run's `windows-test` artifact (`windows-test-rehearsal` for the rehearsal), kept 30
days, and `summary.md` from it is shown on the run's page. Every wait has its own time limit and fails by name, as on the Mac. Started with
**mac_test_run** ([above](#tested-on-a-mac-by-the-release-workflow)), the workflow runs this job and the
Mac one on that earlier run's builds.

**Not covered:** a person clicking through the installer's pages, SmartScreen's warning on a downloaded
copy, an update from an older installed version (see [Trying an update locally](#trying-an-update-locally)),
and the other interface tests, which run on Linux in CI.

## Windows code signing

**Off today.** No Windows file of a release is signed yet, and SmartScreen warns about them. The release
workflow can have them signed by [SignPath](https://about.signpath.io) with SignPath Foundation's
certificate, free for open-source projects, once SignPath Foundation accepts Arcla
([how to apply](signpath-application.md), [code signing policy](code-signing-policy.md), issue #66).
Windows then shows **SignPath Foundation** as the publisher. Everything below is in place and switched
off; **nothing has been signed by SignPath yet**, so the two SignPath steps themselves are untried.

- **The switch** is the repository variable `SIGNPATH_ENABLED`. Unless it is `true`, the workflow does what
  it did before: the Windows files of a release are the files as built. What the maintainer adds on GitHub
  to turn it on is in [signpath-application.md](signpath-application.md#after-approval).
- **What is signed.** The programs and libraries the build makes from source, which carry the product name
  "Arcla" (25 in Arcla 0.1.2: `arcla.exe`, `xul.dll`, `updater.exe`, the uninstaller `uninstall/helper.exe`
  and so on), the installer's own `setup.exe`, and the installer file. Not signed by Arcla: files that are
  another project's and carry its name. Microsoft's Windows App SDK libraries come signed by Microsoft;
  `dxcompiler.dll`, `onnxruntime.dll` and the two ANGLE libraries stay unsigned. SignPath's terms ask for
  exactly this split, and enforce the product name and one product version on every file it signs.
- **The order**, for a release from `main` with the switch on (job **sign for Windows**):
  1. The Windows build uploads what is to be signed as its own artifact, `windows-to-sign`: the app's `.zip`
     and `setup.exe` taken out of the installer (`scripts/winsign.py to-sign`). SignPath signs an artifact of
     the job that built it, on GitHub's own runners; that is how it knows the files come from this
     repository's workflow.
  2. **First signing request**, SignPath artifact configuration `app`
     ([`firefox/signpath/app.xml`](../firefox/signpath/app.xml)): Arcla's files inside the `.zip`, and
     `setup.exe`. The job waits, up to two hours, for the maintainer to approve the request in
     SignPath.
  3. The job checks what came back and builds the installer again from it (`winsign.py repack`): Firefox's
     own self-extracting part, the signed `setup.exe`, and the files of the signed `.zip`, packed as
     Firefox's packaging packs them. An installer cannot be signed from the inside afterwards, which is why
     it is built again and why there are two requests.
  4. **Second signing request**, configuration `installer`
     ([`firefox/signpath/installer.xml`](../firefox/signpath/installer.xml)): the installer. Again the
     maintainer approves, and the job checks what came back.
  5. The signed `.zip` and installer are the artifact `windows-signed`. From here on every job uses them in
     place of the built ones: the **update file is made from the signed `.zip`**, so an update puts the same
     signed files on a computer as the installer does; **test on Windows** installs the signed installer;
     **release files** takes them, and `SHA256SUMS.txt` is written after that, over the signed files.
- **The installer's own details.** Firefox's self-extracting part is a ready-made program in the Firefox
  source, and its file details say "Firefox" by "Mozilla". SignPath enforces the product name, so
  `winsign.py repack` sets its details to Arcla (product and company "Arcla", description "Arcla Setup", the
  same product version as the other files) and the title of its unpacking window to "Arcla". The details
  had room for a version as long as the part's own (`18.05`), so a longer one, such as `161.0.1`, goes at the
  end of the part's resources, which grow by up to 512 bytes; Windows reads them there, and the part still
  unpacks and starts `setup.exe` (tried on Windows 11 with Firefox 161.0.1's part). An unsigned
  release keeps the installer as Firefox's packaging makes it (issue #67).
- **The checks**, all by `scripts/winsign.py check`, which reads signatures without Microsoft's tools:
  - After each request: every Arcla file has exactly one signature, by "SignPath Foundation", with a
    timestamp, over the file as it is; each signed file is the file that was sent plus a signature (the
    digest the signature is made over is the sent file's); every other file is byte for byte what was sent;
    no file was added or dropped.
  - Before the update file is made, in **release files** and again before the draft release: the Windows
    files are signed. With the switch on there is **no release with an unsigned Windows file**: a failed or
    skipped signing job stops the run. The release notes say "signed" or "not signed" from the files
    themselves.
  - `winsign.py` does not check that the certificate is one Windows trusts or that the signature's
    arithmetic is right. Windows does: **test on Windows** asks Windows about every Arcla file in the `.zip`,
    the installer, and the installed app, and each has to be `Valid`, signed by SignPath Foundation, with a
    timestamp ([above](#tested-on-windows-by-the-release-workflow)).
  - The build fails, on the pull request already, when it makes an Arcla file that `firefox/signpath/app.xml`
    does not name, or no longer makes one it names (a new Firefox can do either). Then make the file again,
    `python3 firefox/scripts/winsign.py config ZIP > firefox/signpath/app.xml`, and paste the new text into
    SignPath (`ZIP` is the `.zip` in the run's `windows-to-sign` artifact). While the switch is off this
    only shows as a failed step in the build and a warning on the rehearsal, which then signs the build's
    own list of Arcla files; it stops no pull request and no release.
  - A program or library whose version details cannot be read is a failure everywhere, never "not
    Arcla's": it could be an Arcla file that would otherwise go out unsigned.
- **The rehearsal.** SignPath only signs releases from `main`, so on pull requests and other branches the
  job **rehearse signing for Windows** does every step with a certificate it makes on the spot in SignPath's
  place (`scripts/winsign-rehearsal.sh`, with `osslsigncode`): it signs the files `app.xml` names, runs the
  same checks, builds the installer again and signs it. **test on Windows (rehearsal)** then installs that
  installer and has Windows compare each signature with its file. Nobody trusts the certificate and nothing
  signed with it is released; the artifact is called `windows-rehearsal-not-for-release`. This is what shows,
  before any release, that an installer built again from signed files still installs and uninstalls.
  `test/test_winsign.py` (in CI) does the same on made-up programs, and checks that 22 ways a signed set of
  files can be wrong are each refused.
- **Each release, for the maintainer.** After the builds (about two hours), SignPath shows a signing
  request: approve it. A few minutes later it shows a second one, for the installer: approve it too. If an
  approval comes later than two hours, the job fails: choose **Re-run failed jobs** on the run's
  page and approve the new requests. Then check and publish the draft release as before.
- **What nobody has seen**: SignPath accepting Arcla; a signing request going through (the names of the
  artifact configurations, the project and the policy have to match what is set up in SignPath, and
  SignPath has to accept the second artifact, which the signing job uploads, as coming from this workflow);
  the text of `app.xml` and `installer.xml` accepted by SignPath; a SignPath-signed Arcla installed; and
  whether SmartScreen then stays quiet. A certificate new to SmartScreen can still be warned about for a
  while. The workflow's own steps around the signing were rehearsed as above.

## From a new Firefox to people's computers

1. **Firefox watch** (`.github/workflows/firefox-watch.yaml`, every day at 06:17 UTC) asks Mozilla for its
   latest Firefox. When it is newer than `firefox/upstream.conf`, it runs `bump-firefox.sh`, which checks the
   signature on Mozilla's checksums against Mozilla's release key, writes the new version and checksums, and
   raises `firefox/VERSION` by one patch step. It checks that Arcla's patches still apply and opens a pull
   request, then starts CI and the release workflow on its branch (a workflow's own pull request starts
   neither by itself). On a branch other than `main` the release workflow only builds, with a throwaway key.
2. **Review and merge** it like any other pull request. CI runs the interface tests on the new Firefox, and
   the release workflow shows both apps still build.
3. **Release** (`.github/workflows/release.yaml`) starts when `firefox/VERSION` changes on `main`, or by hand
   (Actions → Release → Run workflow). It builds Windows and macOS on GitHub's runners, signs the Mac app
   ad-hoc and checks the signature of the app in the `.dmg`, tries the `.dmg` on a Mac
   ([above](#tested-on-a-mac-by-the-release-workflow)) and the installer on Windows
   ([above](#tested-on-windows-by-the-release-workflow)), has the Windows files signed by SignPath when
   that is switched on ([Windows code signing](#windows-code-signing)), signs the update with
   the key from the `release` environment, checks the signature against `firefox/update/certs/primary.der`,
   checks that the files are exactly a release's ([A release's files](#a-releases-files)),
   and makes a **draft** release `arcla-X.Y.Z` with them.
4. **Publish** the draft as the latest release (not as a pre-release). From then on Windows copies update
   within about an hour (at once when Arcla starts), and Macs show the card.

An Arcla-only release (an interface fix, no new Firefox) is the same from step 2: raise `firefox/VERSION` in a
pull request and merge it.

## Setting it up (once, by the maintainer)

Nothing here is ever pasted into a chat, an issue or a commit.

1. **Make the keys** on your own computer, in WSL or any shell with `openssl`, from the repository:
   ```sh
   bash firefox/scripts/make-mar-key.sh
   ```
   It writes the two private keys to `~/.arcla-keys/` (only you can read them) and the two certificates to
   `firefox/update/certs/`. Commit the certificates in a pull request; never commit the keys.
2. **Back up both keys** somewhere off this computer (a password manager's secure notes, or an encrypted
   USB stick). If the primary key is lost, builds that only know it can no longer be updated: everyone would
   have to install by hand again. The secondary key is the spare: a release signed with it is accepted too,
   so a later build can move to a new pair.
3. **Give the release workflow the primary key**: on GitHub, Settings → Environments → New environment
   `release`. Under "Deployment branches and tags" choose "Selected branches and tags" and add `main`. Add an
   environment secret `MAR_SIGNING_KEY` whose value is the whole content of `~/.arcla-keys/mar-primary.pem`.
   Optionally add yourself under "Required reviewers", so each release run waits for your click before it can
   use the key.
4. **Let workflows open pull requests**: Settings → Actions → General → Workflow permissions → tick "Allow
   GitHub Actions to create and approve pull requests". Without it the Firefox watch opens an issue instead,
   naming its branch.

If a key leaks: someone with it, and with a way to change what a release offers, could install their own
code. Make a new pair, put the new primary certificate in place of the old secondary one (so both new
builds and old ones accept the next release), release, then retire the old key.

## Trying an update locally

What was done to test this change, and what to do again after a change to the updater, the patch or the
scripts. Everything stays on this computer and nothing is published.

1. Make a throwaway key pair and build with its certificates (in Linux or WSL):
   `make-mar-key.sh ~/test-keys ~/test-certs`, then `ARCLA_UPDATE_CERTS=~/test-certs apply.sh`,
   `build.sh windows-cross` and `package.sh windows-cross`.
2. `firefox/test/update_e2e_prep.sh ~/test-keys <folder>` makes, from that build, the "installed" copy, a
   newer copy (higher `BuildID`, one extra file, the next Arcla version) and five update feeds: signed with
   the primary key, the secondary key, a stranger's key, for Firefox's channel, and for an older Firefox.
3. On Windows, `python firefox\test\update_e2e.py <the same folder>` serves the feeds on 127.0.0.1 and, for
   each one, unpacks the installed copy again, points it at the feed with `distribution/policies.json`
   (`AppUpdateURL`), starts it on a new profile, has it check, and checks the outcome. It runs headless when
   `MOZ_HEADLESS=1` is set.

When driving Arcla with Marionette, set the preference `app.update.disabledForTesting` to `false`: Marionette
turns updates off otherwise. Firefox's updater writes its log to `updates/last-update.log` in the folder that
`Services.dirsvc.get("UpdRootD", Ci.nsIFile)` names. After an update the running Arcla still reports the old
`BuildID`, because Firefox compiles it into the program; a real release is a new build, so this only
affects the test copy.

## Tested

On 2 December 2026, with a Windows build of this branch (Firefox 161.0, made in WSL with throwaway keys) and
`update_e2e.py`, headless and once with a window:

| Feed | What happened |
|---|---|
| Signed with the primary key | Downloaded, checked and staged in the background; the card said **Update ready**, Arcla 0.1.2. Restart closed Arcla, installed the update (new `BuildID` and the extra file on disk) and opened Arcla again with the tab that was open; the card was gone. |
| Signed with the secondary key | The same. |
| Signed with another key | Refused: error 19 (signature). **Update couldn't install**; nothing on disk changed. |
| For Firefox's channel | Refused: error 22 (channel). |
| For an older Firefox | Refused: error 23 (version). |

`update.py` (the card, both ways it is fed) and `test_mar.py` passed, `update.py` with a window and headless.
`bump-firefox.sh 161.0` reproduced the pinned checksums, and refused a key with another fingerprint.
`make-update.sh mac` was run on a macOS build. Not tried: the release workflow on GitHub's runners until
its first pull request run, a copy in Program Files (the administrator prompt), and anything on a Mac
beyond the card.

On 3 December 2026, for the Mac app's signature (issue #55), on Linux (WSL), with the macOS build of
Firefox 161.0 made there earlier:

- The `.dmg` of release 0.1.1 and the app that build's packaging leaves both fail `check-mac-dmg.sh`:
  21 Mach-O files with only the linker's signature, and no sealed bundle.
- The steps of `package.sh macos-cross` after Firefox's packaging: `macsign.py sign` signed the app,
  Firefox's step made the `.dmg` again, and `check-mac-dmg.sh` on that `.dmg` passed: 21 Mach-O files
  signed, 5 bundles sealed, ad-hoc with the hardened runtime, entitlements as in the Firefox source.
  `make-update.sh mac` on the signed app wrote the same `update-mac.xml` as before (it reads only the
  version and build number).
- `macsign.py verify` accepted Mozilla's signed `Firefox 161.0.dmg` (27 Mach-O files for two processor
  types, 8 sealed bundles), and `test_macsign.py` passed.

The same day, on GitHub's Mac (macOS 15.8.2, Apple Silicon), the job above with the `.dmg` of that pull
request's build (Firefox 161.0):

- `codesign --verify --deep --strict` called the app valid, with its 19 nested parts, and showed
  `Signature=adhoc` with `flags=0x10002(adhoc,runtime)`. `macsign.py verify` said the same there.
- Gatekeeper on the copy marked as a download: `spctl` answered `Arcla.app: rejected` (exit code 3).
  `syspolicy_check distribution` listed "Notary Ticket Missing" and "Internal Xprotect Error: One or more
  files in your application triggered an Xprotect error" (exit code 70). Nothing called the app damaged
  or its signature invalid. The first is what "not notarized" means. **The second is not explained**: it
  names no file (issue #57).
- Opened as a download, macOS showed "“Arcla” Not Opened. Apple could not verify “Arcla” is free of
  malware that may harm your Mac or compromise your privacy", with **Done** and **Move to Trash**, which
  is the prompt the first-open steps start from. The system log's reason: "The file is adhoc signed or
  signed by an unknown certificate chain".
- After `xattr -cr`: `arcla --version` answered `Arcla Arcla 161.0`, `smoke.py` and `update.py` passed
  headless, and the app started with a window and stayed up (`window.png` shows the sidebar and an
  empty page).
- **Not tried: a person clicking through the prompts.** That **Open Anyway** then opens this build is
  what Apple documents for apps that are not notarized, not something seen (issue #36). The release
  0.1.1 `.dmg` was not put through the job, so "damaged" was seen only on the maintainer's Mac.

On 4 December 2026, for the names and versions (issue #62):

- **Before the change**, the Windows job above on the build that became release 0.1.2 (Windows Server
  2025): the installer's window was titled `Arcla Setup`; Windows listed the app as `Arcla (x64 en-US)`,
  version `161.0`, publisher `Mozilla`, comment `Arcla 161.0 (x64 en-US)`; the About window said
  `161.0 (64-bit)`; the downloads were `arcla-161.0.en-US.win64.installer.exe`,
  `arcla-161.0.en-US.win64.zip` and `arcla-161.0.en-US.mac.dmg`. The window that unpacks the installer
  was titled `7% Extracting` and so on. The job installed and uninstalled in 70 seconds.
- **The About window and the card**: `update.py` passed headless on Windows 11 on a preview copy of
  Firefox 161.0: `7.8.9 (64-bit)` with `Based on Firefox 161.0` under it, Firefox's own line without an
  Arcla version, and `Arcla 9.9.9, based on Firefox 999.0` on the card. `smoke.py` passed there too.
  A picture of the About window was looked at: the new line sits under the version, over nothing.
- **The names**: `test_release_files.py` passed on Linux (WSL).
- **The installer's title and Windows' list with the new texts** need a build, which the release
  workflow made on the pull request for issue #62; its **test on Windows**, **test on a Mac** and
  **release files** jobs passing there are the check. The pull request says what they showed.
- **Not tried:** a release from `main` with the new jobs (the draft release step runs only there), an
  update from an installed 0.1.2 to a build with the new texts, and a person looking at Windows'
  Settings → Apps → Installed apps (the job reads the registry values that page shows).

On 5 December 2026, for when it checks (issue #90): `update.py` passed headless on Windows 11 on a preview
copy of Firefox 161.0. Arcla asked the (stand-in) updater 9 seconds after the window was ready, once; the
Mac card's reads at a start, after half an hour (none) and after an hour were checked with the clock set by
hand. **Not seen for real:** an hour passing, Firefox's own timer firing, and a check at start reaching
GitHub's feed on an installed Arcla, which a test may not do. Those follow from Firefox's timer reading
`app.update.interval` and from the call Arcla makes being the one that timer makes.

On 5 December 2026, for the move to Firefox 161.0.1 (issue #61), on Windows 11:

- `bump-firefox.sh 161.0.1` (in WSL) checked the signature on Mozilla's `SHA256SUMS` against Mozilla's
  release key and wrote the same checksums as the Firefox watch's branch; `firefox/VERSION` was set back,
  since the version is raised in its own pull request. `fetch.sh` and `apply.sh`: all five patches apply.
- **An installed 161.0 offered and taking a 161.0.1 update**, with `update_e2e.py` on the Windows build of
  Firefox 161.0 made with throwaway keys for the test of 2 December. The new copy in the feed was that build
  with `Version` and `Milestone` set to 161.0.1, one `BuildID` later and with one extra file; its `.mar`
  says version 161.0.1 and its feed `appVersion="161.0.1"`. Headless: the card said **Update ready**,
  Restart installed it, and the files on disk then said 161.0.1, with the new `BuildID` and the extra file.
  The same build refused a `.mar` for 160.0 (error 23). The updater's own check (`archivereader.cpp` in the
  161.0.1 source) refuses only a `.mar` older than the running Firefox.
- **Not tried**: a real build on 161.0.1 (the release workflow makes one on the pull request and on `main`),
  and an update from a published release to it.

## Not done

- Signed Windows binaries (no SmartScreen warning): free for open-source projects through SignPath
  Foundation, once it accepts Arcla. The release workflow's part is built and switched off
  ([Windows code signing](#windows-code-signing), [how to apply](signpath-application.md), issue #66).
  Firefox's maintenance service (updates in Program Files without the administrator prompt) is still left
  out of the build; turning it on for signed builds is a change of its own.
- Mac apps signed with an Apple Developer ID and notarized (no "Open Anyway" step, and updates of an app
  its user cannot write; issue #35). That certificate costs money.
- Partial updates (only what changed). Every update is the whole app, about 100 MB.
- Linux: there is no Linux release.
