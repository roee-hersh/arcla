# Working in this repository

Arcla is built on Chromium (`chromium/`). The Firefox build ended at 0.1.6 (tag `arcla-0.1.6`) and is gone
from `main`. The Chromium tree is `~/cr/chromium/src`; work is done there and copied here with
`sh chromium/scripts/export.sh` (`chromium/README.md`).

## Finishing a change

Do not stop at a pushed branch. Take every change all the way to a merge into
`main`, and merge only complete, working changes.

1. Update the documentation for what changed, every time: the feature list, shortcut table,
   layout section and "Not built yet" list in `README.md`, the feature's entry in `chromium/README.md`,
   and the pictures in `docs/pictures/` when the window looks different (the tests save screenshots with `--out`).
   A README that shows the old behaviour is a bug in the pull request, not a follow-up.
2. Run `/code-review high main` on the diff (level first, then the base) and fix every finding.
3. Run `/security-review` and fix every finding. It diffs against `origin/HEAD`; if that is
   missing or is not `main`, run `git remote set-head origin main` first.
4. Build (`sh chromium/scripts/build.sh`) and run the local check, after the review fixes, and get it clean:
   the interface tests in `chromium/test/`, `python3 chromium/test/<script>.py <Arcla.app/Contents/MacOS/Arcla> --out DIR`
   (`docs/chromium-mac.md`, "The tests on a Mac"). Run every script that covers what changed. Behaviour that
   changed needs a step in the test script for that feature (`smoke.py`, `pins.py`, `split.py`, ...) that
   exercises it. A test that fails on a known flake (a screenshot that times out) may be run again once.
5. Open a pull request using `.github/pull_request_template.md`. Mention the
   issue it closes when there is one.
6. Wait for CI on the pull request to pass (`.github/workflows/ci.yaml`: the checks that need no Chromium
   tree), then squash-merge with the PR title and `(#N)` suffix. If CI is red, fix and push; never merge over
   a failure, and never skip or disable a test to get green.
7. Update issues: close the ones the change resolves with a comment naming the pull
   request, and open one for any problem found along the way that the change does not fix.

A release is its own step: `docs/updates.md`, "Making a release".

## When asked for a review

When the maintainer asks for a code review or a security review on its own, fix the findings
in the same turn, then report what was fixed. Never stop at a list of findings and wait to be asked.

## Authority

The maintainer asked for this flow. Do all of it without waiting for a go-ahead;
ask first only for changes that are destructive or clearly outside what was requested.
