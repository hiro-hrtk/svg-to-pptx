"""input/test/の全SVGを変換し、PPTX内部構造とマッピングを確認済み正本と比較する。"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import difflib
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from lxml import etree
from pptx import Presentation

import build_pptx

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Case:
    name: str
    shapes: Path
    text: Path


def discover_cases(directory: Path) -> list[Case]:
    """単一SVGとno_text/text_onlyペアを重複なく列挙する。"""
    files = {p.stem: p for p in sorted(directory.glob("*.svg"))}
    if not files:
        raise ValueError(f"テストSVGがありません: {directory}")
    cases = {}
    for stem, path in files.items():
        suffix = next((s for s in ("_no_text", "_text_only") if stem.endswith(s)), None)
        if suffix:
            name = stem[:-len(suffix)]
            if f"{name}_no_text" not in files or f"{name}_text_only" not in files:
                raise ValueError(f"SVGペアが揃っていません: {stem}")
            if name in files:
                raise ValueError(f"単一SVGとペアのセッション名が重複しています: {name}")
            cases[name] = Case(name, files[f"{name}_no_text"], files[f"{name}_text_only"])
        else:
            cases[stem] = Case(stem, path, path)
    return [cases[name] for name in sorted(cases)]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def font_profile(config: dict) -> str:
    font = config["font"]
    name = re.sub(r"[^a-z0-9]+", "-", font["default_name"].lower()).strip("-") or "font"
    return f"{name}-{font['font_file_index']}-{digest(Path(font['font_file']))[:12]}"


def normalize(text: str) -> str:
    # CJKの折り返し等で追加される改行・空白を除く。書式そのものはスナップショットで比較する。
    return re.sub(r"\s+", "", text)


def validate_output(case: Case, pptx_path: Path, mapping_path: Path) -> None:
    """正本更新時にも、入力テキスト欠落や空の出力を受け入れない。"""
    records = json.loads(mapping_path.read_text(encoding="utf-8"))
    source_lines = []
    for node in ET.parse(case.text).iter():
        if node.tag.rsplit("}", 1)[-1] == "text":
            spans = [child for child in node if child.tag.rsplit("}", 1)[-1] == "tspan"]
            source_lines.extend("".join(part.itertext()) for part in (spans or [node]))
    source = Counter(normalize(line) for line in source_lines if normalize(line))
    mapped = Counter(normalize(line) for record in records for line in record["paragraphs"] if normalize(line))
    if source != mapped:
        raise ValueError(f"入力とマッピングのテキストが不一致: 欠落={source - mapped}, 追加={mapped - source}")

    presentation = Presentation(pptx_path)
    if len(presentation.slides) != 1 or not presentation.slides[0].shapes:
        raise ValueError("空の出力または想定外のスライド数です")
    actual = Counter(
        normalize(shape.text) for shape in presentation.slides[0].shapes
        if shape.has_text_frame and normalize(shape.text)
    )
    expected = Counter(normalize("".join(record["paragraphs"])) for record in records)
    if actual != expected:
        raise ValueError("マッピングとPPTX内の編集可能なテキストが不一致です")


def make_snapshot(case: Case, pptx_path: Path, mapping_path: Path) -> dict:
    parts = {}
    with ZipFile(pptx_path) as archive:
        for name in sorted(archive.namelist()):
            if not name.startswith("ppt/") or name.endswith("/"):
                continue
            data = archive.read(name)
            if name.endswith((".xml", ".rels")):
                # ZIP日時・docPropsの保存時刻を比較せず、XML属性の順番も正規化する。
                canonical = etree.tostring(etree.fromstring(data), method="c14n")
                parts[name] = etree.tostring(
                    etree.fromstring(canonical), pretty_print=True, encoding="unicode"
                ).splitlines()
            else:
                parts[name] = {"sha256": hashlib.sha256(data).hexdigest()}
    return {
        "schema_version": 1,
        "inputs": {p.name: digest(p) for p in (case.shapes, case.text)},
        "mapping": json.loads(mapping_path.read_text(encoding="utf-8")),
        "pptx_parts": parts,
    }


def json_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def run_case(case: Case, profile: str, reference_dir: Path, output_dir: Path, update: bool) -> dict:
    destination = output_dir / case.name
    destination.mkdir(parents=True, exist_ok=True)
    reference = reference_dir / profile / case.name
    reference_pptx = reference / f"{case.name}_native.pptx"
    reference_mapping = reference / f"{case.name}_mapping.json"
    diff_path = destination / "snapshot.diff"
    for name in ("snapshot.diff", "expected.json", "actual.json",
                 f"{case.name}_native.pptx", f"{case.name}_mapping.json"):
        (destination / name).unlink(missing_ok=True)
    result = {"case": case.name, "reference": str(reference_pptx), "output": str(destination)}
    try:
        completed = subprocess.run(
            [sys.executable, str(ROOT / "code/build_pptx.py"), "--session", case.name,
             "--no-text", str(case.shapes), "--text-only", str(case.text),
             "--output-dir", str(destination), "--validation-profile", "generated"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        (destination / "conversion.log").write_text(completed.stdout + completed.stderr, encoding="utf-8")
        if completed.returncode or completed.stderr.strip():
            raise ValueError("変換エラーまたは警告があります。conversion.logを確認してください")
        pptx_path = destination / f"{case.name}_native.pptx"
        mapping_path = destination / f"{case.name}_mapping.json"
        validate_output(case, pptx_path, mapping_path)
        actual = make_snapshot(case, pptx_path, mapping_path)
        actual_text = json_text(actual)
        (destination / "actual.json").write_text(actual_text, encoding="utf-8")
        if update:
            reference.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pptx_path, reference_pptx)
            shutil.copy2(mapping_path, reference_mapping)
            result["status"] = "UPDATED"
        elif not reference_pptx.is_file() or not reference_mapping.is_file():
            raise ValueError("参照PPTXまたはマッピングがありません。生成物を確認し、"
                             "--update-referencesで正本を登録してください")
        else:
            validate_output(case, reference_pptx, reference_mapping)
            expected = make_snapshot(case, reference_pptx, reference_mapping)
            expected_text = json_text(expected)
            (destination / "expected.json").write_text(expected_text, encoding="utf-8")
            if expected != actual:
                diff = difflib.unified_diff(
                    expected_text.splitlines(keepends=True), actual_text.splitlines(keepends=True),
                    fromfile=str(reference_pptx), tofile=str(destination / "actual.json"),
                )
                diff_path.write_text("".join(diff), encoding="utf-8")
                raise ValueError(f"正本との差分があります: {diff_path}")
            result["status"] = "PASS"
    except Exception as exc:
        # 1ケースの破損で残りのケースとレポート生成を中断しない。
        result.update(status="FAIL", error=str(exc))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="対象セッション名。省略時はinput/test/の全SVG")
    parser.add_argument("--update-references", action="store_true",
                        help="出力確認後、現在のPPTXとマッピングを比較正本として保存")
    parser.add_argument("--reference-dir", type=Path, default=ROOT / "tests/reference")
    parser.add_argument("--output-dir", type=Path, default=ROOT / ".artifacts/regression")
    parser.add_argument("--with-unit-tests", action="store_true", help="設計原則・入力検証・ランナー自身のテストも実行")
    args = parser.parse_args()
    try:
        cases = discover_cases(ROOT / "input/test")
        if args.case:
            cases = [case for case in cases if case.name == args.case]
            if not cases:
                raise ValueError(f"テストケースが見つかりません: {args.case}")
        profile = font_profile(build_pptx.load_config())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    output_dir = args.output_dir.resolve()
    reference_dir = args.reference_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    unit_tests = None
    if args.with_unit_tests:
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v"],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            log = completed.stdout + completed.stderr
            unit_tests = {"status": "PASS" if completed.returncode == 0 else "FAIL"}
        except (OSError, subprocess.TimeoutExpired) as exc:
            log = str(exc)
            unit_tests = {"status": "FAIL"}
        log_path = output_dir / "unit-tests.log"
        log_path.write_text(log, encoding="utf-8")
        unit_tests["log"] = str(log_path)
    results = [run_case(case, profile, reference_dir, output_dir, args.update_references) for case in cases]
    report = {
        "font_profile": profile,
        "environment": {"platform": sys.platform, "python": sys.version.split()[0],
                        "pillow": version("pillow"), "python-pptx": version("python-pptx")},
        "visual_qa": "not_performed",
        "results": results,
        "unit_tests": unit_tests,
    }
    (output_dir / "report.json").write_text(json_text(report), encoding="utf-8")
    print(f"Font profile: {profile}")
    if unit_tests:
        print(f"{unit_tests['status']}: unit tests ({unit_tests['log']})")
    for result in results:
        print(f"{result['status']}: {result['case']}" + (f" — {result['error']}" if "error" in result else ""))
    print(f"Report: {output_dir / 'report.json'}")
    return int(any(result["status"] == "FAIL" for result in results)
               or (unit_tests is not None and unit_tests["status"] == "FAIL"))


if __name__ == "__main__":
    sys.exit(main())
