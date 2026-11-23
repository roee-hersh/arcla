# Working in this repository

## Finishing a change

Do not stop at a pushed branch. Take every change all the way to a merge into
`main`, and merge only complete, working changes.

1. Update the documentation for what changed, every time: the feature list, shortcut table,
   layout section and "Not built yet" list in `README.md`, and `docs/screenshot.png` when the
   main window looks different (the test writes a fresh one to `test/out/01-main.png`).
   A README that shows the old behaviour is a bug in the pull request, not a follow-up.
2. Run `/code-review high main` on the diff (level first, then the base) and fix every finding.
3. Run `/security-review` and fix every finding. It diffs against `origin/HEAD`; if that is
   missing or is not `main`, run `git remote set-head origin main` first.
4. Run the local check, after the review fixes, and get it clean:
   `npm run test:headless` on headless Linux (the same command CI runs, on a 1440x900
   display), `npm test` elsewhere. Behaviour that changed
   needs a step in `test/smoke.js` that exercises it.
5. Open a pull request using `.github/pull_request_template.md`. Mention the
   issue it closes when there is one.
6. Wait for CI on the pull request to pass, then squash-merge with the PR
   title and `(#N)` suffix. If CI is red, fix and push; never merge over a
   failure, and never skip or disable a test to get green. A failure in code the
   change does not touch (the Electron binary failing to download, for example)
   may be re-run once; if it fails again, say so and stop.
7. Update issues: close the ones the change resolves with a comment naming the pull
   request, and open one for any problem found along the way that the change does not fix.

## When asked for a review

When the maintainer asks for a code review or a security review on its own, fix the findings
in the same turn, then report what was fixed. Never stop at a list of findings and wait to be asked.

## Authority

The maintainer asked for this flow. Do all of it without waiting for a go-ahead;
ask first only for changes that are destructive or clearly outside what was requested.
