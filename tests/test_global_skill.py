"""SKILL.mdだけのグローバル登録とローカルランナーを検証する。"""
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pptx import Presentation

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code"))
import global_skill
import global_skill_runner as runner


@contextlib.contextmanager
def working_directory(path):
    original = Path.cwd()
    try:
        os.chdir(path)
        yield
    finally:
        os.chdir(original)


class GlobalSkillTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name).resolve()
        self.source = self.folder / "エンジン with spaces"
        for name in global_skill.REQUIRED_FILES:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("source\n", encoding="utf-8")
        self.skills = self.folder / "global skills"
        self.target = self.skills / "svg-to-pptx"

    def install(self):
        return global_skill.install("setup", self.source, self.skills)

    def test_setup_is_idempotent_and_installs_only_skill(self):
        result = self.install()
        files = {path.relative_to(self.target).as_posix() for path in self.target.rglob("*") if path.is_file()}
        self.assertEqual(files, {"SKILL.md"})
        self.assertEqual(result["files"], ["SKILL.md"])
        self.assertEqual(global_skill._read_v2_root(self.target / "SKILL.md"), self.source.resolve())
        self.assertFalse(global_skill.status(self.skills)["update_required"])
        original = (self.target / "SKILL.md").read_bytes()
        self.install()
        self.assertEqual((self.target / "SKILL.md").read_bytes(), original)
        rendered = original.decode("utf-8")
        self.assertIn(str(self.source / "code/global_skill_runner.py"), rendered)
        self.assertIn((self.source / "docs/SVG_PROMPT.md").as_posix(), rendered)
        self.assertIn("シンボリックリンクやプログラムのコピーは使用しない", rendered)

    def test_local_files_are_live_and_do_not_require_reinstallation(self):
        self.install()
        prompt = self.source / "docs/SVG_PROMPT.md"
        prompt.write_text("Updated prompt\n", encoding="utf-8")
        root = global_skill._read_v2_root(self.target / "SKILL.md")
        self.assertEqual((root / "docs/SVG_PROMPT.md").read_text(encoding="utf-8"), "Updated prompt\n")
        self.assertFalse(global_skill.status(self.skills)["update_required"])

    def test_update_rebinds_a_moved_project_and_preserves_unmanaged_files(self):
        self.install()
        moved = self.folder / "moved engine"
        self.source.rename(moved)
        with self.assertRaises(ValueError):
            global_skill.status(self.skills)
        (self.target / "notes.txt").write_text("keep me", encoding="utf-8")
        global_skill.install("update", moved, self.skills)
        self.assertEqual(global_skill._read_v2_root(self.target / "SKILL.md"), moved)
        self.assertFalse(global_skill.status(self.skills)["update_required"])
        self.assertEqual((self.target / "notes.txt").read_text(encoding="utf-8"), "keep me")

    def test_legacy_three_file_installation_migrates_to_skill_only(self):
        self.target.joinpath("scripts").mkdir(parents=True)
        self.target.joinpath("SKILL.md").write_text("old managed skill\n", encoding="utf-8")
        self.target.joinpath("scripts/run.py").write_text("old runner\n", encoding="utf-8")
        self.target.joinpath("local-project.json").write_text(json.dumps({
            "schema_version": 1,
            "managed_by": global_skill.MANAGED_BY,
            "project_root": str(self.source),
        }), encoding="utf-8")
        self.target.joinpath("notes.txt").write_text("keep me", encoding="utf-8")

        before = global_skill.status(self.skills)
        self.assertTrue(before["legacy_format"])
        self.assertTrue(before["update_required"])
        result = global_skill.install("update", self.source, self.skills)

        self.assertTrue(result["migrated_legacy"])
        files = {path.relative_to(self.target).as_posix() for path in self.target.rglob("*") if path.is_file()}
        self.assertEqual(files, {"SKILL.md", "notes.txt"})
        self.assertEqual(self.target.joinpath("notes.txt").read_text(encoding="utf-8"), "keep me")

    def test_missing_source_and_uninstalled_update_do_not_create_files(self):
        with self.assertRaises(ValueError):
            global_skill.install("setup", self.folder / "missing", self.skills)
        with self.assertRaises(ValueError):
            global_skill.install("update", self.source, self.skills)
        self.assertFalse(self.skills.exists())

    def test_foreign_or_symlinked_skill_is_not_overwritten(self):
        self.target.mkdir(parents=True)
        skill = self.target / "SKILL.md"
        skill.write_text("unmanaged", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(skill.read_text(encoding="utf-8"), "unmanaged")

    @unittest.skipIf(os.name == "nt", "Windowsのリンク権限には依存しない")
    def test_symlinked_skill_is_not_overwritten(self):
        outside = self.folder / "outside.md"
        outside.write_text("keep", encoding="utf-8")
        self.target.mkdir(parents=True)
        (self.target / "SKILL.md").symlink_to(outside)
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep")

    def test_dry_run_has_no_writes_and_status_reports_uninstalled(self):
        result = global_skill.install("setup", self.source, self.skills, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(self.skills.exists())
        self.assertFalse(global_skill.status(self.skills)["installed"])

    def test_default_location_honors_codex_home(self):
        with patch.dict(os.environ, {"CODEX_HOME": str(self.folder)}):
            self.assertEqual(global_skill.default_skills_dir(), self.folder / "skills")


class LocalRunnerTests(unittest.TestCase):
    def test_build_leaves_default_output_with_input_and_restores_argv(self):
        with tempfile.TemporaryDirectory() as directory:
            caller = Path(directory).resolve()
            captured = []

            def execute(*_args, **_kwargs):
                captured.extend(sys.argv)
                raise SystemExit(7)

            original = list(sys.argv)
            with working_directory(caller), patch.object(runner.shutil, "which", return_value="/tool/uv"), \
                    patch.object(runner.runpy, "run_path", side_effect=execute):
                result = runner.run("build", ["--session", "example", "--no-text", "input/a.svg",
                                              "--text-only", "input/a.svg"])
            self.assertEqual(result, 7)
            self.assertEqual(sys.argv, original)
            self.assertNotIn("--output-dir", captured)
            self.assertIn("input/a.svg", captured)

    def test_explicit_output_is_preserved_and_bad_session_is_rejected(self):
        with patch.object(runner.shutil, "which", return_value="/tool/uv"), \
                patch.object(runner.runpy, "run_path", side_effect=SystemExit(0)):
            runner.run("build", ["--session=example", "--output-dir=custom"])
            with self.assertRaises(ValueError):
                runner.run("build", ["--session=../bad", "--output-dir=custom"])

    def test_missing_uv_stops_with_actionable_error(self):
        with patch.object(runner.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "uv"):
                runner.run("doctor", [])


class InstalledSkillIntegrationTests(unittest.TestCase):
    def test_installed_skill_points_to_local_runner_that_converts_from_caller(self):
        if shutil.which("uv") is None:
            self.skipTest("uvがありません")
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            skills = folder / "global skills"
            global_skill.install("setup", ROOT, skills)
            self.assertEqual(
                {path.relative_to(skills / "svg-to-pptx").as_posix()
                 for path in (skills / "svg-to-pptx").rglob("*") if path.is_file()},
                {"SKILL.md"},
            )

            caller = folder / "別 project"
            (caller / "input").mkdir(parents=True)
            source = caller / "input/図 with spaces.svg"
            shutil.copyfile(ROOT / "input/test/svg-to-pptx.svg", source)
            environment = {**os.environ, "UV_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
            arguments = ["build", "--session", "external", "--no-text", "input/図 with spaces.svg",
                         "--text-only", "input/図 with spaces.svg", "--validation-profile", "generated"]
            if os.name == "nt":
                shell = shutil.which("pwsh") or shutil.which("powershell")
                command = [shell, "-NoProfile", "-File", str(ROOT / "code/run.ps1"),
                           str(ROOT / "code/global_skill_runner.py"), *arguments]
                doctor_command = [shell, "-NoProfile", "-File", str(ROOT / "code/run.ps1"),
                                  str(ROOT / "code/global_skill_runner.py"), "doctor"]
            else:
                command = ["uv", "run", "--project", str(ROOT), "--directory", str(caller), "--locked",
                           "python", str(ROOT / "code/global_skill_runner.py"), *arguments]
                doctor_command = ["uv", "run", "--project", str(ROOT), "--directory", str(caller), "--locked",
                                  "python", str(ROOT / "code/global_skill_runner.py"), "doctor"]

            completed = subprocess.run(command, cwd=caller, env=environment, capture_output=True,
                                       text=True, encoding="utf-8")
            self.assertEqual(completed.returncode, 0, completed.stderr)
            output = caller / "input/external_native.pptx"
            self.assertTrue(output.is_file())
            labels = [shape.text for shape in Presentation(output).slides[0].shapes if shape.has_text_frame]
            self.assertIn("svg-to-pptx：編集可能なスライドの生成", labels)

            doctor = subprocess.run(doctor_command, cwd=caller, env=environment, capture_output=True,
                                    text=True, encoding="utf-8")
            self.assertEqual(doctor.returncode, 0, doctor.stderr)
            self.assertEqual(json.loads(doctor.stdout)["project_root"], str(ROOT))


if __name__ == "__main__":
    unittest.main()
