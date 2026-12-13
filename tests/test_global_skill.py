"""グローバル登録・更新と、別プロジェクトからの実変換を検証する。"""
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
        for name in runner.REQUIRED_FILES:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("source\n", encoding="utf-8")
        shutil.copyfile(ROOT / 'code/global_skill_runner.py', self.source / 'code/global_skill_runner.py')
        self.skills = self.folder / "global skills"
        self.target = self.skills / "svg-to-pptx"

    def install(self):
        return global_skill.install("setup", self.source, self.skills)

    def test_setup_is_idempotent_and_only_installs_entry_and_runner(self):
        self.install()
        files = {path.relative_to(self.target).as_posix() for path in self.target.rglob('*') if path.is_file()}
        self.assertEqual(files, {'SKILL.md', 'local-project.json', 'scripts/run.py'})
        self.assertEqual(runner.project_root(self.target / 'local-project.json'), self.source.resolve())
        self.assertFalse(global_skill.status(self.skills)['update_required'])
        original = (self.target / 'SKILL.md').read_bytes()
        self.install()
        self.assertEqual((self.target / 'SKILL.md').read_bytes(), original)
        self.assertIn((self.source / 'docs/SVG_PROMPT.md').as_posix(), original.decode())

    def test_local_prompt_updates_are_live_and_do_not_require_reinstallation(self):
        self.install()
        (self.source / 'docs/SVG_PROMPT.md').write_text('Updated prompt\n', encoding='utf-8')
        root = runner.project_root(self.target / 'local-project.json')
        self.assertEqual((root / 'docs/SVG_PROMPT.md').read_text(), 'Updated prompt\n')
        self.assertFalse(global_skill.status(self.skills)['update_required'])

    def test_update_rebinds_a_moved_project_and_refreshes_runner(self):
        self.install()
        moved = self.folder / 'moved engine'
        self.source.rename(moved)
        with self.assertRaises(ValueError):
            global_skill.status(self.skills)
        (self.target / 'scripts/run.py').write_text('old launcher')
        (self.target / 'notes.txt').write_text('keep me')
        global_skill.install('update', moved, self.skills)
        self.assertEqual(runner.project_root(self.target / 'local-project.json'), moved)
        self.assertFalse(global_skill.status(self.skills)['update_required'])
        self.assertEqual((self.target / 'notes.txt').read_text(), 'keep me')

    def test_missing_source_and_uninstalled_update_do_not_create_files(self):
        with self.assertRaises(ValueError):
            global_skill.install('setup', self.folder / 'missing', self.skills)
        with self.assertRaises(ValueError):
            global_skill.install('update', self.source, self.skills)
        self.assertFalse(self.skills.exists())

    def test_foreign_skill_or_corrupt_binding_is_not_overwritten(self):
        self.target.mkdir(parents=True)
        skill = self.target / 'SKILL.md'
        skill.write_text('unmanaged')
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(skill.read_text(), 'unmanaged')
        (self.target / 'local-project.json').write_text('{broken')
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(skill.read_text(), 'unmanaged')

    @unittest.skipIf(os.name == 'nt', 'Windowsのリンク権限には依存しない')
    def test_symlinked_managed_file_is_not_overwritten(self):
        self.install()
        outside = self.folder / 'outside.py'
        outside.write_text('keep')
        launcher = self.target / 'scripts/run.py'
        launcher.unlink()
        launcher.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(outside.read_text(), 'keep')

    def test_dry_run_has_no_writes_and_status_reports_uninstalled(self):
        result = global_skill.install('setup', self.source, self.skills, dry_run=True)
        self.assertTrue(result['dry_run'])
        self.assertFalse(self.skills.exists())
        self.assertFalse(global_skill.status(self.skills)['installed'])

    def test_default_location_honors_codex_home(self):
        with patch.dict(os.environ, {'CODEX_HOME': str(self.folder)}):
            self.assertEqual(global_skill.default_skills_dir(), self.folder / 'skills')

    def test_launcher_uses_engine_environment_but_caller_inputs_and_outputs(self):
        self.install()
        caller = self.folder / 'caller project'
        caller.mkdir()
        with working_directory(caller), patch.object(runner.shutil, 'which', return_value='/tool/uv'), \
                patch.object(runner.subprocess, 'run', return_value=subprocess.CompletedProcess([], 7)) as execute:
            result = runner.run('build', ['--session', 'example', '--no-text', 'input/a.svg', '--text-only', 'input/a.svg'],
                                self.target / 'local-project.json')
        self.assertEqual(result, 7)
        arguments = execute.call_args.args[0]
        self.assertEqual(arguments[arguments.index('--project') + 1], str(self.source.resolve()))
        self.assertEqual(arguments[-2:], ['--output-dir', str(caller / 'output/example')])
        self.assertIn('input/a.svg', arguments)
        self.assertEqual(execute.call_args.kwargs['cwd'], caller)
        self.assertEqual(execute.call_args.kwargs['env']['UV_PROJECT_ENVIRONMENT'], str(self.source / '.venv'))
        self.assertNotIn('VIRTUAL_ENV', execute.call_args.kwargs['env'])

    def test_explicit_output_is_preserved_and_bad_session_is_rejected(self):
        self.install()
        with patch.object(runner.shutil, 'which', return_value='/tool/uv'), \
                patch.object(runner.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as execute:
            runner.run('build', ['--session=example', '--output-dir=custom'], self.target / 'local-project.json')
            self.assertIn('--output-dir=custom', execute.call_args.args[0])
            self.assertNotIn('--output-dir', execute.call_args.args[0])
            with self.assertRaises(ValueError):
                runner.run('build', ['--session=../bad', '--output-dir=custom'], self.target / 'local-project.json')

    def test_missing_uv_stops_with_actionable_error(self):
        self.install()
        with patch.object(runner.shutil, 'which', return_value=None):
            with self.assertRaisesRegex(ValueError, 'uv'):
                runner.run('doctor', [], self.target / 'local-project.json')


class InstalledRunnerIntegrationTests(unittest.TestCase):
    def test_real_installed_runner_converts_from_another_project(self):
        if shutil.which('uv') is None:
            self.skipTest('uvがありません')
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            skills = folder / 'global skills'
            global_skill.install('setup', ROOT, skills)
            launcher = skills / 'svg-to-pptx/scripts/run.py'
            caller = folder / '別 project'
            (caller / 'input').mkdir(parents=True)
            source = caller / 'input/図 with spaces.svg'
            shutil.copyfile(ROOT / 'input/test/text-attributes.svg', source)
            environment = {**os.environ, 'UV_OFFLINE': '1', 'PYTHONIOENCODING': 'utf-8'}
            command = [sys.executable, str(launcher), 'build', '--session', 'external',
                       '--no-text', 'input/図 with spaces.svg', '--text-only', 'input/図 with spaces.svg',
                       '--validation-profile', 'generated']
            completed = subprocess.run(command, cwd=caller, env=environment, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(completed.returncode, 0, completed.stderr)
            output = caller / 'output/external/external_native.pptx'
            self.assertTrue(output.is_file())
            labels = [shape.text for shape in Presentation(output).slides[0].shapes if shape.has_text_frame]
            self.assertIn('Bold red', labels)
            doctor = subprocess.run([sys.executable, str(launcher), 'doctor'], cwd=caller, env=environment,
                                    capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(doctor.returncode, 0, doctor.stderr)
            self.assertEqual(json.loads(doctor.stdout)['project_root'], str(ROOT))


if __name__ == '__main__':
    unittest.main()
