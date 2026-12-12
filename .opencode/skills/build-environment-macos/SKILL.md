---
name: Build Environment - macOS
description: Set up and verify the macOS (Apple Clang/Xcode + Qt 6 + Ninja) build environment for MarkdownEditor, then configure, build, test, and run the .app bundle with the CMake presets, including the universal Intel+Apple Silicon preset. Use for macOS build setup, QT_DIR/Homebrew problems, or a first Mac compile.
---

# Build Environment - macOS

MarkdownEditor, Qt 6 Widgets / C++20 / CMake presets. Repo root is the
directory containing `CMakeLists.txt` and `CMakePresets.json`; run every
command below from there. Source of truth: `README.md`
("Building from Source > macOS"), `CMakeLists.txt`
(`APPLE` bundle block), `CMakePresets.json` (`macos-universal`),
`.github/workflows/ci.yml` (macOS job), `Installer/MacOS/macdeploy.sh`
(tool discovery).

## Prerequisites

| Tool | Required |
|---|---|
| Compiler | Apple Clang 15+ / Xcode 15+ |
| CMake | 3.21+ |
| Ninja | recommended (presets hard-code the Ninja generator) |
| Qt | 6.5+ (`Core Gui Widgets PrintSupport`); tested with 6.11.1, kit `clang_64` |

Verify:

```bash
xcodebuild -version   # or clang++ --version
cmake --version
ninja --version
qmake6 -query QT_INSTALL_PREFIX   # if Qt is on PATH
```

Homebrew path (documented in README):

```bash
brew install qt cmake ninja
```

Or use a standalone Qt installation (online installer, kit
`6.11.1/macos`). No Sonnet build is required: without a matching
native KF6 Sonnet the build succeeds with spell check disabled.

## Locate Qt without hard-coding `QT_DIR`

Don't bake a versioned kit path (or even `$(brew --prefix qt)`)
into commands/scripts. `tools/find_env.py` (stdlib-only) probes,
in order: `--qt-dir`/`$QT_DIR`/`$Qt6_DIR`/`$CMAKE_PREFIX_PATH`/
`qmake6` on `PATH`, then well-known roots globbed
version-agnostically (`~/Qt/<version>/<kit>`,
`/Applications/Qt/<version>/<kit>`), `brew --prefix qt`, and
Homebrew prefixes (`/opt/homebrew/opt/qt`, `/usr/local/opt/qt`).
Every candidate is validated (qmake and/or `Qt6Config.cmake`
present, version >= the `CMakeLists.txt` minimum - parsed, not
hard-coded); explicit env/`PATH` hits outrank globs. It also
finds CMake, Ninja, and `binarycreator`.
`Installer/MacOS/macdeploy.sh` calls it automatically (after its
`qmake` probe, before the Homebrew fallback). Manual use:

```bash
python3 tools/find_env.py            # summary (--json for tooling)
python3 tools/find_env.py --check    # exit 2 unless Qt+CMake+Ninja found
eval "$(python3 tools/find_env.py --shell)"
QT_DIR=$(python3 tools/find_env.py --qt-dir) cmake --preset debug
```

Unit tests (fake kits, no Qt needed): `python3 tests/test_find_env.py`.

Persistent alternative - a generated CMake-style file the user edits:

```bash
python3 tools/find_env.py --write-cmake   # writes build/dev-env.cmake
cmake --preset debug                      # no QT_DIR needed afterwards
```

It lists every suitable kit best-first with only the selected
block uncommented (`set(QT_DIR ... CACHE ... FORCE)` +
`set(CMAKE_PREFIX_PATH ...)`); to switch kits, comment the
selected pair and uncomment another, then reconfigure. The
top-level `CMakeLists.txt` includes it (only when
`PROJECT_IS_TOP_LEVEL`, before `find_package(Qt6)`), so its
normal-variable `CMAKE_PREFIX_PATH` wins over the preset's
`CMAKE_PREFIX_PATH=$env{QT_DIR}` - which is also why plain
`cmake -C build/dev-env.cmake --preset ...` does **not** work
(the preset would override the `-C` file with the empty env
value; verified empirically). Generated and gitignored; delete
to opt out, regenerate after installing/removing Qt. CMake
configure only - packaging scripts still use env/probing.

## Configure, build, test, run

Presets (`CMakePresets.json`): generator Ninja,
`binaryDir = build/<preset>`, `CMAKE_PREFIX_PATH = $env{QT_DIR}`,
`CMAKE_BUILD_TYPE = $env{BUILD_TYPE}`. `debug` sets
`BUILD_TESTING=ON`; `release` sets it `OFF`.

```bash
QT_DIR="$(brew --prefix qt)" cmake --preset debug
cmake --build --preset debug
ctest --preset debug
./build/debug/MarkdownEditor.app/Contents/MacOS/MarkdownEditor
```

With a standalone Qt kit, set `QT_DIR` to that kit instead of the
Homebrew prefix. Notes:

- **The build product is a real app bundle, not a bare executable.**
  `CMakeLists.txt` sets `MACOSX_BUNDLE TRUE`,
  `OUTPUT_NAME "MarkdownEditor"`, bundle id
  `com.mdeditor.markdowneditor`. `macdeployqt` and the Installer
  Framework expect `Contents/MacOS/...` layout and reject/won't
  launch a bare binary correctly. Never strip the bundle properties.
- Run the app from inside the bundle as above; opening the `.app`
  with `open build/debug/MarkdownEditor.app` also works.
- `test_core` forces `QT_QPA_PLATFORM=offscreen`, so `ctest` passes
  headless. CI macOS job runs on `macos-15` (arm64; the `macos-14`
  images were retired 2026-11-02) with Qt 6.11.1
  (`clang_64`) installed via `jurplel/install-qt-action`, then exports
  `QT_DIR` from `qmake6 -query QT_INSTALL_PREFIX`.
- Non-MSVC builds use `-Wall -Wextra -Wpedantic`; C++20, extensions
  off. Do not invoke `moc`/`uic`/`rcc` manually -
  `qt_standard_project_setup()` enables AUTOMOC/AUTOUIC/AUTORCC.
- The bundle icon is generated at build time: `tool_makeicns`
  (QtGui only, run with `QT_QPA_PLATFORM=offscreen`) renders
  `resources/MarkdownEditor.icns` from `src/appicons.cpp`, placed in
  the bundle's `Resources`. `resources/*.icns` is gitignored -
  regenerate, do not commit it. Setting only
  `QApplication::windowIcon()` is not sufficient for Finder/Dock.
- The build-tree app keeps Qt's normal runtime search path so it
  runs un-deployed; only the staged copy in packaging gets its
  paths rewritten to bundled frameworks (packaging-macos skill).

## Universal (Intel + Apple Silicon) build

Preset `macos-universal`: Release, `BUILD_TESTING=OFF`,
`CMAKE_OSX_ARCHITECTURES=arm64;x86_64`,
`CMAKE_OSX_DEPLOYMENT_TARGET=13.0`.

```bash
QT_DIR=/path/to/Qt/6.11.1/macos cmake --preset macos-universal
cmake --build --preset macos-universal
./build/macos-universal/MarkdownEditor.app/Contents/MacOS/MarkdownEditor
```

Constraints from `docs/packaging.md`:

- The Qt 6.11 kit used must itself contain both architectures.
- A host-only (`release`) build follows the host arch; an x86_64-only
  build needs Rosetta 2 on Apple Silicon.
- macOS 13.0 is the deployment floor for this preset. For another
  preset, set `CMAKE_OSX_DEPLOYMENT_TARGET` to the oldest macOS you
  intend to support.

## Tool discovery (how the scripts find things)

`Installer/MacOS/macdeploy.sh` (packaging) resolves, in order:
Qt - `$QT_DIR`, else `qmake6`/`qmake -query QT_INSTALL_PREFIX`, else
`brew --prefix qt`; CMake - `PATH`, else Qt's bundled
`Tools/CMake/CMake.app/.../cmake`; Ninja - `PATH`, else Qt's bundled
`Tools/Ninja`. For a plain build you only need to get
`CMAKE_PREFIX_PATH=$env{QT_DIR}` right (the preset does that);
if configure cannot find Qt, check `QT_DIR` in the same shell and
clear `build/<preset>/CMakeCache.txt` after changing it.

## Optional Sonnet stack (spell check)

The Windows `build\prefix` Sonnet layout is **not** reused on macOS.
Use a matching native Sonnet stack if you have one, or leave spell
check disabled (`MARKDOWNEDITOR_SPELLCHECK=AUTO|ON|OFF`, default
`AUTO`; `ON` fails configure if KF6 Sonnet is not found). There are
no macOS Sonnet build scripts in this repo. Bundled dictionaries, when
Sonnet is present, live under the app's `data/hunspell/` layout on
Windows; macOS dictionary/plugin layout is validated by
`macdeploy.sh`, not by copy steps in CMake.

## Troubleshooting

- Configure: "Qt6 not found" - `QT_DIR` unset/wrong in this shell, or
  stale `CMakeCache.txt`. Re-export and reconfigure.
- Build produces no `.app` - you are not on Apple CMake settings;
  the bundle properties are under `if(APPLE)` in `CMakeLists.txt`.
  Check you configured the preset, not a hand-rolled `-B build`
  without the bundle target properties taking effect.
- App launches but cannot find Qt when moved - that is the expected
  build-tree behaviour; run it in place, or deploy it (packaging
  skill) so frameworks are bundled.
- Universal build links the wrong arch - confirm the Qt kit is
  universal; a single-arch kit cannot produce a universal app.

## Not covered in the repo

- `xcode-select --install` / Xcode licence acceptance is not spelled
  out (standard macOS prerequisite; CI runners come pre-provisioned).
- No minimum macOS version for non-universal builds (only the
  universal preset pins 13.0), and no documented Intel-only or
  Apple-Silicon-only standalone preset.
- No macOS Sonnet-from-source instructions at all (see above), no
  Homebrew formula/cask for the app itself, no Mac App Store path.
- No code-signing identity setup for development builds (ad-hoc
  signing from `macdeployqt` is what the packaging scripts assume;
  Developer ID + notarization for public distribution is mentioned
  in `docs/packaging.md` but not automated - see packaging-macos).
- No `aqtinstall` local-install instructions for macOS (CI uses
  `jurplel/install-qt-action`); README covers Homebrew and implies
  the online installer.
