# Changelog

All notable changes to Markdown Editor are documented here. The format is
loosely based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.1.0] - 2026-12-12

### Added
- Built-in help: **Help > Markdown Editor Help...** (`F1`) opens a concise
  guide to getting started, Markdown writing, shortcuts, find & replace,
  view options, autosave, and export/print.

### Changed
- Copyright holder is now shown as Martin Selan in the About dialog, the
  installer metadata (Publisher/Copyright), and the license notices.

## [1.0.6] - 2026-10-13

### Added
- Installer overwrite protection: the wizard detects an existing
  installation in the target folder, asks before overwriting, and purges
  it on approval (all three installers; a shared stylesheet also fixes
  dark-theme wizard text).
- File associations for `.md` / `.markdown` (double-click, "Open With"):
  registered at install on Windows, via the desktop entry on Linux, and
  via bundle document types routed to `QEvent::FileOpen` on macOS.

## [1.0.5] - 2026-10-12

### Changed
- Installer `config.xml` / `package.xml` versions and release dates now
  sync automatically from `CMakeLists.txt`
  (`Installer/sync-versions.cmake`, enforced in CI). No application
  changes.

## [1.0.4] - 2026-10-12

### Added
- Math-aware preview rendering for `$...$` and `$$...$$` formulas: LaTeX
  snippets (Greek letters, common operators, `\frac`, `\sqrt`,
  sub/superscripts) are converted to Unicode/HTML before Markdown parsing.
  Currency (`$10 to $20`) and code spans are left untouched.

### Fixed
- Editor underscores inside math (`$h_{FE}$`) no longer trigger italics,
  and LaTeX commands are excluded from spell checking.
- Preview no longer jumps back to the top on re-render while scrolled;
  the scroll position is preserved across renders.

## [1.0.3] - 2026-09-24

### Fixed
- `replaceAll` left its edit block open, merging later edits into one undo
  step; the block now lives on a dedicated cursor.
- Restoring a recovery snapshot no longer counts as saved: the document is
  marked modified so closing prompts instead of discarding.
- Autosave snapshots only while unsaved, into per-process files.
- Editor font shortcuts (`Ctrl++`/`Ctrl+-`) persist via the live font.
- Spell Check toggle rehighlights immediately; misspelled words get a
  context menu (suggestions, ignore, add to dictionary).
- Gutter colors follow the syntax scheme; current-line tint recomputed on
  palette changes; Light/Dark palettes no longer depend on the OS palette.
- `Ctrl+I` on `**bold**` adds italic instead of stripping to `*bold*`.
- Headings keep trailing `#` without preceding whitespace (`## C#`).
- Undo/Redo actions enable only when the stack allows.
- CRLF files round-trip as CRLF; invalid UTF-8 warns on open.
- HTML export is atomic with write checks.
- Preview/editor scroll sync moves both viewports (reentry guard instead
  of signal blocking); link clicks can no longer blank the preview.
- Single-undo list continuation (empty item exits the list, no marker
  duplication at line start, numpad Enter); transforms reselect;
  cursor toggles its enclosing fenced block; URL drops open as files;
  image paste prefers clipboard text.
- Toolbar icon label fonts fit their boxes; icons use the platform UI
  font; icon cache cleared on quit; monospace falls back to the system
  fixed font.

## [1.0.2] - 2026-09-24

### Fixed
- Correct `pip` flag (`--break-system-packages`) for installing
  `aqtinstall` on Ubuntu 24.04, unblocking the Linux release job
  (the `v1.0.1` release run failed on that step).

## [1.0.1] - 2026-09-24

### Added
- `Help → About` dialog showing the application version (from
  `project(VERSION)`) and license.
- CMake `install()` rules for the binary, `.desktop` file, and icon
  (`cmake --install`, distro/Flatpak friendly).
- `MARKDOWNEDITOR_SPELLCHECK` option (`AUTO`/`ON`/`OFF`); `ON` fails the
  configure step when Sonnet is missing instead of silently disabling.
- Ubuntu CI workflow (configure, build, test).
- Windows CI job (MSVC build, tests, offline installer artifact).
- Release workflow: pushing a `v*` tag builds the Windows, Linux, and
  macOS installers and attaches them to the GitHub Release.
- `MARKDOWNEDITOR_VERSION` override for the installer filenames.
- `MARKDOWNEDITOR_SKIP_BUILD` hatch for `windeploy.bat`.
- Windows helper scripts (`tools/windows/`) for the MSVC environment and
  the Sonnet/prefix provisioning, so the documented Windows build works
  from a fresh clone.

### Changed
- Core sources now build once into a `mdeditor_core` static library shared
  by the app and the test suite (was: every file compiled twice).
- Sonnet detection searches an optional local prefix via
  `CMAKE_PREFIX_PATH` ordering instead of a `PATHS`/`NO_DEFAULT_PATH`
  special case.
- Recovery snapshots are written atomically (`QSaveFile`); preview links
  are whitelisted to `http`/`https`/`mailto`.
- README packaging internals moved to `docs/packaging.md`.

### Fixed
- Test suite runs headless (`QT_QPA_PLATFORM=offscreen`), fixing CI and
  server runs without a display.
- Windows installer scripts no longer assume fixed `C:\Qt` paths: Visual
  Studio redist, `windeployqt`, and `binarycreator` are auto-detected with
  `QT_DIR` / `VC_REDIST_ROOT` / `IFW_BIN` overrides.
- Fixed a `cmd.exe` parse error (`. was unexpected`) from a `")."` echo
  inside a `windeploy.bat` block; CI invokes the scripts with `call`.

## [1.0.0] - 2026-09-23

Initial public release.

### Added
- Split-view Markdown editor with live preview, syntax highlighting,
  formatting commands, outline panel, find & replace, themes, HTML/PDF
  export, autosave/recovery, image paste, and optional Sonnet spell check.
- Offline installers via Qt Installer Framework 4.11 for Windows, macOS
  (DMG), and Ubuntu 24.04+ (`.run`), all presenting the GPL-3.0 license.
- Qt unit-test suite (`ctest --preset debug`).
