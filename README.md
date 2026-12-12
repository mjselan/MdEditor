# Markdown Editor

A lightweight, offline Markdown editor with live preview, built with Qt 6 Widgets and CMake (C++20). Type Markdown on the left, see it rendered on the right. Runs natively on Windows, macOS, and Linux, follows your system light/dark theme, and exports to HTML and PDF. No account, telemetry, or network connection required.

Licensed under [GPL-3.0-or-later](LICENSE.md).

**Download:** Pre-built installers for Windows, macOS, and Linux are published on the [Releases](https://github.com/mjselan/MdEditor/releases) page. Every platform can also be built and packaged from source using the instructions below.

![Markdown Editor](Screenshot.png)

> **For developers:** Built with Qt 6 Widgets and CMake (C++20). Build instructions for each platform, packaging scripts, and project layout are documented below.

---

## Features

* **Split View with Live Preview:** Raw Markdown editor on the left with live-rendered preview on the right. Rendering is throttled to 250 ms (at most one render per interval, anchored to the first keystroke in a burst) so typing stays responsive on 10,000+ line documents.
* **Syntax Highlighting:** Headings, bold, italic, strikethrough, inline code, fenced code blocks (tracked with block states), blockquotes, lists, and links. Block-based incremental re-highlighting ensures fast performance.
* **Formatting Commands & Shortcuts:**
  * **Text:** Bold (`Ctrl+B`), Italic (`Ctrl+I`), Strikethrough (`Ctrl+Shift+K`)
  * **Headings:** Heading 1–3 (`Ctrl+1` .. `Ctrl+3`), Normal text (`Ctrl+0`)
  * **Elements:** Link (`Ctrl+K`), Inline Code (`Ctrl+Shift+C`), Fenced Code Block (`Ctrl+Shift+B`), Blockquote (`Ctrl+Shift+Q`)
  * **Lists:** Bulleted List (`Ctrl+Shift+U`), Numbered List (`Ctrl+Shift+N`)
* **Editor Conveniences:** Line-number gutter, current-line highlight, automatic list continuation on Enter, and multi-line Tab / Shift-Tab indent and unindent of list and quote blocks.
* **GFM & Math Preview:** Qt's built-in CommonMark + GFM engine renders tables, task lists, strikethrough, and fenced code. Inline (`$...$`) and display (`$$...$$`) LaTeX math formulas are converted to clean Unicode with sub/superscripts. Synchronized vertical scrolling connects the editor and preview.
* **File Management & Associations:**
  * Standard New, Open, Save, Save As, and Recent Files menu.
  * Drag-and-drop `.md` file opening.
  * Native file associations: double-clicking or selecting "Open with..." opens `.md` and `.markdown` files directly in the editor across Windows, macOS, and Linux.
  * Unsaved-changes indicator (`*` in title bar) with safety confirmation before closing or opening another file.
* **Crash Recovery & Autosave:** Saves a recovery snapshot every 30 seconds for modified documents under `QStandardPaths::AppLocalDataLocation` (one per process). Prompts to restore unsaved work on launch after a crash; clean exit removes the snapshot.
* **Find & Replace:** Search bar (`Ctrl+F`) and replace bar (`Ctrl+H`) with real-time match counting, case-sensitive matching, and document wrap-around.
* **Status Bar:** Live word, character, and line counts computed via a single-pass non-allocating scanner.
* **Themes & UI Styling:** Follows system Light/Dark appearance automatically, with manual overrides in the View menu (persisted via `QSettings`).
* **Painted Vector Icons:** Toolbars and brand mark icons are rendered directly in code (`src/appicons.*`) across multiple DPI buckets—no asset files or icon font dependencies required. Icons automatically adapt their accent colors when switching between light and dark themes.
* **Export & Print:** One-click export to HTML and PDF, plus system printing using a light-mode safe stylesheet so dark-mode sessions produce crisp black-on-white output.
* **Outline Panel (`Ctrl+Shift+O`):** Collapsible sidebar listing document headings with click-to-jump navigation and active heading tracking as you scroll.
* **Image Paste:** Pasting an image from the clipboard automatically creates an `assets/` subfolder adjacent to the saved document, writes the PNG, and inserts the relative Markdown image tag (`![image](assets/pasted-....png)`).
* **Optional Spell Check:** Enabled automatically when KDE Frameworks 6 Sonnet is found at configure time. Highlights misspelled words with a theme-aware squiggle, provides suggestions and personal dictionary actions via right-click, and ignores version numbers and hashes.
* **Built-in Help & About:** The Help menu (or `F1`) opens a concise in-app guide covering getting started, shortcuts, autosave, and export; About shows the actual version and copyright holder.

> **Renderer note:** The preview uses Qt's built-in Markdown support; fenced code blocks are rendered as plain code blocks (no per-language token coloring). If GitHub-faithful rendering with JS syntax highlighting is ever needed, a `QWebEngineView` variant with a bundled renderer in a Qt resource can be introduced.

---

## Dependencies

### Core Requirements

* **C++20 compiler:**
  * Windows: Visual Studio 2026 (v18) or Visual Studio 2022 (v17)
  * Linux: GCC 13+ or Clang 16+
  * macOS: Apple Clang 15+ / Xcode 15+
* **CMake:** 3.21 or newer
* **Build system:** Ninja (recommended) or platform make
* **Qt 6.5+** (tested with Qt 6.11):
  * `Qt6::Core`, `Qt6::Gui`, `Qt6::Widgets`, `Qt6::PrintSupport`
  * `Qt6::Test` (for unit tests)

### Optional Dependencies

* **KF6Sonnet (KDE Frameworks 6):** Enables spell checking (`SonnetCore` + `SonnetUi`). If absent, the build succeeds with spell checking cleanly disabled.
  * **Dictionaries:** Sonnet uses system Hunspell dictionaries on Linux (`/usr/share/hunspell`), or bundled dictionaries staged under `bin/data/hunspell/` on Windows and macOS.
* **Qt Installer Framework 4.x:** Required only for generating offline installers (`binarycreator`).

---

## Building from Source

This project uses standard `CMakePresets.json` presets (`debug` and `release`).

### Recommended first step (all platforms): locate Qt automatically

Instead of hard-coding a machine-specific `QT_DIR` (e.g. `~/Qt/<version>/<kit>`), let the repo find your installed Qt/CMake/Ninja for you, once per machine:

    python tools/find_env.py --write-cmake
    # use `python3` instead of `python` on Linux/macOS

    cmake --preset debug

`--write-cmake` probes explicit env (`QT_DIR`, `Qt6_DIR`, `CMAKE_PREFIX_PATH`), `qmake` on `PATH`, then well-known install roots globbed version-agnostically; each candidate kit is validated (qmake/`Qt6Config.cmake` present, version at least the minimum in `CMakeLists.txt`, suitable ABI for your compiler/OS). It writes **`build/dev-env.cmake`**, a CMake-style file listing every suitable kit best-first with only the selected block uncommented (`set(QT_DIR ...)` + `set(CMAKE_PREFIX_PATH ...)`). The top-level `CMakeLists.txt` includes that file before `find_package(Qt6)`, so no environment variable is needed afterwards; on Windows `tools\windows\devcmd.bat` runs the same locator automatically. To use a different kit, comment out the selected block in `build/dev-env.cmake`, uncomment another one, and reconfigure. The file is generated and gitignored — do not commit it; delete it to opt out, and re-run `--write-cmake` after installing or removing a Qt version.

One-off alternatives (no file written): `python tools/find_env.py --check` (verify Qt+CMake+Ninja are findable), `--json`, `--verbose` (list rejected candidates), `--shell` (`eval "$(python3 tools/find_env.py --shell)"`, or the `.bat`/PowerShell forms on Windows), `--qt-dir` (print just the prefix, e.g. `QT_DIR=$(python3 tools/find_env.py --qt-dir) cmake --preset debug`), and `--root <dir>` to search an extra install root. An explicitly set `QT_DIR` always outranks probing.

### Linux

    # Ubuntu / Debian dependencies
    sudo apt install qt6-base-dev cmake ninja-build

    # Build and run
    cmake --preset debug
    cmake --build --preset debug
    ctest --preset debug
    ./build/debug/markdowneditor

    # Using a standalone Qt installation: prefer generating
    # build/dev-env.cmake (see "Recommended first step" above),
    # or override explicitly for one configure:
    QT_DIR=/path/to/Qt/<version>/<kit> cmake --preset debug
    cmake --build --preset debug

### Windows (MSVC)

From an elevated or Developer Command Prompt / PowerShell:

    :: Initialize Visual Studio environment
    call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"

    :: Set Qt 6 and Ninja paths (or generate build\dev-env.cmake
    :: with `python tools\find_env.py --write-cmake` and skip QT_DIR;
    :: devcmd.bat below does the locating for you)
    set QT_DIR=C:\path\to\Qt\<version>\msvc2022_64
    set PATH=C:\Qt\Tools\Ninja;%PATH%

    :: Configure, build, and test
    cmake --preset debug
    cmake --build --preset debug
    ctest --preset debug
    build\debug\markdowneditor.exe

> **Tip:** You can also run `tools\windows\devcmd.bat` from the repository root. It automatically locates your Visual Studio installation via `vswhere.exe` and configures the environment.

### macOS

    # Homebrew dependencies
    brew install qt cmake ninja

    # Configure, build, and test
    QT_DIR="$(brew --prefix qt)" cmake --preset debug
    cmake --build --preset debug
    ctest --preset debug
    ./build/debug/MarkdownEditor.app/Contents/MacOS/MarkdownEditor

### Release build (all platforms)

The `release` presets build with optimizations (`CMAKE_BUILD_TYPE=Release`) and disable unit tests (`BUILD_TESTING=OFF`), so `ctest` is not needed. Output goes to `build/release/`. Use the same Qt setup as above (`build/dev-env.cmake` or `QT_DIR`).

    # Linux
    cmake --preset release
    cmake --build --preset release
    ./build/release/markdowneditor

    # Windows (MSVC, from the Developer Command Prompt)
    cmake --preset release
    cmake --build --preset release
    build\release\markdowneditor.exe

    # macOS
    QT_DIR="$(brew --prefix qt)" cmake --preset release
    cmake --build --preset release
    ./build/release/MarkdownEditor.app/Contents/MacOS/MarkdownEditor

For a universal macOS binary (Intel + Apple Silicon), use the `macos-universal` preset instead; it targets macOS 13.0 and is the preset consumed by `Installer/MacOS/macdeploy.sh`:

    cmake --preset macos-universal
    cmake --build --preset macos-universal

To package a release build, see [Packaging & Installation](#packaging--installation) below.

---

## Build & Packaging Skills

Step-by-step build-environment and packaging instructions per platform live as project skills under [`.opencode/skills/`](.opencode/skills/) (full index, including topics **not** yet covered: [`docs/skills.md`](docs/skills.md)). OpenCode/agents load them by ID (shown below); humans can read the same files directly.

| Platform | Build environment | Packaging |
|---|---|---|
| Windows | [`build-environment-windows`](.opencode/skills/build-environment-windows/SKILL.md) | [`packaging-windows`](.opencode/skills/packaging-windows/SKILL.md) |
| Linux | [`build-environment-linux`](.opencode/skills/build-environment-linux/SKILL.md) | [`packaging-linux`](.opencode/skills/packaging-linux/SKILL.md) |
| macOS | [`build-environment-macos`](.opencode/skills/build-environment-macos/SKILL.md) | [`packaging-macos`](.opencode/skills/packaging-macos/SKILL.md) |

---

## Packaging & Installation

Installers for each platform are built using Qt Installer Framework 4.x (plus `windeployqt` on Windows and `macdeployqt` on macOS). Version numbers are synchronized automatically from `CMakeLists.txt` via `Installer/sync-versions.cmake`.

### Windows

Run the deployment and installer packaging scripts from the repository root:

    tools\windows\devcmd.bat Installer\Windows\windeploy.bat
    tools\windows\devcmd.bat Installer\Windows\make-installer.bat

This produces `Installer\Windows\MarkdownEditor-<version>-offline.exe`.

* **GUI Installation:** Run the installer and follow the wizard. The target directory defaults to `C:\Program Files\MarkdownEditor`.
* **Existing Installations & Upgrades:** When running the installer over an existing installation in the same folder, the installer prompts to confirm the replacement and cleanly uninstalls previous binaries and registry keys before writing the update.
* **Silent / Unattended Install:**

      Installer\Windows\MarkdownEditor-<version>-offline.exe install --default-answer --confirm-command TargetDir=C:/path/to/install

* **Uninstallation:** Run `maintenancetool.exe` from the Start Menu shortcut or the installation folder, or uninstall via **Windows Settings -> Installed Apps**.

### macOS

Run the deployment and DMG packaging scripts:

    ./Installer/MacOS/macdeploy.sh
    ./Installer/MacOS/make-installer.sh

This bundles the Qt runtime into `MarkdownEditor.app` and produces `Installer/MacOS/MarkdownEditor-<version>-installer.dmg`.

* **Universal (Intel + Apple Silicon) build:**

      MARKDOWNEDITOR_PRESET=macos-universal ./Installer/MacOS/macdeploy.sh
      ./Installer/MacOS/make-installer.sh

### Linux

Run the staging script (bundles dependencies via `ldd` and `patchelf`) and build the installer:

    ./Installer/Linux/linuxdeploy.sh
    ./Installer/Linux/make-installer.sh

This produces `Installer/Linux/MarkdownEditor-<version>-offline.run`.

To install a downloaded `.run` file, run it from a terminal — double-clicking it in a file manager will not work, as no desktop app is associated with executable `.run` files:

    chmod +x MarkdownEditor-<version>-offline.run
    ./MarkdownEditor-<version>-offline.run

It installs to `~/MarkdownEditor` by default (no `sudo` needed); pass `--root /opt/MarkdownEditor` for a system-wide install or `--help` for options. Uninstall with `~/MarkdownEditor/maintenancetool`.

---

## Continuous Integration & Releases

* **CI (`.github/workflows/ci.yml`):** Automatically compiles and runs unit tests on Windows, Linux, and macOS on every push and pull request.
* **Releases (`.github/workflows/release.yml`):** Pushing a `v*` tag (e.g. `v1.1.0`) triggers automated release packaging for all three platforms and attaches the generated installers directly to the matching GitHub Release.

See `docs/packaging.md` for detailed staging manifests and distribution internals, and [`docs/skills.md`](docs/skills.md) for the build/packaging skill index.

---

## License

Licensed under [GPL-3.0-or-later](LICENSE.md).
