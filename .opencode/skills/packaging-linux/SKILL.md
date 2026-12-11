---
name: Packaging - Linux
description: Stage and verify the Linux offline installer for MarkdownEditor - ldd/patchelf runtime bundling into a self-contained tree with qt.conf/RPATH, the launcher-wrapper preflight, and the Qt Installer Framework .run wrapper. Use when packaging, debugging, or releasing the Linux installer, or when the packaged app fails to start with platform-plugin errors.
---

# Packaging - Linux

Offline installer built with Qt Installer Framework 4.x (scripts
prefer 4.11, `binarycreator`) around a hand-assembled, self-contained
tree (there is no `linuxdeployqt` in Qt 6 for this). Two steps, always
in order, from the repo root: **deploy** (stage the tree) then
**make-installer** (wrap it). Sources: `README.md` ("Packaging &
Installation > Linux"), `docs/packaging.md` (staging table,
troubleshooting, compatibility notes), `docs/packagingGeneral.md`,
`Installer/Linux/linuxdeploy.sh`, `Installer/Linux/make-installer.sh`,
`Installer/Linux/markdowneditor.sh`, `markdowneditor.desktop`,
`config/*`, `packages/.../meta/*`. Build environment first: skill
`build-environment-linux`.

> Naming trap: README says the flow produces
> `MarkdownEditor-<version>-installer.run`; the script actually
> produces `MarkdownEditor-<version>-offline.run`. Trust the script.

## Commands

```bash
./Installer/Linux/linuxdeploy.sh   # Qt auto-located by tools/find_env.py; QT_DIR=... only to override
./Installer/Linux/make-installer.sh
chmod +x Installer/Linux/MarkdownEditor-<version>-offline.run
./Installer/Linux/MarkdownEditor-<version>-offline.run
```

Run on **Ubuntu 24.04 x86_64** (oldest supported). `linuxdeploy.sh`
dies on non-Linux and on any arch but x86_64. Prerequisites beyond a
normal build: `patchelf` (`sudo apt install patchelf`), plus the full
XCB/Wayland runtime library list in the `build-environment-linux`
skill. Overrides: `QT_DIR` (else `qmake6 -query`, else well-known
`~/Qt/6.11.1/gcc_64`, `/usr/lib/qt6`, `/usr/lib/x86_64-linux-gnu/qt6`),
`MARKDOWNEDITOR_PRESET` (default `release`), and in make-installer
`IFW_BIN`, `IFW_VERSION` (default 4.11), `MARKDOWNEDITOR_VERSION`.

## Cross-platform rules that apply here too

- **One version source.** `CMakeLists.txt` `project(VERSION)`
  (currently 1.0.6) is the only manual edit. `make-installer.sh`
  runs `cmake -P Installer/sync-versions.cmake` (hard-fail on
  error), rewriting `<Version>` in all six metadata files and
  `<ReleaseDate>` only on change; CI enforces no drift with
  `git diff --exit-code -- Installer`. Asset filename version comes
  from `MARKDOWNEDITOR_VERSION`, falling back to `CMakeLists.txt`.
- **Shared wizard files:** `config/style.qss` /
  `config/controlscript.qs` are identical per-platform copies
  (canonical: `Installer/Windows/config/`), wired via
  `config/config.xml`. The control script's maintenance-tool path
  differs per platform (`maintenancetool` here) and it branches
  internally - do not fork it.
- **Tag-driven release:** push `v*` -> `release.yml` Linux job
  (ubuntu-24.04, Qt 6.11.1 `linux_gcc_64`, IFW via
  `aqt install-tool linux desktop tools_ifw`) attaches the `.run`
  to the GitHub Release. Bump + CHANGELOG + commit synced metadata
  + tag. CI artifacts (90-day retention) are not distribution.
- **Bundle the runtime, not the OS** (below). Verify with `ldd` -
  including the plugins, whose missing deps look like "app won't
  start".

## Step 1 - `linuxdeploy.sh` (stage)

`set -Eeuo pipefail`. Stages into
`Installer/Linux/packages/com.mdeditor.markdowneditor/data/`
(gitignored, wiped each run):

1. Build `$MARKDOWNEDITOR_PRESET` (default `release`, target
   `markdowneditor`).
2. Stage the binary as `markdowneditor.bin` (`strip --strip-unneeded`
   if available) and the committed launcher wrapper
   `markdowneditor.sh` as `markdowneditor`. The wrapper keeps the
   `markdowneditor` name so `.desktop` files and user habits are
   unaffected; it preflights system SONAMEs (below) then `exec`s
   the real binary - the check is advisory and never blocks launch.
3. Bundle shared libraries by `ldd` closure - first the binary, then
   repeated passes over staged `lib/` until closed, then a pass over
   every staged plugin, then one more closure pass. Only these are
   bundled: `libQt6*.so*`, `libicu*.so*`, `libKF6*.so*`,
   `libhunspell*.so*` (from the Qt kit, or fallback dirs
   `build/prefix/lib[/x86_64-linux-gnu]`). Hard checks: `libQt6Core`,
   `libQt6Gui`, `libQt6Widgets`, and plugin-needed `libQt6XcbQpa`,
   `libQt6WaylandClient`, `libQt6OpenGL`, `libQt6Network`,
   `libQt6Svg` must all have been captured.
4. Copy Qt plugins (skipping `*.debug` and kiosk backends
   eglfs/linuxfb/vnc/vkkhrdisplay/minimalegl, plus `libqtiff`,
   `libqmng`, `libqpdf`): `platforms` (**only** `libqxcb.so`,
   `libqwayland.so`, `libqminimal.so`, `libqoffscreen.so`),
   `platformthemes`, `xcbglintegrations`,
   `wayland-graphics-integration-client`, `wayland-shell-integration`,
   `wayland-decoration-client`, `imageformats`, `iconengines`,
   `styles`, `networkinformation`, `tls`, `printsupport`, `generic`,
   `platforminputcontexts`. `libqxcb.so` presence is asserted.
5. Relocatability: write `qt.conf` (`Prefix=.`, `Libraries=lib`,
   `Plugins=plugins`) and `patchelf` RPATHs -
   `$ORIGIN/lib` on the binary, `$ORIGIN` on staged libs,
   `$ORIGIN/../../lib` on plugins. No `LD_LIBRARY_PATH` needed.
6. Stage `markdowneditor.png` + `markdowneditor.desktop` (reference
   copies) and optional Sonnet pieces: dictionaries from
   `build/prefix/bin/data/hunspell/` if present (else system
   `/usr/share/hunspell`, package `hunspell-en-us`), client plugins
   from `build/prefix/lib[/<triplet>]/plugins/kf6/sonnet/` or, if the
   binary links Sonnet, `/usr/lib/x86_64-linux-gnu/qt6/plugins/kf6/sonnet/`.
   Absence = spell check disabled at runtime, not a packaging failure.
7. Self-containment audit: with `LD_LIBRARY_PATH=<staged>/lib`,
   every bundled Qt/ICU/KF6/hunspell SONAME of the binary **and
   every staged plugin** must resolve; the binary must not resolve
   into the repo build tree. System libraries (`/lib`, `/usr/lib`:
   xcb, fontconfig, Mesa/GL, libssl…) are deliberately **not**
   bundled - Ubuntu 24.04 provides them; bundling them risks symbol
   conflicts with Mesa/libc.
8. glibc baseline measurement: max `GLIBC_*` across binary + libs
   via `objdump -T`, compared to 2.39 (Ubuntu 24.04). Newer =
   loud warning to build on 24.04 itself.

## Launcher wrapper (`markdowneditor.sh`)

Before exec, checks the install tree is complete (binary, `qt.conf`,
`libqxcb.so`, `libQt6XcbQpa/WaylandClient/OpenGL/Network/Svg`) and
preflights the system SONAMEs the xcb/Wayland plugins need
(`libxcb-cursor.so.0`, `libxkbcommon*`, `libwayland-*`, `libEGL/GL`,
fontconfig, freetype, dbus, glib…) via `ldconfig -p`. Missing ones
print the exact `sudo apt install ...` line (same package list as
`release.yml`) instead of Qt's cryptic platform-plugin error, then
tries to start anyway.

## Step 2 - `make-installer.sh` (wrap)

- Requires staged `markdowneditor.bin`, launcher,
  `plugins/platforms/libqxcb.so`, `qt.conf`, `markdowneditor.png`.
- Runs the version sync; `ldd` audit: no `not found`, no repo
  `build/`/`out/` paths in the binary's deps.
- **Smoke test:** launches the staged launcher with
  `QT_QPA_PLATFORM=offscreen` under `timeout 10s` and fails if
  output matches Qt platform-plugin / shared-library load errors
  (the app has no `--help`; still-running = Qt initialised fine).
  Skipped with a warning if `timeout` is absent.
- Finds `binarycreator`: `IFW_BIN` -> `PATH` -> sibling
  `Tools/QtInstallerFramework` of `$QT_DIR` / `~/Qt/Tools/...`
  (prefer `IFW_VERSION`, default 4.11).
- `binarycreator --offline-only [--template installerbase]
  MarkdownEditor-<version>-offline.run`, then `chmod +x`.

`config/config.xml`: `TargetDir=@HomeDir@/MarkdownEditor` (no sudo
needed; `--root /opt/MarkdownEditor` for system-wide - see script
output), shared `style.qss`/`controlscript.qs`.
`meta/installscript.qs` (branched on `kernelType === "linux"`, since
`productType` is the distro id here): `chmod +x` on launcher and
binary (the bit can be lost in the archive), and
`CreateDesktopEntry` writing
`~/.local/share/applications/markdowneditor.desktop` with
`Exec=@TargetDir@/markdowneditor %F`,
`Icon=@TargetDir@/markdowneditor.png`,
`MimeType=text/markdown;text/x-markdown;text/plain;`,
`Categories=Office;TextEditor;`. All transactional - uninstall
removes the entry with the files. Note the desktop entry points at
the **installed** PNG, so no hicolor/`gtk-update-icon-cache` step is
needed; the committed `markdowneditor.desktop` in `Installer/Linux/`
(with `X-AppImage-Version=1.0.0`) is a reference copy and is also
what CMake `install()` ships to `share/applications`.

## Troubleshooting (packaged app won't start)

`qt.qpa.plugin: Could not load the Qt platform plugin "xcb" ...
xcb-cursor0 ... is needed` (or `"wayland"`) = a *system* library is
missing on the target (intentionally not bundled), not a packaging
bug - install the apt list (wrapper prints it). Confirm on any
machine (empty output = good):

```bash
ldd ~/MarkdownEditor/plugins/platforms/libqxcb.so | grep "not found"
ldd ~/MarkdownEditor/markdowneditor.bin | grep "not found"
```

"Incomplete installation" from the wrapper = partial copy / failed
install - reinstall, and rerun `linuxdeploy.sh` if it persists.
`GLIBC_x.y not found` at launch = binary built on too-new Ubuntu;
rebuild on 24.04.

## Verify before tagging

1. Clean Ubuntu 24.04 VM (no Qt): install (default `~/MarkdownEditor`
   and `--root /opt/...`), launch via launcher + desktop entry.
2. Open a `.md` via file manager (cold and warm start).
3. Install a second time over the first (purge prompt path), then
   uninstall - desktop entry and files gone.
4. Run the `ldd ... | grep "not found"` checks above on the target.
5. Confirm the glibc-baseline line from `linuxdeploy.sh` is <= 2.39.

## Not covered in the repo / known gaps

- **No distro packages** (.deb/.rpm), **no AppImage/Flatpak**
  manifests, despite CMake `install()` rules shaped for distro
  packagers and an `X-AppImage-Version` key in the desktop file.
  Only the IFW `.run` is produced/tested.
- x86_64 only - no aarch64 Linux build/packaging path.
- No `desktop-file-validate`, `lintian`, or metainfo/AppStream file;
  no scalable icon set (single 256x256 PNG; CMake installs it as
  `hicolor/256x256/apps/markdowneditor.png`).
- No checksums/signature for the `.run`, no auto-update feed
  (`--offline-only`), no documented per-user vs system-wide
  (`--root`) install policy beyond the script's closing messages.
- README's `-installer.run` output name disagrees with the script's
  `-offline.run` (see Naming trap above).
- No Linux Sonnet-from-source scripts (Windows `deps-*.bat` only);
  system hunspell dictionary (`hunspell-en-us`) is a user-side
  dependency when no dictionaries are staged.
- `--no-translations`-equivalent decisions are undocumented for
  Linux staging (plugin/lib closure is what's documented); no
  translation files are explicitly staged by `linuxdeploy.sh`.
