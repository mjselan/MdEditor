# General packaging guidance

This page distills the cross-platform patterns behind the installers: the
rules that keep releases reproducible regardless of OS. For per-platform
staging manifests, tool names, and troubleshooting see
[packaging.md](packaging.md); for the build commands see the
[README](../README.md).

The guidance is written from this project's scripts, so every rule below is
something the repository actually does — not aspiration.

## Version numbers: one source, everything else derived

`CMakeLists.txt` `project(VERSION ...)` is the only place a release version
is edited. Installer metadata, package metadata, and asset filenames all
derive from it:

- `Installer/sync-versions.cmake` rewrites the `<Version>` tags in each
  platform's `config.xml` and `package.xml`. It runs automatically from every
  `make-installer` script, so a bump never touches `Installer/` by hand.
- CI re-runs the sync and fails on `git diff --exit-code -- Installer`, so
  committed metadata cannot silently drift from the build version.
- `<ReleaseDate>` is re-stamped only when the version actually changed.
  Conditional stamping is what makes the script idempotent — an
  unconditional `date` stamp would make the CI drift check fail on every
  run.
- Generated metadata is committed (it is part of the installer source), so
  the sync result must be part of the version-bump commit.

General rule: derive, don't duplicate. If a second file must carry the
version, generate it and verify the result in CI rather than trusting
review.

Asset filenames take the version from the release tag
(`MARKDOWNEDITOR_VERSION`), falling back to `CMakeLists.txt` when unset.
That fallback is a safety net, not a license to skip the bump: a tag whose
assets disagree with the tree is a dropped version bump, and the release
notes should match the shipped code.

## Releases are tag-driven

Pushing a `v*` tag is the only release trigger
(`.github/workflows/release.yml`). Each of the three jobs builds its
installer and attaches it to the matching GitHub Release.

Consequences worth remembering:

- **A tag pins the code.** Re-pushing a tag rebuilds exactly the tagged
  commit; commits made afterwards are not included. To ship them, cut a new
  version.
- **Deleting a release does not delete its tag.** To regenerate assets,
  delete and re-push the tag (full workflow re-run) or cut a new version.
- **CI artifacts are not a distribution channel.** They expire; the release
  asset is the permanent copy. Treat upload-to-release as the last step,
  not an afterthought.
- **Every version gets a `CHANGELOG.md` entry** whose date matches the tag
  date. The changelog is the human-facing record of what the installer
  actually changed.

## Stage payloads into disposable, per-platform directories

Every platform splits packaging into two scripts: one *deploy* step that
assembles a self-contained runtime tree, and one *make-installer* step that
wraps that tree in the OS-native container. Keep the split — it lets you
test the deployed app before an installer exists.

Rules the scripts follow:

- Staged payload directories live under the installer tree, are gitignored,
  and are cleaned at the start of a run, so repeated runs cannot accumulate
  stale files.
- Each platform stages into its own package data directory, so building one
  platform (or running CI jobs in parallel) never clobbers another's
  payload.
- Scripts discover tools (`binarycreator`, the Qt deploy tool, the
  compiler, the redist directory) instead of assuming absolute install
  paths, and honor environment overrides (`QT_DIR`, `IFW_BIN`, preset and
  version variables).
- Optional runtime pieces (in this project: spell-check libraries and
  dictionaries) are staged when present and skipped gracefully when absent,
  so a reduced local environment still yields a working installer.
- Failures that would produce a broken package fail loudly and stop the
  script (`set -Eeuo pipefail` on macOS/Linux, error-level checks on
  Windows). Silent partial staging is worse than a red build.

## Bundle the runtime, not the operating system

An installer should be self-sufficient on a clean machine of the supported
OS version, without requiring users to install Qt or set environment
variables.

- Ship the framework libraries, plugins, translations, and compiler runtime
  the app links against.
- Deliberately exclude libraries the OS is expected to provide, and
  document that expectation next to the list of what *is* bundled.
- Build on the oldest OS you support. On Linux this is an ABI question
  (glibc), not a kernel question; measuring the staged tree's required
  symbol versions turns a future toolchain bump into a visible failure
  instead of a silent one.
- Prefer relative lookup over environment setup: a generated config file
  plus relative runtime search paths (`qt.conf` + `RPATH`, bundle-relative
  framework paths) means a user never needs `LD_LIBRARY_PATH`-style
  variables.
- Verify with the platform's own inspection tool (`ldd`, `otool`,
  dependency walkers) as part of packaging — and check the *plugins* too,
  since a missing platform plugin looks like an app that will not start.

## One behavior, thin platform shims

Behavior that should feel identical across platforms should exist once, as
identical per-platform copies with a header naming the canonical source and
its siblings. This project does that for the installer wizard stylesheet
and the controller script; both are wired per platform through that
platform's `config.xml`.

Keep the shims small: the controller script branches on
`systemInfo.productType` internally rather than being forked per OS. When
you do have to copy a file, write the sync note *first* — a copy without a
"keep these in sync" header will diverge.

Platform asymmetry is fine, but must be stated: not every platform uses the
same installer technology, and the native macOS disk image has no installer
wizard, so wizard-level behavior simply does not apply there.

## Make upgrade and overwrite behavior explicit

Installer defaults are conservative: installing into a directory that
already contains an installation usually aborts. That is safe but
unhelpful for users who just want the new version.

The deliberate flow here is:

1. Detect a prior installation by the presence of its maintenance tool in
   the target directory (the maintenance tool's path differs per platform,
   so the check is platform-aware).
2. Prompt before overwriting.
3. On approval, purge the old installation non-interactively, then install.
4. On refusal, re-arm the default directory-in-use protection so the user
   is guided to another folder instead of silently mixing files.

The purge is invoked through the previous installation's own maintenance
tool, so file lists and platform registration entries are removed by the
component that created them. Uninstall operations are transactional, which
is what makes this reuse safe.

Test "install twice into the same directory" for every platform and every
installer format — that path is rarely exercised by a normal install and is
where stale-file bugs hide.

## File associations are an installer responsibility

Each OS associates file types through a different mechanism, but the shape
of the solution is the same: declare the extensions and MIME type, point
the launch command at the app, and let uninstall reverse it.

- **Windows** — registry entries via the installer framework's
  `RegisterFileType` operation under a shared programmatic id.
- **Linux** — a desktop entry with a `MimeType=` line and file arguments,
  written to the user's applications directory.
- **macOS** — document type declarations in the bundle's `Info.plist`
  (export the UTI, tag the extensions, claim the Editor role).

Guidelines:

- Claim `Alternate`/non-default handling unless the app genuinely should
  become the system default. Users keep their current editor and still see
  the app in "Open With".
- Registering the type is only half the job: the application must handle
  file-open events, not just command-line arguments. macOS in particular
  delivers opens through the event loop, which can arrive before the main
  window exists.
- Register only formats the app can actually open, and keep the extension
  list in one place per platform so the installer and the code cannot
  disagree.
- Smoke-test both a cold start (app not running) and a warm start (app
  already open) — the two take different code paths.

## Document the mechanics alongside the scripts

Packaging knowledge decays faster than application code. When a deployment
step changes, update the step list in [packaging.md](packaging.md) in the
same commit: its numbered `macdeploy.sh` steps and staging tables exist so
the next person does not have to reverse-engineer a shell script.

Distinguish three levels and keep each honest:

- **README** — what users get and how to build/pack it.
- **packaging.md** — exact staged contents, tool versions, and known
  platform quirks.
- **this page** — reusable rules and the reasoning behind them.

Also record what was *not* verified. A packaging doc that claims a flow is
tested when only one platform was exercised is worse than one that says
which platform still needs a manual run.

## Release checklist

1. Bump `VERSION` in `CMakeLists.txt` — that is the only manual version
   edit.
2. Add the `CHANGELOG.md` entry with the intended release date.
3. Run the packaging scripts (they sync installer metadata), then commit
   the generated `Installer/` changes with the source change.
4. On each platform, install, launch, open a document by association, and
   install a second time over the first — before tagging.
5. Commit, push `main`, then tag and push the tag:

   ```bash
   git tag v1.2.3 && git push origin v1.2.3
   ```

6. Confirm all expected assets are attached to the release; fix a bad
   release by re-pushing the tag or cutting a new version, never by editing
   files in place.

## Scope assumptions

- The application handles one document per launch; multi-file selection at
  open time is out of scope, so the file-open handlers keep a single
  pending path.
- Local testing may use ad-hoc signing; public distribution requires the
  platform's real signing/notarization story, which is configured through
  the packaging scripts but not automated by this repository.
- Per-platform toolchain pins (for example, the older Qt on Windows CI) are
  intentional workarounds, not oversights. Document the upstream issue and
  the condition for lifting the pin.
