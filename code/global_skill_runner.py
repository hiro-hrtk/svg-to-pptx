"""グローバルスキルに配置する標準ライブラリだけの起動プログラム。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

MANAGED_BY = "svg-to-pptx.global-skill"
COMMANDS = {"build": "build_pptx.py", "validate": "validate_svg.py",
            "qa": "qa_capture.py", "regression": "regression_test.py"}
REQUIRED_FILES = ("pyproject.toml", "uv.lock", "AGENTS.md", "docs/SVG_PROMPT.md",
                  ".agents/skills/svg-to-pptx/SKILL.md", "code/global_skill_runner.py",
                  "code/global_skill.py",
                  *(f"code/{script}" for script in COMMANDS.values()))


def project_root(binding: Path) -> Path:
    config = json.loads(binding.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or config.get("managed_by") != MANAGED_BY or config.get("schema_version") != 1:
        raise ValueError(f"管理対象外または非対応の参照設定です: {binding}")
    location = config.get("project_root")
    if not isinstance(location, str) or not Path(location).is_absolute():
        raise ValueError("project_rootには絶対パスが必要です")
    root = Path(location)
    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        raise ValueError(f"ローカルプロジェクトを参照できません: {root} ({', '.join(missing)})。"
                         "移動先のcode/global_skill.py updateで参照を更新してください")
    return root


def run(command: str, arguments: list[str], binding: Path) -> int:
    root = project_root(binding)
    uv = shutil.which("uv")
    if not uv:
        raise ValueError("uvが見つかりません。uvをインストールしてPATHに追加してください")
    if command == "doctor":
        if arguments:
            raise ValueError("doctorに追加引数はありません")
        print(json.dumps({"project_root": str(root), "uv": uv,
                          "local_skill": str(root / ".agents/skills/svg-to-pptx/SKILL.md"),
                          "prompt": str(root / "docs/SVG_PROMPT.md")}, ensure_ascii=False, indent=2))
        return 0
    if command not in COMMANDS:
        raise ValueError(f"不明なコマンド: {command}")
    caller = Path.cwd()
    forwarded = list(arguments)
    if command == "build" and not any(arg in ("-h", "--help") for arg in arguments):
        parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
        parser.add_argument("--session", required=True)
        parser.add_argument("--output-dir")
        options, _ = parser.parse_known_args(arguments)
        session = options.session
        if not session or session in (".", "..") or "/" in session or "\\" in session:
            raise ValueError("sessionにはパス区切りを含まない名前を指定してください")
        if not options.output_dir:
            # エンジンの既定出力先ではなく、呼び出し元へ生成物を返す。
            forwarded.extend(("--output-dir", str(caller / "output" / session)))
    environment = dict(os.environ)
    environment.pop("VIRTUAL_ENV", None)
    environment["UV_PROJECT_ENVIRONMENT"] = str(root / ".venv")
    completed = subprocess.run(
        [uv, "run", "--project", str(root), "--directory", str(caller), "--locked", "python",
         str(root / "code" / COMMANDS[command]), *forwarded],
        cwd=caller, env=environment,
    )
    return completed.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=[*COMMANDS, "doctor"])
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    binding = Path(__file__).resolve().parent.parent / "local-project.json"
    try:
        return run(args.command, args.arguments, binding)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    sys.exit(main())
