"""ローカルプロジェクトを参照するCodexグローバルスキルのセットアップ・更新。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

import global_skill_runner as runner

ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "svg-to-pptx"


def default_skills_dir() -> Path:
    return Path(os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")).expanduser() / "skills"


def render_skill(root: Path, destination: Path) -> str:
    launcher = str(destination / "scripts/run.py")
    invocation = (subprocess.list2cmdline(["python", launcher]) if os.name == "nt"
                  else shlex.join(["python3", launcher]))
    link = lambda name: f"[ローカルの{name}](<{(root / name).as_posix()}>)"
    return f'''---
name: svg-to-pptx
description: >
  SVGを編集可能なPowerPointの図形・テキストへ変換する。
  ローカルのsvg-to-pptxエンジンを使い、どのプロジェクトからも変換・生成SVGの検証を実行する。
  SVGの新規生成・再生成を伴う場合は推奨プロンプトと画像による品質検証を適用する。
---

# SVG → PPTX (ローカル参照)

このスキルは {root.as_posix()} を変換エンジンとして使う。
入口だけをグローバルに置き、コード・規約は実行時にローカルの最新版を参照する。

## 正本と入力・出力

まず次を実行して参照先とuvを確認し、{link('.agents/skills/svg-to-pptx/SKILL.md')}を読む。
生成・再生成するときは{link('docs/SVG_PROMPT.md')}を読み、
環境・設定が必要なら{link('AGENTS.md')}と{link('README.md')}を参照する。
ローカル参照先がない場合は移動先のcode/global_skill.py updateで再登録する。

```sh
{invocation} doctor
```

呼び出し元フォルダを入力・出力の基準とし、そのプロジェクトの指示を守る。
相対入力は呼び出し元から解釈する。入力が未指定なら呼び出し元で候補を調べ、エンジンのテストSVGを勝手に選ばない。
ローカルスキルのcode/・docs/はエンジン側を指すが、入出力のinput/・output/は呼び出し元に読み替える。
利用だけのためにエンジンの開発用QA台帳・コードを変更しない。

## 実行

呼び出し元フォルダから実行する。Python依存はuvがエンジン側のロックと環境で管理する。
シェルでエンジンへ移動する必要はない。

```sh
{invocation} build --session example --no-text input/example.svg --text-only input/example.svg
{invocation} validate input/example.svg --json
```

単一SVGは両引数に同じパス、ペアはそれぞれのパスを渡す。
buildの既定出力は呼び出し元のoutput/<session>/。必要なら--output-dirで明示する。
新規生成は推奨プロンプトに従い、buildに--validation-profile generatedも付ける。
SVGをPNGにレンダリングして実際に開き、元画像と比較・修正・再検証する。
画像ごとにSVG・確認用PNG・構造/視覚検証結果と要素数、補正箇所、数値矛盾、未検証項目と理由を報告する。
PPTX生成は警告・マッピング・編集可能なテキストも確認し、静的検証を視覚QA合格とは扱わない。

Windows + PowerPointのPPTX描画は同じ入口のqa、エンジンの開発検証はregressionサブコマンドを使う。
regressionはエンジンのinput/test/を対象とする。通常の変換利用で実行する必要はない。
通常のuv実行が制御ポリシーで使えないWindowsではローカルAGENTS.mdのrun.ps1手順を参照し、入出力は絶対パスで渡す。
'''


def _managed_destination(destination: Path) -> None:
    if destination.is_symlink() or (destination / "scripts").is_symlink():
        raise ValueError(f"シンボリックリンクの配置先は上書きしません: {destination}")
    if (destination / "scripts").exists() and not (destination / "scripts").is_dir():
        raise ValueError(f"scriptsがフォルダではありません: {destination}")
    for name in ("SKILL.md", "local-project.json", "scripts/run.py"):
        if (destination / name).is_symlink():
            raise ValueError(f"リンクされた管理ファイルは上書きしません: {destination / name}")
        if (destination / name).exists() and not (destination / name).is_file():
            raise ValueError(f"管理ファイルの位置にフォルダがあります: {destination / name}")
    config = json.loads((destination / "local-project.json").read_text(encoding="utf-8"))
    if not isinstance(config, dict) or config.get("managed_by") != runner.MANAGED_BY or config.get("schema_version") != 1:
        raise ValueError(f"このプログラムの管理対象外です: {destination}")


def _source(root: Path) -> None:
    missing = [name for name in runner.REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        raise ValueError(f"参照先の必須ファイルがありません: {root} ({', '.join(missing)})")


def _contents(root: Path, destination: Path) -> dict[str, str]:
    return {
        "local-project.json": json.dumps({"schema_version": 1, "managed_by": runner.MANAGED_BY,
                                           "project_root": str(root)}, ensure_ascii=False, indent=2) + "\n",
        "SKILL.md": render_skill(root, destination),
        "scripts/run.py": (root / "code/global_skill_runner.py").read_text(encoding="utf-8"),
    }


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


def install(action: str, root: Path, skills_dir: Path, *, dry_run=False) -> dict:
    if action not in ("setup", "update"):
        raise ValueError(f"不明な管理操作: {action}")
    root = root.expanduser().resolve()
    destination = skills_dir.expanduser().resolve() / SKILL_NAME
    _source(root)
    if destination.exists() or destination.is_symlink():
        try:
            _managed_destination(destination)
        except (OSError, ValueError) as exc:
            raise ValueError(f"既存スキルを上書きしません: {destination} ({exc})") from exc
    elif action == "update":
        raise ValueError(f"未セットアップです。先にsetupを実行してください: {destination}")
    contents = _contents(root, destination)
    if not dry_run:
        for name, content in contents.items():
            _write(destination / name, content)
    return {"action": action, "dry_run": dry_run, "destination": str(destination),
            "project_root": str(root), "files": list(contents)}


def status(skills_dir: Path) -> dict:
    destination = skills_dir.expanduser().resolve() / SKILL_NAME
    if not destination.exists() and not destination.is_symlink():
        return {"installed": False, "destination": str(destination)}
    _managed_destination(destination)
    root = runner.project_root(destination / "local-project.json")
    contents = _contents(root, destination)
    changed = [name for name, content in contents.items()
               if not (destination / name).is_file() or (destination / name).read_text(encoding="utf-8") != content]
    return {"installed": True, "destination": str(destination), "project_root": str(root),
            "update_required": bool(changed), "outdated_files": changed}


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
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(args.action == "status" and not result["installed"])


if __name__ == "__main__":
    sys.exit(main())
