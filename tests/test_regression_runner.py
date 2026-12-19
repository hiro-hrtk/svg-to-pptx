"""回帰テスト自体が欠落・位置変更・警告を見逃さないことを確認する。"""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pptx import Presentation

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code"))
import regression_test as regression


class DiscoveryTests(unittest.TestCase):
    def test_single_and_pair_are_each_one_case(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("single.svg", "pair_no_text.svg", "pair_text_only.svg"):
                (folder / name).touch()
            cases = regression.discover_cases(folder)
            self.assertEqual([case.name for case in cases], ["pair", "single"])
            self.assertEqual(cases[0].text.name, "pair_text_only.svg")

    def test_empty_or_incomplete_or_ambiguous_inputs_fail(self):
        for names in ((), ("pair_no_text.svg",), ("pair_text_only.svg",),
                      ("pair.svg", "pair_no_text.svg", "pair_text_only.svg")):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                for name in names:
                    (folder / name).touch()
                with self.assertRaises(ValueError):
                    regression.discover_cases(folder)


class DetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = regression.discover_cases(ROOT / "input/test")[0]
        cls.profile = regression.font_profile(regression.build_pptx.load_config())

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.references = self.folder / "references"
        self.output = self.folder / "output"
        self.assertEqual(self.run_case(update=True)["status"], "UPDATED")
        self.reference = self.references / self.profile / self.case.name
        self.reference_pptx = self.reference / f"{self.case.name}_native.pptx"
        self.reference_mapping = self.reference / f"{self.case.name}_mapping.json"
        self.original_pptx = self.reference_pptx.read_bytes()
        self.original_mapping = self.reference_mapping.read_bytes()

    def run_case(self, update=False):
        return regression.run_case(self.case, self.profile, self.references, self.output, update)

    def mutate_conversion(self, mutation):
        original_run = subprocess.run

        def convert_then_mutate(*args, **kwargs):
            completed = original_run(*args, **kwargs)
            pptx = self.output / self.case.name / f"{self.case.name}_native.pptx"
            mutation(pptx, completed)
            return completed

        return patch.object(regression.subprocess, "run", side_effect=convert_then_mutate)

    def test_repeated_conversion_passes(self):
        self.assertEqual(self.run_case()["status"], "PASS")
        self.assertEqual(self.reference_pptx.read_bytes(), self.original_pptx)
        self.assertEqual(self.reference_mapping.read_bytes(), self.original_mapping)

    def test_position_change_fails_and_writes_diff(self):
        def move_shape(path, _):
            presentation = Presentation(path)
            presentation.slides[0].shapes[0].left += 12700
            presentation.save(path)

        with self.mutate_conversion(move_shape):
            result = self.run_case()
        self.assertEqual(result["status"], "FAIL")
        diff = self.output / self.case.name / "snapshot.diff"
        self.assertIn("a:off", diff.read_text(encoding="utf-8"))
        self.assertEqual(self.reference_pptx.read_bytes(), self.original_pptx)
        self.assertEqual(self.reference_mapping.read_bytes(), self.original_mapping)

    def test_missing_editable_text_cannot_update_reference(self):
        def remove_text(path, _):
            presentation = Presentation(path)
            for shape in presentation.slides[0].shapes:
                if shape.has_text_frame and shape.text:
                    shape.text = ""
                    break
            presentation.save(path)

        with self.mutate_conversion(remove_text):
            result = self.run_case(update=True)
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("編集可能なテキスト", result["error"])
        self.assertEqual(self.reference_pptx.read_bytes(), self.original_pptx)
        self.assertEqual(self.reference_mapping.read_bytes(), self.original_mapping)

    def test_warning_cannot_update_reference(self):
        def warn(_, completed):
            completed.stderr += "[WARN] shape conversion failed\n"

        with self.mutate_conversion(warn):
            self.assertEqual(self.run_case(update=True)["status"], "FAIL")
        self.assertEqual(self.reference_pptx.read_bytes(), self.original_pptx)
        self.assertEqual(self.reference_mapping.read_bytes(), self.original_mapping)

    def test_missing_reference_fails(self):
        self.reference_pptx.unlink()
        self.assertEqual(self.run_case()["status"], "FAIL")
        self.assertFalse(self.reference_pptx.exists())

    def test_cli_missing_reference_exits_one_and_reports_failure(self):
        destination = self.folder / "cli-output"
        result = subprocess.run(
            [sys.executable, str(ROOT / "code/regression_test.py"),
             "--reference-dir", str(self.folder / "missing"), "--output-dir", str(destination)],
            cwd=ROOT, capture_output=True,
        )
        self.assertEqual(result.returncode, 1)
        report = json.loads((destination / "report.json").read_text(encoding="utf-8"))
        self.assertTrue(report["results"])
        self.assertTrue(all(case["status"] == "FAIL" for case in report["results"]))


if __name__ == "__main__":
    unittest.main()
