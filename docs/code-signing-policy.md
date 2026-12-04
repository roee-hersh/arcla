# Code signing policy

**Status: not signed yet.** Arcla plans to sign its Windows releases through
[SignPath Foundation](https://signpath.org)'s program for open-source projects (issue
[#66](https://github.com/roee-hersh/arcla/issues/66)). Until SignPath Foundation accepts the project, the
Windows files of every release are unsigned and Windows SmartScreen warns about them. This page is the
policy the project follows from the first signed release on; the parts about signing describe how it
will work then.

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by
[SignPath Foundation](https://signpath.org).

The publisher Windows shows for a signed Arcla is therefore "SignPath Foundation". The signature says
that the file was built by this repository's release workflow from this repository's source.

## Team roles

Arcla has one maintainer, who holds every role:

- Committers and reviewers: [Roee Hershko (@roee-hersh)](https://github.com/roee-hersh)
- Approvers: [Roee Hershko (@roee-hersh)](https://github.com/roee-hersh)

What the roles mean here:

- **Committers** may change the source without another person's review. The maintainer owns this
  repository and is its only committer. The project's rule ([`CLAUDE.md`](../CLAUDE.md)) is that every
  change, the maintainer's too, is a pull request, merged only after the tests in
  [CI](../.github/workflows/ci.yaml) pass.
- **Reviewers** read every change proposed by someone who is not a committer before it is merged. A pull
  request from anyone else is merged only after the maintainer has reviewed it, with special care for the
  build scripts and workflows (`firefox/scripts/`, `firefox/patches/`, `.github/workflows/`).
- **Approvers** decide whether a release may be signed. Each signing request is approved by hand in
  SignPath by the maintainer, for a release they have checked.

Everyone with a role must sign in to GitHub and to SignPath with multi-factor authentication.

## What is signed

- Signed: the Windows programs and libraries that Arcla's release workflow builds from source (`arcla.exe`,
  `xul.dll` and the others whose product name is "Arcla"), the installer's own program and uninstaller, and
  the installer file `Arcla-<version>-windows-setup.exe`. The `.zip` and the update file hold the same
  signed files.
- Not signed by Arcla: files in the package that are another project's and carry its name, not Arcla's.
  Microsoft's own libraries (the Windows App SDK files) keep Microsoft's signature; a few open-source
  libraries that are part of Firefox's build (for example `onnxruntime.dll` and the ANGLE libraries)
  stay unsigned.
- Only releases are signed: builds of the `main` branch of this repository, made by the release workflow.
  Builds of pull requests and of other branches are never sent for signing.

## How a release is built

Everything is built by GitHub Actions on GitHub's own runners, from this public repository, by
[`.github/workflows/release.yaml`](../.github/workflows/release.yaml). Nothing is built or signed on
anyone's own computer.

1. The workflow downloads the Firefox source of the version pinned in
   [`firefox/upstream.conf`](../firefox/upstream.conf) from Mozilla and checks its SHA-256 against the
   pinned one.
2. It lays Arcla over that source: the files in [`firefox/src/`](../firefox/src) and
   [`firefox/branding/`](../firefox/branding), and the patches in [`firefox/patches/`](../firefox/patches).
3. It builds Arcla for Windows and packages it.
4. From the first signed release on: the build's files are sent from the workflow to SignPath, which
   checks that they come from this repository's workflow. The maintainer approves the request, and
   SignPath signs the files. The workflow builds the installer again from the signed files and sends it
   the same way. It checks every signature, and that nothing but signatures was added, and makes the
   update file from the signed files ([details](updates.md#windows-code-signing)).
5. The workflow puts everything in a draft release, which the maintainer publishes.

Arcla is a modified Firefox, and says so: it is built from Mozilla's unmodified Firefox release source plus
the changes in this repository. All of it is open source; see [License](../README.md#license).

How updates are signed and checked is a separate thing, described in [updates.md](updates.md): the update
file has its own signature, which Arcla's updater checks.

## Privacy policy

[What Arcla sends anywhere](privacy.md). In short: Arcla's makers run no server and receive nothing. Arcla
is Firefox underneath, so Firefox's own online services work as they do in Firefox; Mozilla's
[privacy notice](https://www.mozilla.org/privacy/firefox/) describes those.

## Uninstalling

The installer adds Arcla to Windows' list of installed apps (Settings → Apps → Installed apps), and Arcla
is removed from there. The `.zip` installs nothing: delete its folder.

## Reporting a problem

If a file signed for Arcla does something it should not, open an
[issue](https://github.com/roee-hersh/arcla/issues) here. A signed file that breaks SignPath Foundation's
rules, malware above all, can also be reported to SignPath at support@signpath.io.
