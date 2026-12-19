"""グローバルSKILL.mdからローカルの変換プログラムを呼び出す入口。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import runpy
import shutil
import sys


ROOT = Path(__file__).resolve().parent.parent
COMMANDS = {
    "build": "build_pptx.py",
    "validate": "validate_svg.py",
    "qa": "qa_capture.py",
    "regression": "regression_test.py",
}


def run(command: str, arguments: list[str]) -> int:
    uv = shutil.which("uv")
    if not uv:
        raise ValueError("uvが見つかりません。uvをインストールしてPATHに追加してください")
    if command == "doctor":
        if arguments:
            raise ValueError("doctorに追加引数はありません")
        print(json.dumps({
            "project_root": str(ROOT),
            "uv": uv,
            "local_skill": str(ROOT / ".agents/skills/svg-to-pptx/SKILL.md"),
            "prompt": str(ROOT / "docs/SVG_PROMPT.md"),
        }, ensure_ascii=False, indent=2))
        return 0
    if command not in COMMANDS:
        raise ValueError(f"不明なコマンド: {command}")

    forwarded = list(arguments)
    if command == "build" and not any(arg in ("-h", "--help") for arg in arguments):
        parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
        parser.add_argument("--session", required=True)
        options, _ = parser.parse_known_args(arguments)
        session = options.session
        if not session or session in (".", "..") or "/" in session or "\\" in session:
            raise ValueError("sessionにはパス区切りを含まない名前を指定してください")

    script = ROOT / "code" / COMMANDS[command]
    previous_argv = sys.argv
    try:
        sys.argv = [str(script), *forwarded]
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exc:
        if exc.code is None:
            return 0
        if isinstance(exc.code, int):
            return exc.code
        print(exc.code, file=sys.stderr)
        return 1
    finally:
        sys.argv = previous_argv
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=[*COMMANDS, "doctor"])
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        return run(args.command, args.arguments)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
