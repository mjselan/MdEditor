#!/usr/bin/env python3
"""Locate this repo's build tools without hard-coded Qt/tool paths.

Why: examples like ``QT_DIR=$HOME/Qt/6.11.1/gcc_64`` bake one
machine's install root and one Qt version into docs and scripts.
This locator instead *probes* the machine, in precedence order:

1. Explicit input: ``--qt-dir``, ``$QT_DIR``, ``$Qt6_DIR``, entries of
   ``$CMAKE_PREFIX_PATH``, ``qmake6``/``qmake`` on ``PATH``
   (``qmake -query QT_INSTALL_PREFIX``).
2. Well-known install roots globbed version-agnostically
   (``~/Qt/*/<kit>``, ``C:\\Qt\\*\\<kit>``, ``/opt/Qt``, Homebrew Qt,
   ``/usr/lib/qt6`` and other distro layouts, plus any ``--root``).

Every candidate is validated before it can win: it must contain a
``qmake`` and/or a ``Qt6Config.cmake``, its version (from
``qmake -query``, ``Qt6ConfigVersion.cmake``, or the directory name)
must meet the minimum parsed from the repo ``CMakeLists.txt``
(``find_package(Qt6 <min> ...)``), and its kit/s ``QMAKE_SPEC`` is
scored for this host (e.g. an MSVC kit beats a MinGW kit for the
Windows build; ``gcc_64`` kits are deprioritised on aarch64 Linux).
The same probing finds CMake, Ninja, and the Qt Installer
Framework's ``binarycreator`` (``$IFW_BIN``, ``PATH``, or the
``Tools/QtInstallerFramework`` sibling of the Qt install root).

Nothing is executed except ``qmake -query`` / ``--version`` probes
on found tools, and no file is written. Python 3.9+ stdlib only.

Usage:
    python3 tools/find_env.py                    # human summary
    python3 tools/find_env.py --json             # machine-readable
    python3 tools/find_env.py --qt-dir           # just the Qt prefix
    eval "$(python3 tools/find_env.py --shell)" # POSIX shells
    python tools\\find_env.py --shell bat > env.bat && call env.bat
    Invoke-Expression (python tools\\find_env.py --shell powershell)
    QT_DIR=$(python3 tools/find_env.py --qt-dir) cmake --preset debug
    python3 tools/find_env.py --check            # exit 2 if incomplete
    python3 tools/find_env.py --write-cmake      # build/dev-env.cmake (see below)

--write-cmake writes a CMake-style text file listing every suitable
Qt kit, best-ranked uncommented and the rest commented out; the
developer re-picks a kit by moving the comments. CMakeLists.txt
includes that file (top-level builds only, before find_package),
so no environment variable is needed afterwards. The file is
generated and gitignored; delete it to opt out.

The CMake presets already consume ``$QT_DIR``
(``CMAKE_PREFIX_PATH=$env{QT_DIR}`` in CMakePresets.json), so
exporting ``QT_DIR`` from this script is enough to configure.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

EXE = ".exe" if os.name == "nt" else ""
VERSION_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?$")
REPO_ROOT = Path(__file__).resolve().parent.parent


def parse_version(text):
    """'6.11.1' -> (6, 11, 1); '6.5' -> (6, 5, 0); None if not a version."""
    if not text:
        return None
    m = VERSION_RE.match(text.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def format_version(v):
    return ".".join(str(x) for x in v) if v else None


def repo_min_versions():
    """(qt_min, cmake_min) parsed from CMakeLists.txt, with fallbacks."""
    qt_min, cmake_min = (6, 5, 0), (3, 21, 0)
    try:
        text = (REPO_ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    except OSError:
        return qt_min, cmake_min
    m = re.search(r"find_package\(\s*Qt6\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)", text)
    if m and parse_version(m.group(1)):
        qt_min = parse_version(m.group(1))
    m = re.search(r"cmake_minimum_required\(VERSION\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)", text)
    if m and parse_version(m.group(1)):
        cmake_min = parse_version(m.group(1))
    return qt_min, cmake_min


def run_probe(argv, timeout=10):
    """Run a --version/-query probe; return stdout text or ''."""
    try:
        out = subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return (out.stdout or "") + (out.stderr or "")


def first_version_in(text):
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", text or "")
    return parse_version(m.group(1)) if m else None


def normalized_machine():
    m = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(m, m)


@dataclass
class QtCandidate:
    prefix: Path
    version: tuple | None
    source: str
    priority: int          # explicit/env/PATH sources outrank globs
    abi_score: int = 0
    qmake: Path | None = None
    spec: str = ""

    def sort_key(self):
        # Highest priority source wins; then best ABI fit; then newest.
        # Never let a newer-but-wrong-ABI kit beat an explicit QT_DIR.
        return (self.priority, self.abi_score, self.version or (0, 0, 0))

    def as_dict(self):
        return {
            "qt_dir": str(self.prefix),
            "qt_version": format_version(self.version),
            "qt_kit": self.prefix.name,
            "qmake": str(self.qmake) if self.qmake else None,
            "qmake_spec": self.spec or None,
            "source": self.source,
        }


def find_qmake(prefix):
    for name in ("qmake6", "qmake"):
        for sub in ("bin", "libexec"):
            p = prefix / sub / f"{name}{EXE}"
            if p.is_file():
                return p
    return None


def find_qt6_config(prefix):
    rels = [
        "lib/cmake/Qt6/Qt6Config.cmake",
        "lib64/cmake/Qt6/Qt6Config.cmake",
        "share/cmake/Qt6/Qt6Config.cmake",
        "lib/qt6/cmake/Qt6/Qt6Config.cmake",
    ]
    for rel in rels:
        p = prefix.joinpath(*rel.split("/"))
        if p.is_file():
            return p
    # Distro multi-arch layout: lib/<triplet>/cmake/Qt6/...
    for p in sorted(prefix.glob("lib/*/cmake/Qt6/Qt6Config.cmake")):
        return p
    return None


def config_version(config):
    if not config:
        return None
    vfile = config.with_name("Qt6ConfigVersion.cmake")
    try:
        text = vfile.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r'PACKAGE_VERSION\s+"([^"]+)"', text)
    return parse_version(m.group(1)) if m else None


def qmake_query(qmake):
    if not qmake:
        return {}
    out = run_probe([str(qmake), "-query"])
    data = {}
    for line in out.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            data[key.strip()] = value.strip()
    return data


def abi_score(kit, spec, machine, platform_name=None):
    """Score kit/spec fit for this host. Negative = likely wrong ABI."""
    kit, spec = kit.lower(), (spec or "").lower()
    plat = platform_name or sys.platform
    if plat == "darwin":
        return 3 if ("macos" in kit or "clang" in kit or "macx" in spec) else 0
    if plat == "win32":
        if "mingw" in kit or "mingw" in spec:
            return -10  # repo's Windows build is MSVC (devcmd.bat)
        return 3 if ("msvc" in kit or "msvc" in spec) else 0
    # Linux / other POSIX
    # Cross-compilation kits (Android, iOS, WebAssembly) can declare a
    # linux-g++ spec and match the host arch by name ("64"), so rank
    # them below any desktop kit.
    if kit.startswith(("android", "ios", "wasm")):
        return -10
    score = 0
    if machine == "aarch64":
        score += 3 if ("arm" in kit or "aarch64" in kit) else -10
    elif machine in ("x86_64", "i386", "i686"):
        score += -10 if ("arm" in kit or "aarch64" in kit) else (3 if "64" in kit else 0)
    if "linux-g++" in spec:
        score += 1
    return score


def prefix_from_config(config):
    """<prefix>/lib[/<triplet>]/cmake/Qt6/Qt6Config.cmake -> <prefix>."""
    parts = list(config.parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] != "cmake" or i < 1:
            continue
        # Strip [<lib|lib64>[/<triplet>]]/cmake: prefix ends before lib.
        if parts[i - 1] in ("lib", "lib64"):
            end = i - 1
        elif i >= 2 and parts[i - 2] in ("lib", "lib64"):
            end = i - 2
        else:  # e.g. share/cmake
            end = i - 1
        prefix = Path(*parts[:end]) if end > 0 else Path(parts[0])
        return prefix if str(prefix) else Path("/")
    return config.parent


def probe_qt(candidate, source, priority, min_version, tried):
    """Validate one candidate prefix; return QtCandidate or None."""
    if candidate is None:
        return None
    candidate = Path(candidate)
    # A qmake binary passed as candidate: probe its install prefix.
    if candidate.is_file() and candidate.name.startswith("qmake"):
        qmake = candidate
        candidate = candidate.parent.parent
    if not candidate.is_dir():
        tried.append(f"{candidate}: not a directory ({source})")
        return None
    qmake = find_qmake(candidate)
    query = qmake_query(qmake)
    queried_prefix = query.get("QT_INSTALL_PREFIX") or query.get("QT_HOST_PREFIX")
    prefix = Path(queried_prefix) if queried_prefix else candidate
    if queried_prefix and Path(queried_prefix) != candidate:
        # Distro layouts put qmake under <prefix>/lib/qt6/bin etc.
        qmake = qmake or find_qmake(prefix)
        query = query or qmake_query(qmake)
    config = find_qt6_config(prefix) or find_qt6_config(candidate)
    if not qmake and not config:
        tried.append(f"{candidate}: no qmake and no Qt6Config.cmake ({source})")
        return None
    if config and not queried_prefix:
        prefix = prefix_from_config(config)
        qmake = qmake or find_qmake(prefix)
    version = (
        parse_version(query.get("QT_VERSION"))
        or config_version(config)
        or parse_version(prefix.parent.name)   # ~/Qt/<ver>/<kit> layout
        or parse_version(candidate.parent.name)
    )
    if version is None:
        tried.append(f"{prefix}: version unknown ({source})")
        return None
    if version < min_version:
        tried.append(
            f"{prefix}: Qt {format_version(version)} < minimum "
            f"{format_version(min_version)} ({source})"
        )
        return None
    spec = query.get("QMAKE_SPEC", "")
    return QtCandidate(
        prefix=prefix.resolve() if prefix.exists() else prefix,
        version=version,
        source=source,
        priority=priority,
        abi_score=abi_score(prefix.name, spec, normalized_machine()),
        qmake=qmake,
        spec=spec,
    )


KIT_NAME_RE = re.compile(
    r"^(win64_|linux_|macos$|msvc\d|mingw\d|gcc_|clang_|android|ios_|wasm_)",
    re.IGNORECASE,
)


def is_plausible_kit(path):
    """Filter online-installer trees (C:\\Qt\\<ver>/<kit>) cheaply.

    Without this, ``<QtRoot>/*/*`` also probes Docs/, Examples/,
    Src/, installerResources/ component dirs (whose names merely
    *contain* 'win64_msvc2022_64'), Tools/, etc. A plausible kit
    name *starts* like a kit: msvc2022_64, gcc_64, clang_64, macos,
    win64_msvc2022_64, linux_gcc_64, ... Explicit --qt-dir/QT_DIR
    candidates bypass this filter entirely.
    """
    return bool(KIT_NAME_RE.search(path.name))


def glob_kits(root):
    if not root.is_dir():
        return []
    return [p for p in sorted(root.glob("*/*"))
            if p.is_dir() and is_plausible_kit(p)]


def well_known_candidates():
    """Version-agnostic install locations per OS (no version numbers)."""
    home = Path.home()
    out = []  # (path, source)
    if sys.platform == "win32":
        roots = [x for x in (os.environ.get("LOCALAPPDATA"),) if x]
        for root in [Path(r"C:\Qt"), Path("D:\\Qt"), home / "Qt"]:
            if root.is_dir():
                out += [(p, "glob") for p in glob_kits(root)]
        for base in roots:
            root = Path(base) / "Qt"
            if root.is_dir():
                out += [(p, "glob") for p in glob_kits(root)]
    elif sys.platform == "darwin":
        roots = [home / "Qt", Path("/Applications/Qt")]
        for root in roots:
            if root.is_dir():
                out += [(p, "glob") for p in glob_kits(root)]
        brew = shutil.which("brew")
        if brew:
            pref = run_probe([brew, "--prefix", "qt"]).strip().splitlines()
            if pref:
                out.append((Path(pref[0].strip()), "brew"))
        out += [
            (Path("/opt/homebrew/opt/qt"), "homebrew"),
            (Path("/usr/local/opt/qt"), "homebrew"),
        ]
    else:  # Linux and other POSIX
        for root in [home / "Qt", Path("/opt/Qt"), Path("/usr/local/Qt")]:
            if root.is_dir():
                out += [(p, "glob") for p in glob_kits(root)]
        out += [
            (Path("/usr/lib/qt6"), "distro"),
            (Path("/usr/lib/x86_64-linux-gnu/qt6"), "distro"),
            (Path("/usr"), "distro"),
        ]
    return out


def explicit_candidates(extra_roots):
    cands = []  # (path, source, priority)
    for root in extra_roots or []:
        root = Path(root).expanduser()
        if root.is_dir():
            cands += [(p, "--root glob", 60) for p in glob_kits(root)]
            cands.append((root, "--root", 60))
    env_qt = os.environ.get("QT_DIR")
    if env_qt:
        cands.append((Path(env_qt).expanduser(), "QT_DIR", 90))
    qt6_dir = os.environ.get("Qt6_DIR")
    if qt6_dir:
        cfg = Path(qt6_dir).expanduser() / "Qt6Config.cmake"
        cands.append((prefix_from_config(cfg) if cfg.parent.name == "Qt6" else Path(qt6_dir), "Qt6_DIR", 85))
    for entry in (os.environ.get("CMAKE_PREFIX_PATH") or "").split(os.pathsep):
        if entry.strip():
            base = Path(entry.strip()).expanduser()
            cands.append((base, "CMAKE_PREFIX_PATH", 80))
            if base.is_dir():
                cands += [(p, "CMAKE_PREFIX_PATH glob", 80)
                          for p in glob_kits(base)]
    for name in ("qmake6", "qmake"):
        q = shutil.which(name)
        if q:
            cands.append((Path(q), "PATH qmake", 70))
            break
    return cands


def find_qt(min_version, extra_roots, tried):
    seen, found = set(), []

    def consider(path, source, priority):
        probe_target = path
        # Dedupe on probe target string (before resolution) so the
        # same prefix reached two ways does not double-probe; final
        # dedupe happens on the resolved effective prefix below.
        key = os.path.normcase(str(probe_target))
        if key in seen:
            return
        seen.add(key)
        cand = probe_qt(probe_target, source, priority, min_version, tried)
        if cand:
            found.append(cand)

    # Explicit input first: the seen-set below then keeps the
    # explicit source label/priority if a well-known glob finds the
    # same prefix again.
    for path, source, priority in explicit_candidates(extra_roots):
        consider(path, source, priority)
    for path, source in well_known_candidates():
        consider(path, source, 50)

    # Resolve: several candidates (qmake path, distro dir, prefix)
    # may land on the same effective prefix - keep the best-ranked.
    best_by_prefix = {}
    for cand in found:
        key = os.path.normcase(str(cand.prefix))
        if key not in best_by_prefix or cand.sort_key() > best_by_prefix[key].sort_key():
            best_by_prefix[key] = cand
    ranked = sorted(best_by_prefix.values(), key=lambda c: c.sort_key(), reverse=True)
    return ranked


def qt_tool(qt, *names):
    if not qt:
        return None
    for name in names:
        p = qt.prefix / "bin" / f"{name}{EXE}"
        if p.is_file():
            return p
    return None


def find_tool_env(name, qt):
    """Honour $NAME (file or its bin dir), then PATH."""
    val = os.environ.get(name)
    if val:
        p = Path(val).expanduser()
        if p.is_file():
            return p
        cand = p / f"binarycreator{EXE}"
        if cand.is_file():
            return cand
    if name != "IFW_BIN":
        return None
    found = shutil.which(f"binarycreator{EXE}") or shutil.which("binarycreator")
    return Path(found) if found else None


def find_binarycreator(qt, extra_roots, preferred="4.11"):
    env = find_tool_env("IFW_BIN", qt)
    if env:
        return env
    roots = []
    if qt:
        roots += list(qt.prefix.parents)  # kit -> version dir -> Qt root
        roots.append(qt.prefix)
    roots += [Path.home() / "Qt", Path("/opt/Qt"), Path(r"C:\Qt")]
    for r in extra_roots or []:
        roots.append(Path(r).expanduser())
    found = []  # (version_tuple, is_preferred, path)
    seen = set()
    for root in roots:
        for tools_root in (root / "Tools" / "QtInstallerFramework",
                           root / "QtInstallerFramework"):
            if not tools_root.is_dir():
                continue
            for p in sorted(tools_root.glob(f"*/bin/binarycreator{EXE}")):
                key = str(p)
                if key in seen:
                    continue
                seen.add(key)
                ver = parse_version(p.parent.parent.name) or (0, 0, 0)
                found.append((ver == parse_version(preferred), ver, p))
    if not found:
        q = shutil.which("binarycreator")
        return Path(q) if q else None
    found.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return found[0][2]


def find_bundled_tool(qt, tool_names, tools_subdirs):
    """PATH first, then Qt-sibling Tools layout (CMake/Ninja)."""
    for name in tool_names:
        q = shutil.which(name)
        if q:
            return Path(q)
    if not qt:
        return None
    for name in tool_names:
        for sub in tools_subdirs:
            for ancestor in (qt.prefix, *list(qt.prefix.parents)[:3]):
                p = ancestor.joinpath(*sub, f"{name}{EXE}")
                if p.is_file():
                    return p
    return None


def tool_version(path):
    if not path:
        return None
    return first_version_in(run_probe([str(path), "--version"]))


def collect(extra_roots=(), ifw_version="4.11", qt_dir_override=None):
    qt_min, cmake_min = repo_min_versions()
    tried = []
    ranked = find_qt(qt_min, extra_roots, tried)
    qt = None
    if qt_dir_override:
        cand = probe_qt(Path(qt_dir_override).expanduser(), "--qt-dir", 100, qt_min, tried)
        qt = cand
    if not qt and ranked:
        qt = ranked[0]
    result = {
        "qt": qt.as_dict() if qt else None,
        "qt_candidates": [c.as_dict() | {"abi_score": c.abi_score} for c in ranked],
        "minimums": {"qt": format_version(qt_min), "cmake": format_version(cmake_min)},
        "tried": tried,
    }
    cmake = find_bundled_tool(
        qt, ("cmake",),
        [("Tools", "CMake", "bin"),
         ("Tools", "CMake_64", "bin"),
         ("Tools", "CMake", "CMake.app", "Contents", "bin"), ()],
    )
    ninja = find_bundled_tool(
        qt, ("ninja",),
        [("Tools", "Ninja"), ("Tools", "Ninja", "bin"), ()],
    )
    result["cmake"] = str(cmake) if cmake else None
    result["cmake_version"] = format_version(tool_version(cmake))
    result["ninja"] = str(ninja) if ninja else None
    bc = find_binarycreator(qt, extra_roots, ifw_version)
    result["binarycreator"] = str(bc) if bc else None
    result["windeployqt"] = str(qt_tool(qt, "windeployqt6", "windeployqt") or "") or None
    result["macdeployqt"] = str(qt_tool(qt, "macdeployqt6", "macdeployqt") or "") or None
    # Flat convenience keys for shell exporters/consumers.
    flat = {}
    if qt:
        flat["QT_DIR"] = str(qt.prefix)
    if bc:
        flat["IFW_BIN"] = str(bc)
    result["env"] = flat
    result["complete"] = bool(qt and cmake and ninja)
    return result


def cmake_path(p):
    """Path -> CMake string literal content (forward slashes, escaped ")."""
    return str(p).replace("\\", "/").replace('"', '\\"')


def render_cmake_env(result):
    """Render the generated, hand-editable build/dev-env.cmake.

    All validated Qt kits are listed best-first. Exactly one block
    (QT_DIR + CMAKE_PREFIX_PATH) is uncommented: the selected kit
    (explicit env/PATH outranks globs, then host ABI fit, then
    version - so 'selected' is the best *usable* kit, which on a
    machine with only a MinGW kit newer than an MSVC kit is still
    the MSVC one for this repo's Windows build). Re-picking a kit
    is moving the '#' comments; FORCE on the QT_DIR cache entry
    makes the newly uncommented line win on reconfigure.
    """
    lines = [
        "# build/dev-env.cmake - generated by tools/find_env.py; do not commit.",
        "#",
        "# Every suitable Qt kit found on this machine is listed below,",
        "# best first. Exactly one block is uncommented (the selected kit).",
        "# To use a different kit, comment out the selected block and",
        "# uncomment another QT_DIR/CMAKE_PREFIX_PATH pair, then reconfigure",
        "# (cmake --preset debug). Regenerate with:",
        "#   python3 tools/find_env.py --write-cmake",
        "# Delete this file to opt out (back to $QT_DIR / PATH probing).",
        "# Included by the top-level CMakeLists.txt before find_package(Qt6);",
        "# the packaging scripts do not read it (they use $QT_DIR/$IFW_BIN).",
        "",
    ]
    qt = result.get("qt")
    candidates = list(result.get("qt_candidates") or [])
    if qt:
        candidates = [qt] + [c for c in candidates
                             if c.get("qt_dir") != qt.get("qt_dir")]
    if candidates:
        for cand in candidates:
            selected = cand is qt or (
                qt and cand.get("qt_dir") == qt.get("qt_dir"))
            prefix = "" if selected else "#"
            spec = f", spec {cand['qmake_spec']}" if cand.get("qmake_spec") else ""
            lines.append(
                f"{prefix}# Qt {cand.get('qt_version')} kit={cand.get('qt_kit')}"
                f"{spec} via {cand.get('source')}"
                + ("  <-- selected" if selected else ""))
            p = cmake_path(cand["qt_dir"])
            lines.append(
                f'{prefix}set(QT_DIR "{p}" CACHE PATH "Qt kit root" FORCE)')
            lines.append(f'{prefix}set(CMAKE_PREFIX_PATH "{p}")')
            lines.append("")
    else:
        lines += [
            "# No suitable Qt kit was found on this machine (see",
            "# `python3 tools/find_env.py --verbose` for what was tried).",
            "# Install Qt >= the CMakeLists.txt minimum, rerun the generator,",
            "# or uncomment and adjust this template:",
            '#set(QT_DIR "/path/to/Qt/<version>/<kit>" CACHE PATH "Qt kit root" FORCE)',
            '#set(CMAKE_PREFIX_PATH "/path/to/Qt/<version>/<kit>")',
            "",
        ]
    lines.append("# --- Other tools found (informational only; not used by CMake) ---")
    tools = [
        ("CMake", result.get("cmake"), result.get("cmake_version")),
        ("Ninja", result.get("ninja"), None),
        ("binarycreator", result.get("binarycreator"), None),
        ("windeployqt", result.get("windeployqt"), None),
        ("macdeployqt", result.get("macdeployqt"), None),
    ]
    for label, path, ver in tools:
        if path:
            suffix = f" ({ver})" if ver else ""
            lines.append(f"# {label}: {path}{suffix}")
    lines.append("")
    if qt:
        lines.append(
            'message(STATUS "[dev-env] QT_DIR=${QT_DIR}")')
    else:
        lines.append(
            'message(WARNING "[dev-env] no suitable Qt kit found; '
            'see build/dev-env.cmake")')
    lines.append("")
    return "\n".join(lines)


# --- shell export formatting -------------------------------------------------

def sh_quote(v):
    return "'" + v.replace("'", "'\\''") + "'"


def shell_lines(env, fmt, with_path=False, qt_bin=None, extra_path=None):
    lines = []
    if fmt == "sh":
        for k, v in env.items():
            lines.append(f"export {k}={sh_quote(v)}")
        if with_path:
            parts = [p for p in (qt_bin, extra_path, os.environ.get("PATH", "")) if p]
            lines.append(f"export PATH={sh_quote(os.pathsep.join(parts))}")
    elif fmt == "powershell":
        for k, v in env.items():
            lines.append(f"$env:{k} = '{v.replace(chr(39), chr(39) * 2)}'")
        if with_path:
            parts = [p for p in (qt_bin, extra_path, os.environ.get("PATH", "")) if p]
            lines.append(f"$env:PATH = '{os.pathsep.join(parts).replace(chr(39), chr(39) * 2)}'")
    elif fmt == "bat":
        for k, v in env.items():
            lines.append(f'set "{k}={v.replace(chr(37), chr(37) * 2)}"')
        if with_path:
            parts = [p for p in (qt_bin, extra_path, os.environ.get("PATH", "")) if p]
            lines.append(f'set "PATH={os.pathsep.join(parts).replace(chr(37), chr(37) * 2)}"')
    else:  # pragma: no cover
        raise ValueError(fmt)
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Locate Qt/CMake/Ninja/binarycreator without hard-coded "
                    "version paths. See module docstring for the strategy.",
    )
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--qt-dir", action="store_true",
                    help="print only QT_DIR (for $(...) substitution); exit 2 if none")
    ap.add_argument("--binarycreator", action="store_true",
                    help="print only binarycreator path; exit 2 if none")
    ap.add_argument("--shell", nargs="?", const="auto",
                    choices=["auto", "sh", "powershell", "bat"],
                    help="print export lines for eval/Invoke-Expression/.bat "
                         "(default format by platform)")
    ap.add_argument("--with-path", action="store_true",
                    help="with --shell, also prepend Qt bin / tool dirs to PATH")
    ap.add_argument("--qt-dir-override", dest="qt_dir_override", default=None,
                    help="validate this prefix instead of searching")
    ap.add_argument("--root", action="append", default=[],
                    help="extra install root to glob (repeatable)")
    ap.add_argument("--ifw-version", default="4.11",
                    help="preferred Qt Installer Framework version (default 4.11)")
    ap.add_argument("--write-cmake", nargs="?", const="", default=None,
                    metavar="PATH",
                    help="write a CMake-style dev-env file listing all "
                         "suitable Qt kits (best uncommented, rest "
                         "commented); default PATH is build/dev-env.cmake, "
                         "included by the top-level CMakeLists.txt")
    ap.add_argument("--check", action="store_true",
                    help="human summary; exit 2 unless Qt+CMake+Ninja found")
    ap.add_argument("--verbose", action="store_true",
                    help="list rejected candidates on stderr")
    args = ap.parse_args(argv)

    res = collect(args.root, args.ifw_version, args.qt_dir_override)
    if args.verbose:
        for t in res["tried"]:
            print(f"rejected: {t}", file=sys.stderr)
        for c in res["qt_candidates"]:
            print(f"candidate: {c['qt_dir']} Qt {c['qt_version']} "
                  f"abi={c['abi_score']} via {c['source']}", file=sys.stderr)

    if args.write_cmake is not None:
        out_path = (Path(args.write_cmake).expanduser() if args.write_cmake
                    else REPO_ROOT / "build" / "dev-env.cmake")
        if not out_path.is_absolute():
            out_path = Path.cwd() / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_cmake_env(res), encoding="utf-8")
        print(out_path)
        if not res["env"].get("QT_DIR"):
            print("find_env: no suitable Qt kit found; wrote template",
                  file=sys.stderr)
            return 2
        return 0
    if args.qt_dir:
        if not res["env"].get("QT_DIR"):
            print("find_env: no suitable Qt kit found", file=sys.stderr)
            return 2
        print(res["env"]["QT_DIR"])
        return 0
    if args.binarycreator:
        if not res["binarycreator"]:
            print("find_env: binarycreator not found", file=sys.stderr)
            return 2
        print(res["binarycreator"])
        return 0
    if args.json:
        print(json.dumps(res, indent=2))
        return 0 if (res["complete"] or not args.check) else 2
    if args.shell:
        fmt = args.shell
        if fmt == "auto":
            fmt = "powershell" if os.name == "nt" else "sh"
        env = dict(res["env"])
        existing = os.environ.get("CMAKE_PREFIX_PATH", "")
        qt = env.get("QT_DIR")
        if qt:
            # Direct `cmake -S . -B build` (no preset) also finds Qt.
            env["CMAKE_PREFIX_PATH"] = qt + (os.pathsep + existing if existing else "")
        qt_bin = str(Path(qt) / "bin") if qt else None
        extra = None
        if res["ninja"]:
            extra = str(Path(res["ninja"]).parent)
        for line in shell_lines(env, fmt, args.with_path, qt_bin, extra):
            print(line)
        return 0 if res["env"] else 2

    # Human summary.
    qt = res["qt"]
    print(f"minimums (from CMakeLists.txt): Qt {res['minimums']['qt']}, "
          f"CMake {res['minimums']['cmake']}")
    if qt:
        print(f"Qt:        {qt['qt_dir']}  (Qt {qt['qt_version']}, kit "
              f"{qt['qt_kit']}, via {qt['source']}"
              + (f", spec {qt['qmake_spec']}" if qt["qmake_spec"] else "") + ")")
        print(f"qmake:     {qt['qmake'] or '-'}")
    else:
        print("Qt:        NOT FOUND (set QT_DIR or install Qt >= "
              f"{res['minimums']['qt']})")
    print(f"CMake:     {res['cmake'] or '-'}"
          + (f" ({res['cmake_version']})" if res["cmake_version"] else ""))
    print(f"Ninja:     {res['ninja'] or '-'}")
    print(f"binarycreator: {res['binarycreator'] or '- (packaging only)'}")
    deploy = res["windeployqt"] or res["macdeployqt"]
    if deploy:
        print(f"deployqt:  {deploy}")
    if len(res["qt_candidates"]) > 1:
        print(f"({len(res['qt_candidates'])} suitable Qt kits found; "
              "override with QT_DIR=... if the first is not intended)")
    if args.check:
        return 0 if res["complete"] else 2
    return 0 if qt else 2


if __name__ == "__main__":
    raise SystemExit(main())
