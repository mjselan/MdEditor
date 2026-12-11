# Agent skills: build environment & packaging

Project skills live in [`.opencode/skills/`](../.opencode/skills/)
(OpenCode project scope) - one `SKILL.md` per skill, discovered by
directory name. They are distilled from the repo (`README.md`,
`CMakeLists.txt`, `CMakePresets.json`, `docs/packaging.md`,
`docs/packagingGeneral.md`, `docs/qtenv.md`, `Installer/**`,
`tools/windows/**`, `.github/workflows/**`) at `project(VERSION)`
1.0.6; re-check those sources if they drift.

| Skill ID | File | Use when |
|---|---|---|
| `build-environment-windows` | `.opencode/skills/build-environment-windows/SKILL.md` | Windows MSVC + Qt + Ninja setup, `devcmd.bat`, `QT_DIR`/`VS_DIR` |
| `build-environment-linux` | `.opencode/skills/build-environment-linux/SKILL.md` | Linux GCC/Clang + Qt + Ninja setup, glibc 2.39 baseline, XCB/Wayland system libs |
| `build-environment-macos` | `.opencode/skills/build-environment-macos/SKILL.md` | macOS Xcode/Homebrew setup, `.app` bundle, `macos-universal` preset |
| `packaging-windows` | `.opencode/skills/packaging-windows/SKILL.md` | `windeploy.bat` + `make-installer.bat`, `-offline.exe`, CRT/Sonnet staging, silent install |
| `packaging-linux` | `.opencode/skills/packaging-linux/SKILL.md` | `linuxdeploy.sh` + `make-installer.sh`, ldd/patchelf bundling, `-offline.run`, launcher preflight |
| `packaging-macos` | `.opencode/skills/packaging-macos/SKILL.md` | `macdeploy.sh` + `make-installer.sh`, native vs IFW DMG, `Info.plist` types, signing hooks |

Tool discovery without hard-coded version paths is centralised in
[`tools/find_env.py`](../tools/find_env.py): it probes explicit env
(`QT_DIR`/`Qt6_DIR`/`CMAKE_PREFIX_PATH`), `qmake` on `PATH`, then
well-known roots globbed version-agnostically, validates each Qt
kit (presence of qmake/`Qt6Config.cmake`, version >= the minimum
parsed from `CMakeLists.txt`, host ABI fit), and likewise finds
CMake, Ninja, and `binarycreator`. `python3 tools/find_env.py
[--check|--json|--shell]`; unit tests in
`tests/test_find_env.py`. Its `--write-cmake` mode writes
`build/dev-env.cmake`: a CMake-style file listing all suitable kits
best-first with only the selected block uncommented — re-pick a kit
by moving the `#` comments. The top-level `CMakeLists.txt` includes
it before `find_package(Qt6)` (generated/gitignored, absent in CI),
which is also why `cmake -C build/dev-env.cmake --preset …` alone
would not work (the preset's `CMAKE_PREFIX_PATH=$env{QT_DIR}`
overrides a `-C` file, verified empirically).
`tools/windows/devcmd.bat`,
`Installer/Linux/linuxdeploy.sh`, and
`Installer/MacOS/macdeploy.sh` call it automatically, with their
historical fixed defaults demoted to last-resort fallbacks.

Each skill stands alone (prerequisites, env-var table, commands,
staging/wrapping steps, troubleshooting, per-platform gaps). Shared
rules - single version source in `CMakeLists.txt` synced by
`Installer/sync-versions.cmake`, tag-driven `v*` releases, shared
`style.qss`/`controlscript.qs`, deploy-then-wrap split, bundle-the-
runtime-not-the-OS - are restated briefly in each packaging skill;
the full rationale stays in
[`packagingGeneral.md`](packagingGeneral.md) and the staging
manifests in [`packaging.md`](packaging.md).

## Suggested topics not covered

Not in the repo today, and therefore only flagged (not documented as
fact) in the skills above. Ordered roughly by value:

### Packaging

1. **Code signing & notarization automation.** macOS scripts accept
   `CODESIGN_IDENTITY` / `IFW_SIGN_IDENTITY` and
   `docs/packaging.md` says public distribution needs a Developer
   ID signature + notarization, but no workflow, secrets handling,
   `notarytool`/`stapler` steps, or Gatekeeper testing exist.
   Windows has no Authenticode signing at all. Largest gap: an
   unsigned macOS DMG is Gatekeeper-blocked for downloaders.
2. **Alternative Linux formats:** .deb/.rpm specs, AppImage and
   Flatpak manifests. CMake `install()` rules are shaped "for distro
   packagers, Flatpak, AppImage" and the desktop file carries
   `X-AppImage-Version=1.0.0`, but no manifest exists. Also missing:
   `desktop-file-validate` / `lintian` / AppStream metainfo, and a
   full hicolor icon set (only one 256x256 PNG).
3. **Other store/package channels:** MSIX or Microsoft Store,
   Apple `.pkg` / Mac App Store, Homebrew cask - none mentioned.
4. **Release integrity & updates:** SHA-256 checksum files for
   assets, build provenance/SBOM, an IFW update feed / auto-update
   channel (installers are `--offline-only`), downgrade policy.
5. **Third-party license bundle** in the installer (Qt LGPL,
   Sonnet, Hunspell, ICU notices) - only the app's GPL-3.0 text is
   presented today.
6. **Automated install/upgrade/uninstall tests.** Docs require
   manual "install twice over itself, open by association cold and
   warm" checks per platform; nothing is scripted (Windows staging
   has no smoke launch, unlike Linux's offscreen `timeout` test and
   macOS's `otool`/`codesign`/`plutil` pre-checks). Record per-format
   what was actually verified, per `packagingGeneral.md`'s own rule.

### Build environment

7. **Reproducible toolchain pins.** No lockfile/devcontainer/VM
   image; local defaults (Qt 6.11.1) differ from CI pins (Windows
   Qt 6.10.3, due to the aqtinstall issue), and compiler/CMake/Ninja
   versions are ranges or machine paths (`docs/qtenv.md`).
   `tools/find_env.py` now solves *discovery* (finding whichever
   installed tools satisfy the minimums), but pinning *which*
   versions a release was built with (and a per-platform bootstrap
   script beyond Windows' `devcmd.bat`) remains open.
8. **Sonnet from source on Linux/macOS.** Windows has
   `deps-ecm.bat` + `hunspell-cl.bat` + `deps-sonnet.bat` +
   `deps-dicts.bat`; Linux/macOS have no scripts (CMake only
   comments "matching native cmake invocations"). macOS spell-check
   packaging layout is likewise undocumented beyond "use a matching
   native stack or disable".
9. **Architecture & OS matrix gaps:** Linux aarch64 and Windows
   ARM64 are unsupported (Linux packaging hard-fails non-x86_64);
   no minimum Windows version; no minimum macOS for non-universal
   builds (universal preset pins 13.0); non-Ubuntu distro package
   names absent.
10. **Developer-experience setup:** IDE/debugger configuration (Qt
    Creator, VS Code, CLion, Visual Studio), sanitizers
    (ASan/UBSan), ccache/sccache, `clang-format`/`clang-tidy`,
    WSL2-on-Windows builds, headless GUI run/capture (Xvfb) beyond
    `ctest`'s offscreen mode.
11. **`aqtinstall` as a documented local Qt installer** for all
    three OSes (today it appears only in CI snippets, and only for
    the IFW tool on Windows/Linux).

### Doc inconsistencies found while extracting (fix in source docs)

- `docs/qtenv.md` is stale: wrong Qt module list
  (`Network, Concurrent` vs `Core Gui Widgets PrintSupport` + `Test`),
  hardcoded VS 2026/CMake paths, manual non-preset commands.
- README output names disagree with scripts: Linux
  `-installer.run` vs actual `-offline.run`; macOS
  `-installer.dmg` vs actual `-<version>.dmg` (native) /
  `-offline.dmg` (IFW). The skills above follow the scripts.
- `docs/packaging.md` is accurate on outputs; if README and
  `docs/packaging.md` ever disagree, `docs/packaging.md` + the
  scripts win.
