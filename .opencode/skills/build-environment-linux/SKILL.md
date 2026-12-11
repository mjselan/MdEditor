---
name: Build Environment - Linux
description: Set up and verify the Linux (GCC/Clang + Qt 6 + Ninja) build environment for MarkdownEditor, then configure, build, test, and run it with the CMake presets. Use for Linux build setup, QT_DIR problems, missing XCB/Wayland libraries, or a first Linux compile.
---

# Build Environment - Linux

MarkdownEditor, Qt 6 Widgets / C++20 / CMake presets. Repo root is the
directory containing `CMakeLists.txt` and `CMakePresets.json`; run every
command below from there. Source of truth: `README.md`
("Dependencies", "Building from Source > Linux"), `CMakeLists.txt`,
`CMakePresets.json`, `.github/workflows/ci.yml` /
`release.yml` (full package lists), `Installer/Linux/linuxdeploy.sh`.

## Baseline you are building for

- **Ubuntu 24.04+ (glibc 2.39), x86_64.** Packaging enforces x86_64 and
  `linuxdeploy.sh` measures the staged tree's max `GLIBC_*` symbol
  requirement against 2.39. Rule: **build on the oldest Ubuntu you ship
  to** - a binary built on a newer release needs a newer glibc and will
  not start on 24.04 (the kernel version is irrelevant).
- Wayland and X11 sessions are both expected to work (bundled
  `qxcb`/`qwayland` plugins when packaging).

## Prerequisites

| Tool | Required |
|---|---|
| C++20 compiler | GCC 13+ or Clang 16+ |
| CMake | 3.21+ |
| Ninja | recommended (presets hard-code the Ninja generator) |
| Qt | 6.5+ (`Core Gui Widgets PrintSupport`); tested with 6.11.1, kit `gcc_64` (CI action name is now `linux_gcc_64` - the on-disk folder is still `.../6.11.1/gcc_64`) |

Verify:

```bash
gcc --version        # or clang++ --version
cmake --version
ninja --version
qmake6 -query QT_INSTALL_PREFIX   # if Qt is on PATH
```

## Locate Qt without hard-coding `QT_DIR`

Don't bake `$HOME/Qt/6.11.1/gcc_64` into commands or scripts.
`tools/find_env.py` (stdlib-only) probes, in order: `--qt-dir`/
`$QT_DIR`/`$Qt6_DIR`/`$CMAKE_PREFIX_PATH`/`qmake6` on `PATH`
(`qmake -query QT_INSTALL_PREFIX`), then well-known roots globbed
version-agnostically (`~/Qt/<version>/<kit>`, `/opt/Qt`,
`/usr/local/Qt`, distro layouts under `/usr`). Every candidate is
validated (qmake and/or `Qt6Config.cmake` present, version >= the
`CMakeLists.txt` minimum - parsed, not hard-coded - and kit/ABI
scored for this host: `gcc_64` fits x86_64, an `arm64` kit fits
aarch64); explicit env/`PATH` hits outrank globs, newest wins
within a source. It also finds CMake, Ninja, and
`binarycreator`. The packaging scripts
(`Installer/Linux/linuxdeploy.sh`, `macdeploy.sh`) call it
automatically with the old fixed paths demoted to last-resort
fallbacks. Manual use:

```bash
python3 tools/find_env.py            # summary (--json for tooling)
python3 tools/find_env.py --check    # exit 2 unless Qt+CMake+Ninja found
eval "$(python3 tools/find_env.py --shell)"   # export QT_DIR etc. in this shell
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

## Install dependencies

Minimal documented path (Ubuntu/Debian, builds and runs against the
distro Qt):

```bash
sudo apt update
sudo apt install qt6-base-dev cmake ninja-build
```

Full runtime library set - needed before packaging, and when running
against a standalone Qt (the bundled platform plugins need these
system libraries; Qt does not bundle them). This is the exact list
from `.github/workflows/release.yml`:

```bash
sudo apt install patchelf \
  libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
  libxcb-randr0 libxcb-render0 libxcb-render-util0 libxcb-shape0 \
  libxcb-shm0 libxcb-sync1 libxcb-util1 libxcb-xfixes0 libxcb-xkb1 \
  libx11-6 libx11-xcb1 libxkbcommon0 libxkbcommon-x11-0 \
  libwayland-client0 libwayland-cursor0 libwayland-egl1 \
  libegl1 libgl1 libopengl0 libdrm2 \
  libfontconfig1 libfreetype6 libglib2.0-0t libdbus-1-3
```

Notes:

- `patchelf` is only required by `Installer/Linux/linuxdeploy.sh`,
  not for a plain build.
- The `libxcb-cursor0` family matters: Qt >= 6.5 prints
  `Could not load the Qt platform plugin "xcb" ... xcb-cursor0 ... is
  needed` when it is missing. `Installer/Linux/markdowneditor.sh`
  (the packaged launcher) preflights exactly these SONAMEs and prints
  the `apt install` fix.
- No Sonnet build is required: without KF6 Sonnet the build succeeds
  and spell check is disabled (CI exercises this path). See below.

## Configure, build, test, run

Presets (`CMakePresets.json`): generator Ninja,
`binaryDir = build/<preset>`, `CMAKE_PREFIX_PATH = $env{QT_DIR}`,
`CMAKE_BUILD_TYPE = $env{BUILD_TYPE}`. `debug` sets
`BUILD_TESTING=ON`; `release` sets it `OFF`.

With distro Qt (`qt6-base-dev`):

```bash
cmake --preset debug
cmake --build --preset debug
ctest --preset debug
./build/debug/markdowneditor
```

With a standalone Qt installation (e.g. online installer):

```bash
QT_DIR=~/Qt/6.11.1/gcc_64 cmake --preset debug
cmake --build --preset debug
ctest --preset debug
./build/debug/markdowneditor
```

Notes / gotchas:

- `QT_DIR` must point at the kit root (contains `lib/cmake/Qt6`).
  `linuxdeploy.sh`/`macdeploy.sh` fall back to
  `qmake6 -query QT_INSTALL_PREFIX` when `QT_DIR` is unset; CMake
  itself finds Qt via `CMAKE_PREFIX_PATH=$env{QT_DIR}` from the
  preset, or via `Qt6_DIR` (which `jurplel/install-qt-action` sets
  in CI). If configure says "Qt6 not found", check all three in the
  same shell.
- `test_core` forces `QT_QPA_PLATFORM=offscreen`, so `ctest` passes
  headless / on servers without a display. Running the GUI needs a
  display (X11/Wayland) or `QT_QPA_PLATFORM=offscreen`.
- Non-MSVC builds use `-Wall -Wextra -Wpedantic`; C++20, extensions
  off. Do not invoke `moc`/`uic`/`rcc` manually -
  `qt_standard_project_setup()` enables AUTOMOC/AUTOUIC/AUTORCC.
- There is no Linux equivalent of Windows' `devcmd.bat` wrapper or
  of the icon-generator targets: the Linux icon is the committed
  `Installer/Linux/markdowneditor.png`, installed by CMake's
  `install()` rules to `share/icons/hicolor/256x256/apps` together
  with `markdowneditor.desktop`. Nothing is generated at build time.
- CI runs on `ubuntu-24.04` specifically because it is the oldest
  supported release and guards the glibc baseline
  (`.github/workflows/ci.yml`).

## Optional Sonnet stack (spell check)

`CMakeLists.txt` searches, in order, a local prefix
(`build/prefix/lib/cmake/KF6Sonnet`, or the multi-arch
`build/prefix/lib/x86_64-linux-gnu/cmake/KF6Sonnet`), then a system
KF6 Sonnet. Control with `MARKDOWNEDITOR_SPELLCHECK=AUTO|ON|OFF`
(default `AUTO`; `ON` fails configure if Sonnet is missing).
Dictionaries at runtime: staged `data/hunspell/*` if present, else
system `/usr/share/hunspell` (package `hunspell-en-us`).

There are **no Linux build scripts for Sonnet in this repo** - the
Windows `tools/windows/deps-*.bat` flow has no `.sh` counterpart;
`CMakeLists.txt` only mentions "the matching native cmake
invocations on Linux". Use a system KF6 Sonnet package, or build
ECM + hunspell + Sonnet yourself into `build/prefix` with the same
layout, or leave spell check disabled.

## Troubleshooting

- `qt.qpa.plugin: Could not load the Qt platform plugin "xcb"` (or
  `"wayland"`) - a system library the platform plugin needs is
  missing on this machine; install the full `apt` list above.
  Confirm what is unresolved:
  `ldd build/debug/markdowneditor | grep "not found"` and
  `ldd <QtKit>/plugins/platforms/libqxcb.so | grep "not found"`.
- Configure cannot find Ninja - `sudo apt install ninja-build`, or
  point `PATH` at Qt's bundled `Tools/Ninja`.
- Links against the wrong Qt - ensure `QT_DIR` is exported for the
  configure step and delete `build/<preset>/CMakeCache.txt` after
  changing it (or use a fresh build dir).
- Binary built here fails on an older Ubuntu with a `GLIBC_x.y not
  found` error - rebuild on Ubuntu 24.04 (see Baseline above).

## Not covered in the repo

- No bootstrap/devcontainer/Docker/VM recipe - the Linux equivalent
  of Windows' `devcmd.bat` does not exist; the apt lines above are
  assembled from README + `release.yml`, not from a script.
- No aarch64/ARM64 Linux build or packaging (packaging is x86_64-only
  by an explicit `uname -m` check in `linuxdeploy.sh`).
- No distro packaging (.deb/.rpm/AppImage/Flatpak manifests) - only
  CMake `install()` rules that distro packagers could use; see the
  packaging-linux skill.
- No documented Clang-specific, sanitizer (ASan/UBSan), ccache, or
  headless-VNC/Xvfb run setup; no minimum kernel documented
  (glibc is the real constraint).
- Fedora/RHEL/Arch package names are not given - only Ubuntu/Debian.
