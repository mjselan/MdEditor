#!/usr/bin/env python3
"""Unit tests for tools/find_env.py (stdlib unittest, no Qt needed).

Run:  python3 tests/test_find_env.py
  or: python3 -m unittest tests.test_find_env   (from repo root)
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import find_env  # noqa: E402


def make_fake_qt(root, version="6.8.1", kit="gcc_64"):
    prefix = Path(root) / version / kit
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / f"qmake6{find_env.EXE}").write_text("", encoding="utf-8")
    cfg = prefix / "lib" / "cmake" / "Qt6"
    cfg.mkdir(parents=True)
    (cfg / "Qt6Config.cmake").write_text("# fake\n", encoding="utf-8")
    (cfg / "Qt6ConfigVersion.cmake").write_text(
        f'set(PACKAGE_VERSION "{version}")\n', encoding="utf-8")
    return prefix


class ProbeTest(unittest.TestCase):
    def test_probe_accepts_fake_kit_and_reads_version(self):
        with tempfile.TemporaryDirectory() as td:
            prefix = make_fake_qt(td)
            tried = []
            cand = find_env.probe_qt(prefix, "test", 50, (6, 5, 0), tried)
            self.assertIsNotNone(cand, tried)
            self.assertEqual(cand.version, (6, 8, 1))
            self.assertEqual(cand.prefix.name, "gcc_64")

    def test_probe_rejects_below_minimum(self):
        with tempfile.TemporaryDirectory() as td:
            prefix = make_fake_qt(td, version="6.4.0")
            cand = find_env.probe_qt(prefix, "test", 50, (6, 5, 0), [])
            self.assertIsNone(cand)

    def test_probe_rejects_non_qt_dir(self):
        with tempfile.TemporaryDirectory() as td:
            cand = find_env.probe_qt(Path(td), "test", 50, (6, 5, 0), [])
            self.assertIsNone(cand)

    def test_prefix_from_config(self):
        cfg = Path("/opt/Qt/6.11.1/gcc_64/lib/cmake/Qt6/Qt6Config.cmake")
        self.assertEqual(find_env.prefix_from_config(cfg),
                         Path("/opt/Qt/6.11.1/gcc_64"))
        cfg = Path("/usr/lib/x86_64-linux-gnu/cmake/Qt6/Qt6Config.cmake")
        self.assertEqual(find_env.prefix_from_config(cfg), Path("/usr"))


class GlobFilterTest(unittest.TestCase):
    def test_only_kit_like_names_pass(self):
        self.assertTrue(find_env.is_plausible_kit(Path("Qt/6.11.1/msvc2022_64")))
        self.assertTrue(find_env.is_plausible_kit(Path("Qt/6.11.1/linux_gcc_64")))
        self.assertFalse(find_env.is_plausible_kit(Path("Qt/6.11.1/Src")))
        self.assertFalse(find_env.is_plausible_kit(
            Path("Qt/installerResources/qt.qt6.6111.win64_msvc2022_64")))

    def test_glob_kits_finds_fake_kit_only(self):
        with tempfile.TemporaryDirectory() as td:
            make_fake_qt(td)
            (Path(td) / "6.8.1" / "Docs").mkdir(parents=True)
            kits = find_env.glob_kits(Path(td))
            self.assertEqual([k.name for k in kits], ["gcc_64"])


class RenderCmakeEnvTest(unittest.TestCase):
    def fake_result(self):
        def cand(ver, kit):
            return {"qt_dir": f"/Qt/{ver}/{kit}", "qt_version": ver,
                    "qt_kit": kit, "qmake": None, "qmake_spec": "linux-g++-64",
                    "source": "glob", "abi_score": 3}
        return {
            "qt": cand("6.11.1", "gcc_64"),
            "qt_candidates": [cand("6.11.1", "gcc_64"), cand("6.10.3", "gcc_64")],
            "cmake": "/usr/bin/cmake", "cmake_version": "3.30.0",
            "ninja": "/usr/bin/ninja", "binarycreator": None,
            "windeployqt": None, "macdeployqt": None, "env": {},
        }

    def test_selected_uncommented_others_commented(self):
        text = find_env.render_cmake_env(self.fake_result())
        self.assertIn('set(QT_DIR "/Qt/6.11.1/gcc_64" CACHE PATH "Qt kit root" FORCE)', text)
        self.assertIn('#set(QT_DIR "/Qt/6.10.3/gcc_64" CACHE PATH "Qt kit root" FORCE)', text)
        self.assertIn('set(CMAKE_PREFIX_PATH "/Qt/6.11.1/gcc_64")', text)
        self.assertIn('#set(CMAKE_PREFIX_PATH "/Qt/6.10.3/gcc_64")', text)
        # exactly one uncommented QT_DIR assignment
        active = [l for l in text.splitlines() if l.startswith("set(QT_DIR")]
        self.assertEqual(len(active), 1)

    def test_no_qt_renders_template_and_warning(self):
        res = self.fake_result()
        res["qt"] = None
        res["qt_candidates"] = []
        text = find_env.render_cmake_env(res)
        self.assertIn('#set(QT_DIR "/path/to/Qt/<version>/<kit>"', text)
        self.assertIn("message(WARNING", text)


class AbiScoreTest(unittest.TestCase):
    def test_windows_prefers_msvc_over_mingw(self):
        msvc = find_env.abi_score("msvc2022_64", "win32-msvc", "x86_64", "win32")
        mingw = find_env.abi_score("mingw1310_64", "win32-g++", "x86_64", "win32")
        self.assertGreater(msvc, mingw)
        self.assertLess(mingw, 0)

    def test_linux_arm_prefers_arm_kit(self):
        arm = find_env.abi_score("linux_arm64_gcc", "", "aarch64", "linux")
        x86 = find_env.abi_score("gcc_64", "linux-g++-64", "aarch64", "linux")
        self.assertGreater(arm, x86)


class RankingTest(unittest.TestCase):
    def test_explicit_source_beats_newer_glob(self):
        explicit = find_env.QtCandidate(
            Path("/x/Qt/6.8.0/gcc_64"), (6, 8, 0), "QT_DIR", 90)
        globbed = find_env.QtCandidate(
            Path("/x/Qt/6.11.1/gcc_64"), (6, 11, 1), "glob", 50)
        self.assertGreater(explicit.sort_key(), globbed.sort_key())

    def test_newer_wins_within_same_source(self):
        older = find_env.QtCandidate(
            Path("/x/Qt/6.8.0/gcc_64"), (6, 8, 0), "glob", 50)
        newer = find_env.QtCandidate(
            Path("/x/Qt/6.11.1/gcc_64"), (6, 11, 1), "glob", 50)
        self.assertGreater(newer.sort_key(), older.sort_key())


class VersionParseTest(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(find_env.parse_version("6.11.1"), (6, 11, 1))
        self.assertEqual(find_env.parse_version("6.5"), (6, 5, 0))
        self.assertIsNone(find_env.parse_version("gcc_64"))
        self.assertIsNone(find_env.parse_version(""))

    def test_repo_minimums_match_cmakelists(self):
        qt_min, cmake_min = find_env.repo_min_versions()
        self.assertEqual(qt_min, (6, 5, 0))
        self.assertGreaterEqual(cmake_min, (3, 21, 0))


if __name__ == "__main__":
    unittest.main()
