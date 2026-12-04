# Applying to SignPath Foundation

For the maintainer. This is how to get free Windows code signing for Arcla from
[SignPath Foundation](https://signpath.org) (issue [#66](https://github.com/roee-hersh/arcla/issues/66)).
Everything here was read on signpath.org and docs.signpath.io on 4 December 2026. Their terms page is
marked "Draft", so read it again before you apply: <https://signpath.org/terms>.

Nothing can be signed before SignPath accepts Arcla. Until then releases stay as they are.

## What you get

- SignPath signs Arcla's Windows files with a certificate that belongs to SignPath Foundation. Windows
  then shows **SignPath Foundation** as the publisher, not your name and not "Arcla".
- It is free for open-source projects.
- SignPath decides. Their terms say they are under no obligation to accept a project, and that they do
  not discuss the decision.

## What SignPath asks

Each line is from their terms. The right column says where Arcla stands today.

| Condition | Arcla today |
|---|---|
| An OSI-approved open-source license for all parts, with no commercial second license. | Done: [MPL-2.0](../LICENSE), the license of Firefox. |
| No proprietary parts. "System libraries" may be included. | The repository has none. The Windows package includes Microsoft's Windows App SDK libraries, as Firefox does. They are signed by Microsoft and Arcla does not sign them. SignPath may ask about them. |
| No malware and no "hacking tools". | Yes. |
| The project is actively maintained. | Yes. |
| The project is already released in the form that is to be signed. | Yes: releases since 0.1.0, each with an installer and a `.zip`. |
| The download page says what the software does. | Yes: `README.md`. |
| The project has a reputation that can be checked. The form asks for links: press, blog posts, download numbers, community talk. | **Weak.** See [The weak point](#the-weak-point). |
| You sign only your own project, and only files built from your own source. A changed copy of another project ("upstream") may be signed if upstream publishes signed builds, the project clearly shows it is a fork, and it is based on upstream's released branches. | Arcla is a changed Firefox. Mozilla signs Firefox, Arcla says it is built on Firefox, and it builds from Mozilla's release source. Another Firefox-based browser (Floorp) is in the program. Arcla is not a "fork" on GitHub, so SignPath may ask how it is built: point them to the [code signing policy](code-signing-policy.md#how-a-release-is-built). |
| Files from other projects must not be signed with Arcla's certificate, but may be inside the signed installer. | The design signs only files whose product name is "Arcla". |
| All team members use multi-factor login, on GitHub and on SignPath. | **You do this**, see below. |
| Roles are named: authors (committers), reviewers, approvers. | Done: [code signing policy](code-signing-policy.md). You hold all three. |
| A page called "Code signing policy" on the project's home page and on the download pages, with the line "Free code signing provided by SignPath.io, certificate by SignPath Foundation", the roles, and the privacy policy. | Done: the [policy page](code-signing-policy.md), linked from `README.md` (the Download section and its own section) and from the release notes. |
| Software that sends user data somewhere the user did not choose must have a privacy policy, show it during installation, and let the user turn it off. | Arcla's makers receive nothing ([privacy.md](privacy.md)). Arcla is Firefox underneath and uses Firefox's online services. The installer does not show a privacy policy. SignPath may ask about this. |
| No changes to the system without a warning; an uninstaller. | Yes: the installer is Firefox's, and it adds an uninstaller. |
| Every signed file has its product name set to the project's name, and the same product version in every file. SignPath enforces this. | Product name is "Arcla" and the version is the same in every file Arcla builds. One thing to fix first: issue [#67](https://github.com/roee-hersh/arcla/issues/67). |
| Files are built from source in a way SignPath can check: by GitHub Actions, on GitHub's own runners, from the public repository. | Yes: `.github/workflows/release.yaml`. |
| Every release is approved by hand in SignPath by a team member. | You, for each release. |
| If someone complains about a signed file, the team helps SignPath look into it. | You. |

## The weak point

SignPath signs programs in its own name, so it wants proof that people use and trust the project. Their
words: "we require a certain verifiable reputation". Arcla is new: on 4 December 2026 the repository was
11 days old, with 1 star and about 60 downloads over three releases. There is no press and no Wikipedia page.

So SignPath may say no for now. That is not final: you can apply again when Arcla has more users. It may
be better to wait until there are real numbers to show (stars, downloads, a post about Arcla with
comments). You decide when to apply.

## Before you apply

1. **Turn on two-factor login on GitHub.** GitHub → your picture → Settings → Password and authentication →
   Two-factor authentication. If it is already on, nothing to do.
2. **Fix issue [#67](https://github.com/roee-hersh/arcla/issues/67)** (Arcla's Windows files name Mozilla
   as their company). A file that says "Mozilla Corporation" and is signed by SignPath Foundation looks wrong.
3. **Give the repository a description** on GitHub (the gear next to "About" on the repository page), for
   example the tagline below. Reviewers look at this page first.
4. Optional: protect `main` (Settings → Rules → Rulesets → New branch ruleset: require a pull request
   before merging, and require the CI check to pass). The policy page already says every change goes
   through a pull request. A ruleset makes GitHub enforce it, and SignPath can check for one.

## The form

The form is at <https://signpath.org/apply>. A star (*) means the form requires the field. Copy the text
from the right column.

| Field | What to enter |
|---|---|
| Project Name * | `Arcla` |
| Repository URL * | `https://github.com/roee-hersh/arcla` |
| Homepage URL * | `https://github.com/roee-hersh/arcla` |
| Download URL | `https://github.com/roee-hersh/arcla#download` (this section names SignPath Foundation, as the form asks) |
| Privacy Policy URL | `https://github.com/roee-hersh/arcla/blob/main/docs/privacy.md` |
| Wikipedia URL (optional) | Leave empty. |
| Tagline * | `A sidebar-first desktop browser built on Firefox: vertical tabs, spaces, folders and a command bar.` |
| Category * | `Productivity`. If it is not in the list, `Other`. |
| Description * | The text under [Description](#description). |
| Reputation * | The text under [Reputation](#reputation), with today's numbers. |
| Maintainer Type | The choice for one person (an individual), not a company or a foundation. |
| Build System * | `GitHub Actions` |
| First Name *, Last Name * | Your own name. SignPath makes your account with it. |
| Email * | Your own email address. The account and all messages about the application go there. |
| Company Name | Leave empty. |
| Primary Discovery Channel * | How you first heard of SignPath Foundation. Choose what is true for you. |
| Please specify the exact source (optional) | For example `Web search for free code signing for open source`. |
| "I have read and agree to the SignPath Foundation Code of Conduct…" * | Read <https://signpath.org/terms> first. Tick it only if you agree. |
| "I agree to receive other communications from SignPath." | Your choice. It is not required. |
| "I agree to allow SignPath to store and process my personal data." * | Required to apply. Your choice. |

The lists (Category, Maintainer Type, Build System, Primary Discovery Channel) could not be read when
this page was written, so their exact choices may differ a little from the words above. The form also
has a reCAPTCHA check.

### Description

```
Arcla is an open-source desktop web browser for Windows and macOS with a sidebar-first window: vertical tabs, spaces with their own colours and logins, favorites, pinned tabs, folders, split view and a command bar instead of a toolbar. It is built on Firefox: Arcla's own interface code, branding and a few small patches are laid over Mozilla's unmodified Firefox release source, and the whole browser is built from source by GitHub Actions in the public repository. Everything is under the MPL-2.0 license. Arcla is a personal open-source project and is not made or endorsed by Mozilla.
```

### Reputation

Write only what is true on the day you apply. Fill in the numbers from the repository page and from
<https://github.com/roee-hersh/arcla/releases>. Add links to any post, article or discussion about Arcla.

```
Arcla is a new project (first release on 30 November 2026). GitHub: <N> stars, <N> downloads across <N> releases (https://github.com/roee-hersh/arcla/releases). All development is public: every change is a pull request with automated interface tests, and releases are built only by GitHub Actions from the repository (https://github.com/roee-hersh/arcla/actions). Code signing policy: https://github.com/roee-hersh/arcla/blob/main/docs/code-signing-policy.md
```

## Only you can do these

Nobody else, and no assistant, does these for you:

- Decide when to apply, and send the form (the reCAPTCHA and the three tick boxes are yours).
- Read and accept SignPath's terms.
- Create the SignPath account and set its password. Keep the password in your password manager.
- Turn on two-factor login on GitHub and on SignPath.
- Answer SignPath's emails.
- After approval: make the API token in SignPath and add it to GitHub as a secret (see below). Never
  paste it into a chat, an issue or a commit.
- Approve each signing request in SignPath, for every release.

## After you send the form

SignPath's pages do not say how long it takes or what the answer looks like. Expect an email to the
address you gave. If they ask questions, the answers are in the [code signing policy](code-signing-policy.md)
and in the table above.

## After approval

SignPath's pages do not describe their side step by step, so follow their email first. The release
workflow is ready and switched off ([how it works](updates.md#windows-code-signing)). To turn it on:

### 1. In SignPath

Sign in at app.signpath.io with the account they made for you, and turn on two-factor login. Then check,
or set up, these. The names matter: the workflow asks for them.

| What | Name ("slug") the workflow uses |
|---|---|
| The project | `arcla` |
| The signing policy for releases, using the SignPath Foundation certificate | `release-signing` |
| An artifact configuration | `app`, with the text of [`firefox/signpath/app.xml`](../firefox/signpath/app.xml) |
| A second artifact configuration | `installer`, with the text of [`firefox/signpath/installer.xml`](../firefox/signpath/installer.xml) |

- Link the project to the trusted build system **GitHub.com**, and the project to the repository
  `https://github.com/roee-hersh/arcla`.
- In the signing policy, make yourself the **approver**, and allow signing only from the `main` branch if
  SignPath offers that.
- If SignPath set up other names for the project or the policy, you do not have to rename them: give
  GitHub the names in step 3. The two artifact configurations have to be called `app` and `installer`.
- Copy the **organization id** (a long code with dashes, on the organization's page in SignPath).

### 2. An API token

In SignPath, make a user for CI ("submitter") or use the one SignPath made, give it the right to submit
signing requests for the `release-signing` policy, and create an **API token** for it. SignPath shows the
token once. Do not paste it anywhere except in step 3.

### 3. In GitHub

In the repository on GitHub, open **Settings**.

| Where | Name | Value |
|---|---|---|
| Environments → `release` → Environment secrets → Add secret | `SIGNPATH_API_TOKEN` | The API token from step 2. It sits next to `MAR_SIGNING_KEY`, and only a release from `main` can read it. |
| Secrets and variables → Actions → **Variables** tab → New repository variable | `SIGNPATH_ORGANIZATION_ID` | The organization id from step 1. |
| the same place | `SIGNPATH_ENABLED` | `true`. **This is the switch.** Add it last. To switch signing off again, delete it or set it to anything else. |
| the same place, only if the names differ | `SIGNPATH_PROJECT_SLUG` | The project's name in SignPath, if it is not `arcla`. |
| the same place, only if the names differ | `SIGNPATH_SIGNING_POLICY_SLUG` | The signing policy's name in SignPath, if it is not `release-signing`. |

That is one secret and two variables, or up to four variables.

### 4. The first signed release

1. Make a release as usual (raise `firefox/VERSION` in a pull request and merge it).
2. After the builds, about two hours, SignPath shows a **signing request**. Check that it is from the
   `main` branch of `roee-hersh/arcla` and approve it.
3. A few minutes later SignPath shows a **second request**, for the installer. Approve it too.
4. If you approve later than two hours after a request appeared, the workflow gives up. On the
   run's page choose **Re-run failed jobs** and approve the new requests.
5. The workflow checks every signature, tests the signed installer on Windows, and makes the draft
   release. Its notes then say the Windows files are signed. Try the installer yourself before you publish.

If the first request fails in SignPath because of the text of an artifact configuration (nobody could try
that text against SignPath before), the error names the line. Fix it in SignPath and in the file in
`firefox/signpath/`, and run the failed job again.

After every release with a new Firefox, look at the release workflow on the pull request: if the step
"What Windows code signing would sign" fails, Arcla has a new file to sign. The step's message says how to
make `firefox/signpath/app.xml` again. The `.zip` the command needs is in the run's `windows-to-sign`
artifact (bottom of the run's page): download it, unzip it, and give the command the `.zip` inside. Then
paste the new text into SignPath's `app` configuration.

## What nobody has seen yet

- That SignPath accepts Arcla.
- A signing request going through. The workflow's steps around it were rehearsed with a made-up
  certificate, and the installer built again from signed files was installed on Windows by the workflow.
  SignPath's own part could not be tried: the two configuration texts, the names above, and whether
  SignPath accepts the second request, whose file comes from the signing job and not from the build job.
- That a SignPath-signed Arcla installs and runs, and that SmartScreen stops warning. A new certificate
  name can still get a SmartScreen warning for a while, until enough people have run the file.
- Mac signing is a different thing (an Apple Developer ID, issue #35). SignPath does not cover it.
