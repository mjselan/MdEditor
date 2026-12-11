---
name: Packaging - Windows
description: Stage and verify the Windows offline installer for MarkdownEditor with windeployqt + Qt Installer Framework (binarycreator), including the MSVC CRT, optional Sonnet stack, file associations, silent install, and upgrade-overwrite behaviour. Use when packaging, installing, upgrading, or debugging the Windows -offline.exe installer.
---

# Packaging - Windows

Offline installer built with Qt Installer Framework 4.x (scripts
prefer 4.11) + `windeployqt`. Two steps, always in order, from the
repo root: **deploy** (stage a self-contained tree) then
**make-installer** (wrap it). Sources: `README.md` ("Packaging &
Installation > Windows"), `docs/packaging.md`,
`docs/packagingGeneral.md`, `Installer/README.md`,
`Installer/Windows/windeploy.bat`, `Installer/Windows/make-installer.bat`,
`Installer/Windows/config/*`, `Installer/Windows/packages/com.mdeditor.markdowneditor/meta/*`,
`tools/windows/devcmd.bat`. Build environment first: skill
`build-environment-windows`.

## Commands

```bat
tools\windows\devcmd.bat Installer\Windows\windeploy.bat
tools\windows\devcmd.bat Installer\Windows\make-installer.bat
```

Output: `Installer\Windows\MarkdownEditor-<version>-offline.exe`,
where `<version>` is `$MARKDOWNEDITOR_VERSION` if set, else parsed
from `CMakeLists.txt` `project(VERSION ...)` (currently 1.0.6).

CI note: when run under GitHub Actions (`VSCMD_VER` set by
`ilammy/msvc-dev-cmd`) `windeploy.bat` calls `cmake` directly
instead of re-entering `devcmd.bat`. In `cmd` steps, scripts must be
invoked with `call` (`call Installer\Windows\windeploy.bat`) or
control never returns to the second script.

## Cross-platform rules that apply here too

- **One version source.** `CMakeLists.txt` `project(VERSION)` is the
  only manual edit. `make-installer.bat` runs
  `cmake -P Installer/sync-versions.cmake`, which rewrites
  `<Version>` in all six `config.xml`/`package.xml` files (3
  platforms) and re-stamps `<ReleaseDate>` (UTC today) only when the
  version actually changed - unconditional stamping would break
  CI's idempotence check (`git diff --exit-code -- Installer`).
  Commit the synced `Installer/` changes with the version bump.
- **Shared wizard files.** `config/style.qss` (dark-theme-readable
  wizard colours) and `config/controlscript.qs` (overwrite prompt,
  below) are identical copies per platform; canonical source is
  `Installer/Windows/config/`. If you edit one copy, edit all three
  and keep the sync note. Wired via `<StyleSheet>`/`<ControlScript>`
  in `config/config.xml`.
- **Component id** is `com.mdeditor.markdowneditor` on every
  platform; GPL-3.0 text (`meta/gpl-3.0.txt`) is presented in the
  wizard for acceptance.
- **Tag-driven release.** Pushing `v*` (e.g. `git tag v1.0.5`)
  builds all three installers via `.github/workflows/release.yml`
  (Windows job: `ilammy/msvc-dev-cmd`, Qt 6.10.3 - see the
  aqtinstall pin note in `build-environment-windows` - IFW via
  `aqt install-tool windows desktop tools_ifw`).
  Release procedure: bump VERSION -> `CHANGELOG.md` entry -> commit
  (including synced Installer metadata) -> tag & push. Deleting a
  GitHub Release does not delete its tag; to rebuild assets, delete
  and re-push the tag or cut a new version.

## Step 1 - `windeploy.bat` (stage)

Stages into `Installer\Windows\packages\com.mdeditor.markdowneditor\data`
(gitignored, wiped at the start of every run):

1. Configure + build the `release` preset
   (`MARKDOWNEDITOR_SKIP_BUILD=1` reuses `build\release`).
2. Copy `markdowneditor.exe`; run `windeployqt6`/`windeployqt` from
   `%QT_DIR%\bin` with `--no-translations` (UI is English-only),
   `--no-system-d3d-compiler`, `--no-opengl-sw`. It stages
   `Qt6*.dll` + platform/style/imageformat plugins + `dxil.dll`/
   `dxcompiler.dll`. Any `vc_redist.x64.exe` it drops is deleted -
   the explicit CRT below supersedes it.
3. Copy MSVC CRT DLLs (`vcruntime140.dll`, `vcruntime140_1.dll`,
   `msvcp140.dll`) from the newest `Microsoft.VC145.CRT`/`VC143.CRT`
   under the VS redist root. Discovery order: `VC_REDIST_ROOT`
   override -> `%VCToolsRedistDir%` -> `vswhere` -> well-known VS
   18/2022/BuildTools paths; version dirs compared numerically
   (14.44 beats 14.9). No `vc_redist` bootstrapper is shipped.
4. Optional Sonnet stack from `build\prefix` (only if
   `lib\plugins\kf6\sonnet\sonnet_hunspell.dll` exists; otherwise
   stages without spell check): `KF6SonnetCore.dll`/`KF6SonnetUi.dll`
   next to the exe, `sonnet_hunspell.dll` (+
   `sonnet_ispellchecker.dll` if present) under `kf6\sonnet\`,
   dictionaries under `data\hunspell\*.{dic,aff}`. This layout
   matches Sonnet's runtime search paths, so the installed app
   needs no environment variables.

Layout must stay: exe + DLLs at `data\` root, plugins in their Qt
subfolders, Sonnet plugin in `kf6\sonnet\`, dictionaries in
`data\hunspell\`. Optional pieces are staged when present and
skipped gracefully when absent; failures that would produce a
broken package abort the script.

## Step 2 - `make-installer.bat` (wrap)

- Runs the version sync (above; skipped with a warning if `cmake`
  is not on `PATH`).
- Verifies the staged `markdowneditor.exe` exists - if not, you
  skipped step 1.
- Finds `binarycreator.exe`: `IFW_BIN` override (file **or** its
  `bin` directory) -> sibling `Tools\QtInstallerFramework` of the
  Qt kit (preferring 4.11, else numerically newest) ->
  `C:\Qt\Tools\QtInstallerFramework` -> `PATH`. Default if unset:
  `C:\Qt\Tools\QtInstallerFramework\4.11\bin`.
- Runs `binarycreator --config config\config.xml --packages packages
  --offline-only <output>` and verifies the output exists.

`config/config.xml`: `TargetDir=@ApplicationsDir@/MarkdownEditor`
(default `C:\Program Files\MarkdownEditor`), `StartMenuDir`,
`AllowNonAsciiCharacters`/`AllowSpaceInPath=true`.

Environment overrides: `IFW_BIN`, `QT_DIR`, `MARKDOWNEDITOR_VERSION`,
plus `windeploy.bat`'s `QT_DIR`, `VC_REDIST_ROOT`,
`MARKDOWNEDITOR_SKIP_BUILD`.

## What the installer does at install time

`meta/installscript.qs` (`systemInfo.productType === "windows"`):

- Start Menu shortcuts: app and `maintenancetool.exe`
  ("Uninstall Markdown Editor"), icons from the exe. IFW operations
  are transactional, so uninstall removes them.
- File associations: `RegisterFileType` for `md` and `markdown`
  -> `"markdowneditor.exe" "%1"`, description "Markdown Document",
  MIME `text/markdown`, shared ProgId
  `com.mdeditor.markdowneditor.md`, icon = exe,0. Reversed
  automatically on uninstall/purge. (Non-default claim: appears in
  "Open With" without stealing the user's current default editor.)

Overwrite/upgrade (`config/controlscript.qs`, shared by all
platforms): on the target-directory page it detects an existing
install by `maintenancetool.exe` in the target dir, prompts, and on
Yes runs the old tool's `purge -c` then installs; on No it re-arms
IFW's directory-in-use protection. Testing "install twice into the
same directory" is the highest-value manual check.

## Install / uninstall / silent

```bat
:: GUI wizard (default target C:\Program Files\MarkdownEditor)
Installer\Windows\MarkdownEditor-<version>-offline.exe

:: Silent / unattended
Installer\Windows\MarkdownEditor-<version>-offline.exe install --default-answer --confirm-command TargetDir=C:/path/to/install

:: Uninstall: Start Menu entry, install dir, or Settings > Installed Apps
maintenancetool.exe
```

## Verify before tagging

1. Install on a clean machine/VM (no Qt installed) - must launch
   with no environment variables set.
2. Double-click/Open-With a `.md` and a `.markdown` file, cold start
   and while already running.
3. Install a second time over the first (same target dir) - purge
   path, no stale files/registry keys.
4. Uninstall - shortcuts, associations, and files all gone.
5. If Sonnet was staged: spell check works, no missing-DLL errors.

## Not covered in the repo / known gaps

- **No Authenticode signing** (no cert, timestamping, or CI signing
  step), no MSIX/Store packaging, no checksums file for release
  assets, no auto-update feed - `--offline-only` by design.
- No post-deploy smoke launch in `windeploy.bat` (unlike Linux's
  offscreen `timeout` test and macOS's `otool`/`codesign` checks);
  a broken staged tree is only caught by trying it.
- README/packaging docs do not document per-user vs per-machine
  install choice, downgrade behaviour, or enterprise deployment
  beyond the one silent-install line above.
- Third-party license notices for bundled Qt/Sonnet/Hunspell/ICU
  are not generated into the installer (only the app's GPL-3.0 text
  is presented).
