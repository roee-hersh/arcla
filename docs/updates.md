# Updates

How released Arcla keeps itself up to date, how a new Firefox release becomes an Arcla release, and
what the maintainer has to set up once. The point is security: Mozilla ships Firefox security fixes
every few weeks, and Arcla is only as safe as the Firefox it is built on.

## What people see

- **Windows.** Arcla uses Firefox's own updater. It checks every 12 hours, downloads an update in the
  background and checks its signature. When the update is ready, a card above the space switcher says
  **Update ready**, with the new version (and the new Firefox version, when that changes), **Restart** and
  **Later**. Restart closes Arcla, installs the update and opens Arcla again with the same tabs. Later hides
  the card until the next start. The card stands in for Firefox's own prompt; the menu button keeps its badge.
  - A copy installed in Program Files asks for administrator permission when the update is installed.
    Firefox avoids that with its maintenance service, which only works with signed Windows binaries.
  - When an update cannot be installed, the card says **Update couldn't install**, and **Get it** opens the
    latest release's page.
- **macOS.** The card says **New Arcla version** and **Download** opens the release page, where the
  new `.dmg` is. Installing it is by hand. The reason: Firefox's updater rewrites files inside the app,
  and on a Mac that breaks the signature each Mac gives the unsigned app
  (`codesign --force --deep --sign -`), after which macOS may refuse to start it. Nobody could try it on a
  Mac. With an Apple Developer ID (signed and notarized builds) the Mac could use the updater too.
- **Arcla 0.1.0** was built without an updater. Everyone installs the first release after it by hand once.

## How it works

```
GitHub release "arcla-X.Y.Z", published as the latest release
├── arcla-X.Y.Z-win64.complete.mar   the whole app, signed with Arcla's update key
├── update-win64.xml                 says which version that is, and the .mar's address, size and SHA-512
├── update-mac.xml                   the same without a .mar, for the Mac card
└── the .zip, installer, .dmg and SHA256SUMS.txt
```

- Every Windows build reads `https://github.com/roee-hersh/arcla/releases/latest/download/update-win64.xml`
  (patch `0004-update-from-arcla-releases.patch`). macOS builds read `update-mac.xml` from the same place,
  in `arcla.js`. "Latest" is the newest published release that is not a pre-release or a draft, so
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
  `tools/update-packaging/make_full_update.sh`; `scripts/make-mar-key.sh` makes the keys;
  `scripts/bump-firefox.sh` moves Arcla to another Firefox release. Each script's header says how to run it.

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
   (Actions → Release → Run workflow). It builds Windows and macOS on GitHub's runners, signs the update with
   the key from the `release` environment, checks the signature against `firefox/update/certs/primary.der`,
   and makes a **draft** release `arcla-X.Y.Z` with every file.
4. **Publish** the draft as the latest release (not as a pre-release). From then on Windows copies update
   within about 12 hours, and Macs show the card.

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

## Not done

- Signed Windows binaries (no SmartScreen warning, no administrator prompt for Program Files) and signed,
  notarized Mac apps (Firefox's updater on macOS). Both need certificates that cost money.
- Partial updates (only what changed). Every update is the whole app, about 100 MB.
- Linux: there is no Linux release.
