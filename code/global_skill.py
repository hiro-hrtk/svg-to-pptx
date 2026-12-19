"""ローカルプロジェクトを参照するグローバルSKILL.mdのセットアップ・更新。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile


ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "svg-to-pptx"
MANAGED_BY = "svg-to-pptx.global-skill"
SCHEMA_VERSION = 2
MARKER = f"<!-- managed-by: {MANAGED_BY}; schema-version: {SCHEMA_VERSION} -->"
ROOT_PREFIX = "<!-- local-project: "
REQUIRED_FILES = (
    "pyproject.toml",
    "uv.lock",
    "AGENTS.md",
    "docs/SVG_PROMPT.md",
    ".agents/skills/svg-to-pptx/SKILL.md",
    "code/global_skill.py",
    "code/global_skill_runner.py",
    "code/run.ps1",
    "code/build_pptx.py",
    "code/validate_svg.py",
    "code/qa_capture.py",
    "code/regression_test.py",
)


def default_skills_dir() -> Path:
    return Path(os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")).expanduser() / "skills"


def _quote_powershell(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _quote_posix(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def render_skill(root: Path) -> str:
    root = root.resolve()
    root_text = str(root)
    runner = str(root / "code/global_skill_runner.py")
    if os.name == "nt":
        invocation = (
            f"& {_quote_powershell(str(root / 'code/run.ps1'))} "
            f"{_quote_powershell(runner)}"
        )
        shell_name = "powershell"
    else:
        invocation = (
            f"uv run --project {_quote_posix(root_text)} --directory \"$PWD\" --locked python "
            f"{_quote_posix(runner)}"
        )
        shell_name = "sh"
    link = lambda name: f"[ローカルの{name}](<{(root / name).as_posix()}>)"
    root_json = json.dumps(root_text, ensure_ascii=False)
    return f'''---
name: svg-to-pptx
description: >
  SVGを編集可能なPowerPointの図形・テキストへ変換する。
  ローカルのsvg-to-pptxエンジンを使い、どのプロジェクトからも変換・生成SVGの検証を実行する。
  SVGの新規生成・再生成を伴う場合は推奨プロンプトと画像による品質検証を適用する。
---
{MARKER}
{ROOT_PREFIX}{root_json} -->

# SVG → PPTX (ローカル参照)

このSKILL.mdだけをグローバルに配置し、プログラム・規約・設定はローカルの
`{root.as_posix()}`を直接参照する。シンボリックリンクやプログラムのコピーは使用しない。

## 正本と入力・出力

最初に{link('.agents/skills/svg-to-pptx/SKILL.md')}を最後まで読む。
生成・再生成では{link('docs/SVG_PROMPT.md')}も読み、環境・設定は
{link('AGENTS.md')}と{link('README.md')}を参照する。
参照先が存在しない場合は、移動先で`code/global_skill.py update`を実行する。

呼び出し元フォルダを入力・出力の基準とし、そのプロジェクトの指示を守る。
相対入力は呼び出し元から解釈する。入力が未指定なら呼び出し元で候補を調べ、
エンジン同梱のテストSVGを勝手に選ばない。

## 実行

呼び出し元フォルダから次のローカルランナーを使う。

```{shell_name}
{invocation} doctor
{invocation} build --session example --no-text input/example.svg --text-only input/example.svg
{invocation} validate input/example.svg --json
```

単一SVGは両引数に同じパス、ペアはそれぞれのパスを渡す。
buildの既定出力は入力SVGと同じフォルダ。添付SVGを`input/`へ置いた場合、PPTX・マッピングJSON・
QA画像も`input/`へ返す。開発検証などで分離が必要な場合だけ`--output-dir`を明示する。
新規生成は`--validation-profile generated`も付け、推奨プロンプトに従ってSVGをPNGへレンダリングし、
実際に画像を開いて元画像と比較・修正・再検証する。
PPTX生成は警告・マッピング・編集可能なテキストも確認し、静的検証を視覚QA合格とは扱わない。

Windows + PowerPointのPPTX描画は`qa`、エンジンの開発検証は`regression`を使う。
通常の変換利用でregressionを実行したり、エンジン側の開発用QA台帳・コードを変更したりしない。
'''


def _source(root: Path) -> None:
    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        raise ValueError(f"参照先の必須ファイルがありません: {root} ({', '.join(missing)})")


def _read_v2_root(skill: Path) -> Path:
    if skill.is_symlink() or not skill.is_file():
        raise ValueError(f"管理対象の通常ファイルではありません: {skill}")
    content = skill.read_text(encoding="utf-8")
    if MARKER not in content:
        raise ValueError(f"このプログラムの管理対象外です: {skill}")
    for line in content.splitlines():
        if line.startswith(ROOT_PREFIX) and line.endswith(" -->"):
            value = json.loads(line[len(ROOT_PREFIX):-4])
            if isinstance(value, str) and Path(value).is_absolute():
                return Path(value)
    raise ValueError(f"ローカル参照先を読み取れません: {skill}")


def _legacy_root(destination: Path) -> Path | None:
    binding = destination / "local-project.json"
    if binding.is_symlink() or not binding.is_file():
        return None
    config = json.loads(binding.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or config.get("managed_by") != MANAGED_BY or config.get("schema_version") != 1:
        return None
    location = config.get("project_root")
    if not isinstance(location, str) or not Path(location).is_absolute():
        raise ValueError(f"旧形式のローカル参照先が不正です: {binding}")
    skill = destination / "SKILL.md"
    launcher = destination / "scripts/run.py"
    if skill.is_symlink() or launcher.is_symlink() or not skill.is_file() or not launcher.is_file():
        raise ValueError(f"旧形式の管理ファイルが不完全です: {destination}")
    return Path(location)


def _managed_destination(destination: Path) -> tuple[Path, bool]:
    if destination.is_symlink() or not destination.is_dir():
        raise ValueError(f"管理対象の通常フォルダではありません: {destination}")
    try:
        return _read_v2_root(destination / "SKILL.md"), False
    except (OSError, ValueError, json.JSONDecodeError):
        legacy = _legacy_root(destination)
        if legacy is not None:
            return legacy, True
        raise ValueError(f"このプログラムの管理対象外です: {destination}")


def _write(path: Path, content: str) -> None:
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _remove_legacy_files(destination: Path) -> None:
    (destination / "local-project.json").unlink(missing_ok=True)
    (destination / "scripts/run.py").unlink(missing_ok=True)
    scripts = destination / "scripts"
    if scripts.is_dir() and not any(scripts.iterdir()):
        scripts.rmdir()


def install(action: str, root: Path, skills_dir: Path, *, dry_run=False) -> dict:
    if action not in ("setup", "update"):
        raise ValueError(f"不明な管理操作: {action}")
    root = root.expanduser().resolve()
    destination = skills_dir.expanduser().resolve() / SKILL_NAME
    _source(root)
    legacy = False
    if destination.exists() or destination.is_symlink():
        try:
            _, legacy = _managed_destination(destination)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError(f"既存スキルを上書きしません: {destination} ({exc})") from exc
    elif action == "update":
        raise ValueError(f"未セットアップです。先にsetupを実行してください: {destination}")
    if not dry_run:
        _write(destination / "SKILL.md", render_skill(root))
        if legacy:
            _remove_legacy_files(destination)
    return {
        "action": action,
        "dry_run": dry_run,
        "destination": str(destination),
        "project_root": str(root),
        "files": ["SKILL.md"],
        "migrated_legacy": legacy,
    }


def status(skills_dir: Path) -> dict:
    destination = skills_dir.expanduser().resolve() / SKILL_NAME
    if not destination.exists() and not destination.is_symlink():
        return {"installed": False, "destination": str(destination)}
    root, legacy = _managed_destination(destination)
    root = root.resolve()
    _source(root)
    expected = render_skill(root)
    skill = destination / "SKILL.md"
    changed = legacy or skill.read_text(encoding="utf-8") != expected
    return {
        "installed": True,
        "destination": str(destination),
        "project_root": str(root),
        "update_required": changed,
        "outdated_files": ["SKILL.md"] if changed else [],
        "legacy_format": legacy,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["setup", "update", "status"])
    parser.add_argument("--project-root", type=Path, default=ROOT, help="参照先。既定はこのプログラムのリポジトリ")
    parser.add_argument("--skills-dir", type=Path, default=default_skills_dir(), help="配置先のskillsフォルダ")
    parser.add_argument("--dry-run", action="store_true", help="書き込まず配置予定を表示")
    args = parser.parse_args()
    try:
        result = status(args.skills_dir) if args.action == "status" else install(
            args.action, args.project_root, args.skills_dir, dry_run=args.dry_run)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(args.action == "status" and not result["installed"])


if __name__ == "__main__":
    raise SystemExit(main())
