---
name: Build Environment - Windows
description: Set up and verify the Windows (MSVC + Qt 6 + Ninja) build environment for MarkdownEditor, then configure, build, test, and run it with the CMake presets. Use for Windows build setup, devcmd.bat, QT_DIR/VS_DIR problems, or a first Windows compile.
---

# Build Environment - Windows

MarkdownEditor, Qt 6 Widgets / C++20 / CMake presets. Repo root is the
directory containing `CMakeLists.txt` and `CMakePresets.json`; run every
command below from there unless stated otherwise. Source of truth in the
repo: `README.md` ("Building from Source > Windows (MSVC)"),
`tools/windows/devcmd.bat`, `CMakeLists.txt`, `CMakePresets.json`,
`docs/qtenv.md` (partly stale - see Gaps).

## Prerequisites

| Tool | Required | Repo default / note |
|---|---|---|
| C++ compiler | Visual Studio 2026 (v18) **or** VS 2022 (v17), MSVC, x64 tools (`Microsoft.VisualStudio.Component.VC.Tools.x86.x64`) | `devcmd.bat` auto-detects; newest VS 18, then 2022, editions, then 2022 BuildTools |
| CMake | 3.21+ | Qt-bundled `Tools\CMake_64\bin` is used as fallback |
| Ninja | recommended (presets hard-code the Ninja generator) | Qt-bundled `Tools\Ninja` is used as fallback |
| Qt | 6.5+ (`find_package(Qt6 6.5 ... Core Gui Widgets PrintSupport)`); tested with 6.11 | Local default kit: `C:\Qt\6.11.1\msvc2022_64` |
| Git | optional, only for the Sonnet-from-source scripts | |

CI caveat: GitHub Actions pins Qt **6.10.3** (`win64_msvc2022_64`) on
Windows, not 6.11.1, because aqtinstall <= 3.3.0 cannot read Qt 6.11's
per-arch-split Windows repo (no flat `Updates.xml`;
miurahr/aqtinstall#1007). The app itself only needs 6.5+. Do not
"fix" the CI pin without checking that upstream issue.
Local builds with 6.11.1 are the documented default.

Optional: KF6 Sonnet spell check (see "Optional Sonnet stack" below).
Its absence is fine - the build succeeds with spell check disabled.

### Locate Qt without hard-coding `QT_DIR`

`tools/find_env.py` (stdlib-only) probes instead of baking in a
version path: `--qt-dir`/`$QT_DIR`/`$Qt6_DIR`/`$CMAKE_PREFIX_PATH`/
`qmake` on `PATH` first, then well-known roots globbed
version-agnostically (`C:\Qt\<version>\<kit>`, `%LOCALAPPDATA%\Qt`,
`~/Qt`), validating each kit (qmake/Qt6Config present, Qt >= the
`CMakeLists.txt` minimum, MSVC kit preferred over MinGW) and also
finding CMake, Ninja, and `binarycreator`. `devcmd.bat` calls it
automatically (see below); the hard-coded
`C:\Qt\6.11.1\msvc2022_64` default is now only a last resort.
Manual use:

```bat
python tools\find_env.py                 :: summary
python tools\find_env.py --check         :: exit 2 unless Qt+CMake+Ninja found
python tools\find_env.py --qt-dir        :: just the prefix, e.g. for $(...) use
python tools\find_env.py --shell bat > %TEMP%\mdeditor-env.bat && call %TEMP%\mdeditor-env.bat
```

(`Invoke-Expression (python tools\find_env.py --shell powershell)`
is the PowerShell equivalent; unit tests: `python tests\test_find_env.py`.)

Persistent alternative - a generated CMake-style file the user edits:

```bat
python tools\find_env.py --write-cmake   :: writes build\dev-env.cmake
cmake --preset debug                     :: no QT_DIR needed afterwards
```

`build\dev-env.cmake` lists every suitable kit best-first with only
the selected block uncommented (`set(QT_DIR ... CACHE ... FORCE)` +
`set(CMAKE_PREFIX_PATH ...)`); to switch kits, comment the selected
pair and uncomment another, then reconfigure. The top-level
`CMakeLists.txt` includes it (only when `PROJECT_IS_TOP_LEVEL`,
before `find_package(Qt6)`), so its normal-variable
`CMAKE_PREFIX_PATH` wins over the preset's
`CMAKE_PREFIX_PATH=$env{QT_DIR}` - which is also why plain
`cmake -C build\dev-env.cmake --preset ...` does **not** work (the
preset would override the `-C` file with the empty env value; this
was verified empirically). The file is generated and gitignored;
delete it to opt out, regenerate it after installing/removing Qt.
It only affects CMake configure - packaging scripts still use
env/probing (`$IFW_BIN`/`binarycreator` are informational comments
in it).

## Recommended: `tools\windows\devcmd.bat`

`devcmd.bat` wraps any command in a correctly initialised MSVC + Qt +
Ninja environment and propagates the command's exit code:

```bat
tools\windows\devcmd.bat cmake --preset debug
tools\windows\devcmd.bat cmake --build --preset debug
tools\windows\devcmd.bat ctest --preset debug
```

What it does, in order:

1. `QT_DIR` - if unset, located by `tools/find_env.py` (probes
   env/PATH/well-known roots, validated, version-agnostic); the
   historical default `C:\Qt\6.11.1\msvc2022_64` applies only if
   that probe and `python` itself are unavailable.
2. `VS_DIR` - if unset, found via `vswhere.exe -latest -requires
   Microsoft.VisualStudio.Component.VC.Tools.x86.x64`, else the newest
   well-known VS 18 / 2022 install. Errors out if `vcvarsall.bat` is
   not under it.
3. Calls `%VS_DIR%\VC\Auxiliary\Build\vcvarsall.bat %VC_ARCH%`
   (`VC_ARCH`, default `x64`).
4. Verifies `%QT_DIR%\bin\qmake6.exe` exists; fails with a
   "set QT_DIR" message otherwise. This is the usual first failure on
   a fresh machine.
5. Prepends `%QT_DIR%\bin` to `PATH`; prepends the Ninja dir
   (`NINJA_DIR`, default `<QT_DIR>\..\..\Tools\Ninja`, else
   `C:\Qt\Tools\Ninja`) if found.
6. If `cmake` is still not on `PATH`, prepends Qt's bundled
   `Tools\CMake_64\bin`; errors if neither works.
7. `call %*` - runs your command.

Environment overrides (all optional): `QT_DIR`, `VS_DIR`, `VC_ARCH`,
`NINJA_DIR`.

## Manual equivalent (Developer Command Prompt / PowerShell)

```bat
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set QT_DIR=C:\Qt\6.11.1\msvc2022_64
set PATH=C:\Qt\Tools\Ninja;%PATH%
```

(`docs/qtenv.md` shows the VS 2026 path
`...\Microsoft Visual Studio\18\Community\...` with `vcvarsall.bat x64`;
same idea, different edition - adapt the path to your install.)

Verify the environment before configuring:

```bat
where cl
cmake --version
ninja --version
"%QT_DIR%\bin\qmake6.exe" -query QT_INSTALL_PREFIX
```

## Configure, build, test, run

Presets (`CMakePresets.json`): generator Ninja,
`binaryDir = build/<preset>`, `CMAKE_PREFIX_PATH = $env{QT_DIR}`,
`CMAKE_BUILD_TYPE = $env{BUILD_TYPE}`. `debug` sets
`BUILD_TESTING=ON`; `release` sets it `OFF`.

```bat
cmake --preset debug
cmake --build --preset debug
ctest --preset debug
build\debug\markdowneditor.exe
```

Notes:

- Run each step inside `devcmd.bat`, or open one `devcmd.bat` shell
  session - the MSVC environment does not persist between separate
  non-wrapped `cmd` invocations.
- `test_core` forces `QT_QPA_PLATFORM=offscreen` itself. On Windows CI
  `QT_QPA_FONTDIR=C:/Windows/Fonts` is also set, because offscreen has
  no fontconfig and geometry tests are meaningless with degenerate
  font metrics; copy that if font/geometry tests fail locally offscreen.
- MSVC builds use `/W4 /utf-8` (set in `CMakeLists.txt`); C++20,
  extensions off. Do not invoke `moc`/`uic`/`rcc` manually -
  `qt_standard_project_setup()` enables AUTOMOC/AUTOUIC/AUTORCC.
- The Windows icon is generated at configure/build time:
  `tool_makeico` (QtGui only, console subsystem so it can print usage)
  renders `resources/app.ico` from `src/appicons.cpp`, embedded via
  `resources/app.rc`. This is why a first build compiles a tiny extra
  executable; it is not a packaging step. `resources/app.ico` is
  gitignored - regenerate, do not commit it.
- Target is `WIN32` (`qt_add_executable(markdowneditor WIN32 ...)`),
  so the built exe has no console window.

## Optional Sonnet stack (spell check)

Only needed for spell checking; skip it for a normal build. Order
(all via `devcmd.bat`, all install into `build\prefix`, sources under
`build\deps-src\`):

```bat
tools\windows\devcmd.bat tools\windows\deps-ecm.bat        rem ECM v6.9.0 (ECM_TAG override)
tools\windows\devcmd.bat tools\windows\hunspell-cl.bat     rem static hunspell v1.7.2 (HUNSPELL_TAG)
tools\windows\devcmd.bat tools\windows\deps-sonnet.bat     rem Sonnet v6.9.0 (SONNET_TAG)
tools\windows\deps-dicts.bat                               rem en_US dictionaries via curl, no compiler needed
```

`CMakeLists.txt` auto-searches `build\prefix\lib\cmake\KF6Sonnet`
first. Control detection with the cache variable
`MARKDOWNEDITOR_SPELLCHECK=AUTO|ON|OFF` (default `AUTO`; `ON` makes a
missing Sonnet a configure error - what packagers want; `OFF` skips
detection). With Sonnet found, the app and `test_core` get the runtime
DLL copy step (`KF6SonnetCore/Ui.dll` next to the exe,
`sonnet_hunspell.dll` under `kf6\sonnet\`).

## Troubleshooting

- `ERROR: Qt kit not found under ...` - set `QT_DIR` to your actual
  MSVC kit root (the folder containing `bin\qmake6.exe`).
- `ERROR: no Visual Studio installation ...` - install the
  "Desktop development with C++" workload, or set `VS_DIR`.
- `CMAKE_PREFIX_PATH` empty / Qt not found at configure - `QT_DIR`
  must be set in the same shell that runs `cmake --preset ...`;
  the preset reads `$env{QT_DIR}`.
- CMake picks the wrong generator / Ninja missing - the preset
  requires Ninja on `PATH`; `devcmd.bat` adds Qt's bundled Ninja.
- Restart the terminal after installing VS/Qt/Ninja so `PATH` updates.

### Qt Creator: stale MSVC toolset after a Visual Studio update

Symptom (Build step, kit e.g. "Desktop Qt 6.11.1 MSVC2022 64bit"):

    -- The CXX compiler identification is unknown
    CMake Error at CMakeLists.txt:3 (project):
      The CMAKE_CXX_COMPILER:
        ...\VC\Tools\MSVC\<old-version>\bin\HostX64\x64\cl.exe
        is not a full path to an existing compiler tool.
      To use the JOM generator with Visual C++, cmake must be run from a
      shell that can use the compiler cl from the command line...

Cause: a VS update replaced the MSVC toolset (e.g. 14.51.x removed,
14.52.x installed), but Qt Creator's toolchain registry
(`%APPDATA%\QtProject\qtcreator\toolchains.xml`) and the kit still
point at the deleted `cl.exe`, and the Qt Creator build directory's
`CMakeCache.txt` froze that dead path as `CMAKE_CXX_COMPILER`.
Command-line preset builds are unaffected (`devcmd.bat` finds VS
fresh via `vswhere`/`vcvarsall` every time). Fix:

1. Preferences > Kits > Compilers (C++): **Auto-detect** (or Add) so
   the currently installed MSVC toolset is registered; delete stale
   compiler entries for toolsets that no longer exist.
2. Preferences > Kits > Kits: select the Desktop kit and set its
   C++ compiler to the current MSVC entry. Optionally also switch
   the kit's CMake generator from the Qt Creator default
   `NMake Makefiles JOM` to **Ninja** (the generator this repo's
   presets use; Qt ships it under `Tools\Ninja` and VS bundles one).
3. Delete the Qt Creator build directory
   (`build\Desktop_Qt_*_Release`) — a cached dead compiler path
   survives kit fixes, so reconfiguring in place keeps failing.
4. Run CMake again (Projects > Build > Run CMake, or press the
   hammer). New cache should show
   `CMAKE_CXX_COMPILER:FILEPATH=...\<current toolset>\...\cl.exe`
   and that file must exist on disk.

If Qt Creator still misbehaves, build from the command line instead
(`tools\windows\devcmd.bat cmake --preset debug` etc. — see above) and
open the preset build in Qt Creator, rather than fighting the IDE's
kit autodetection.

## Not covered in the repo

- `docs/qtenv.md` is stale: it lists Qt modules `Network, Concurrent`
  (actual: `Core Gui Widgets PrintSupport`, plus `Test` for tests,
  plus optional Sonnet), a VS 2026-only path, CMake 3.30.5 from
  `C:\Qt\Tools\CMake_64`, and manual `-S . -B build -G Ninja` commands
  instead of presets. Prefer this skill / `devcmd.bat` header.
- No pinned local toolchain versions beyond defaults above (no
  lockfile); CI pins differ (Qt 6.10.3). No `vcpkg`/`conan`.
- No WSL2 build path, no ARM64 Windows build, no debugger or
  sanitizer/ASan configuration, no Qt Creator / VS Code /
  Visual Studio IDE setup documented.
- No minimum Windows version documented anywhere in the repo.
- Installing Qt locally via `aqtinstall` is only scripted in CI
  (for the Installer Framework tool), not documented as a local
  setup path.
