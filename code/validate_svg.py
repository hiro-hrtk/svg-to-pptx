"""生成SVGの契約を検証する。一般のSVG仕様適合性や視覚品質の保証ではない。

単独実行: uv run python code/validate_svg.py input/example.svg --json
既存コンバーターのスタイル解決を使い、確定した違反と要確認の警告を分ける。
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import io
import json
import math
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

from PIL import Image

import svg_elements as svg

_ELEMENTS = {
    "svg", "g", "defs", "style", "title", "desc", "marker", "linearGradient", "stop",
    "rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "image", "text", "tspan",
}
_NUMBERS = {"x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height"}
_NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
_STYLE_PROPS = set(svg._INHERITABLE_PROPS) | {
    "display", "visibility", "fill-opacity", "transform", "filter", "mask", "clip-path", "stop-color",
}


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    file: str
    element: str
    message: str


def _number(value: str, *, px=False) -> float:
    value = value.strip()
    if px and value.endswith("px"):
        value = value[:-2]
    if not _NUMBER_RE.fullmatch(value) or not math.isfinite(float(value)):
        raise ValueError(f"有限な数値が必要です: {value}")
    return float(value)


def _viewport(root) -> tuple[float, float, float, float]:
    if root.get("viewBox"):
        values = tuple(_number(v) for v in re.split(r"[\s,]+", root.get("viewBox").strip()))
        if len(values) != 4:
            raise ValueError("viewBoxは4つの数値で指定してください")
    else:
        values = (0.0, 0.0, _number(root.get("width", "0")), _number(root.get("height", "0")))
    if values[2] <= 0 or values[3] <= 0:
        raise ValueError("キャンバスの幅・高さは正の値が必要です")
    return values


def validate_svg(path: str | Path) -> list[Issue]:
    path = Path(path)
    issues = []

    def add(code, node, message, severity="error"):
        label = f"{svg._tag(node)}#{node.get('id')}" if node.get("id") else svg._tag(node)
        issues.append(Issue(severity, code, str(path), label, message))

    try:
        root = ET.parse(path).getroot()
        viewport = _viewport(root)
    except (OSError, ET.ParseError, ValueError) as exc:
        return [Issue("error", "invalid-svg", str(path), "svg", str(exc))]
    if svg._tag(root) != "svg":
        add("invalid-svg", root, "ルート要素はsvgである必要があります")
    if viewport[:2] != (0.0, 0.0):
        add("viewbox-origin", root, "生成SVGのviewBox原点は0 0にしてください")

    rules = svg._parse_style_rules(root)
    definitions = svg._parse_defs(root)
    for node in root.iter():
        if svg._tag(node) == "style":
            css = re.sub(r"/\*.*?\*/", "", "".join(node.itertext()), flags=re.DOTALL)
            selectors = re.findall(r"([^{}]+)\{", css)
            if "@" in css or css.count("{") != css.count("}") or any(not re.fullmatch(r"\.?[\w-]+", selector.strip()) for selector in selectors):
                add("unsupported-css", node, "CSSは単純な型・クラスセレクタのみ使用できます")
            for body in re.findall(r"\{([^{}]*)\}", css):
                if set(svg._style_dict(body)) - _STYLE_PROPS:
                    add("unsupported-css", node, "変換で解釈できないCSSプロパティがあります。直接属性か対応プロパティを使用してください")

    text_nodes = []

    def walk(node, inherited, hidden=False, opacity=1.0, definition=False):
        tag = svg._tag(node)
        definition = definition or tag in {"defs", "marker"}
        prop = lambda key, default=None: svg.get_prop(node, key, rules, inherited.get(key, default))
        if tag not in _ELEMENTS or (tag == "svg" and node is not root):
            add("unsupported-element", node, f"生成SVGでは{tag}を使用できません")
        if svg.get_prop(node, "transform", rules):
            add("unsupported-transform", node, "生成SVGはtransformを使わず絶対座標で指定してください")
        if set(svg._style_dict(node.get("style"))) - _STYLE_PROPS:
            add("unsupported-style", node, "変換で解釈できないinline styleプロパティがあります")
        for key in ("filter", "mask", "clip-path"):
            if prop(key, "none") != "none":
                add("unsupported-effect", node, f"{key}は変換できません")
        for key in _NUMBERS & node.attrib.keys():
            try:
                value = _number(node.get(key))
                if key in {"width", "height", "r", "rx", "ry"} and value < 0:
                    raise ValueError(f"{key}は負にできません")
            except ValueError as exc:
                add("invalid-number", node, str(exc))

        # display:noneと祖先opacityは子の指定では解除できない。
        hidden = hidden or svg.get_prop(node, "display", rules, "inline") == "none"
        try:
            own_opacity = _number(str(svg.get_prop(node, "opacity", rules, "1")))
            fill_opacity = _number(str(prop("fill-opacity", "1")))
            font_size = _number(str(prop("font-size", "16")), px=True)
            if not (0 <= own_opacity <= 1 and 0 <= fill_opacity <= 1):
                raise ValueError("opacityは0〜1の範囲で指定してください")
        except ValueError as exc:
            add("invalid-number", node, str(exc))
            own_opacity, fill_opacity, font_size = 1.0, 1.0, 16.0
        effective_opacity = opacity * own_opacity
        for key in ("fill", "stroke", "stop-color"):
            paint = prop(key)
            if paint is not None and paint.lower() not in {"none", "transparent"}:
                color = svg.parse_color(paint, definitions)
                if color is None or not re.fullmatch(r"[0-9A-Fa-f]{6}", color):
                    add("unsupported-paint", node, f"{key}は対応する名前付き色、#RGB、#RRGGBB、定義済みグラデーションを使用してください")
        if tag in {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path"} and fill_opacity != 1:
            add("shape-opacity", node, "fill-opacityは再現できません。図形全体のopacityを使用してください")
        if node is root and any(svg.get_prop(node, key, rules) is not None for key in svg._INHERITABLE_PROPS):
            add("root-style", node, "ルートの継承スタイルは避け、図形やgに直接指定してください")
        if tag == "g":
            # 変換側はgの直接属性・inline styleだけを継承する。
            css_props = {**rules["types"].get("g", {})}
            for name in (node.get("class") or "").split():
                css_props.update(rules["classes"].get(name, {}))
            if set(css_props) & set(svg._INHERITABLE_PROPS):
                add("group-css", node, "gの継承スタイルはCSSセレクタではなく直接属性かinline styleで指定してください")
        if tag == "text" and not definition and "".join(node.itertext()).strip():
            text_nodes.append(node)
            fill = str(prop("fill", "black")).strip().lower()
            if hidden or prop("visibility", "visible") in {"hidden", "collapse"} or effective_opacity == 0 or fill_opacity == 0 or font_size <= 0 or fill in {"none", "transparent"}:
                add("invisible-text", node, "不可視テキストは生成SVGで使用できません。可視の編集可能な文字にしてください")
            elif effective_opacity != 1 or fill_opacity != 1:
                add("text-opacity", node, "テキストの半透明は再現できないためopacityは1にしてください")
            for key in ("x", "y"):
                if node.get(key) is None:
                    add("text-coordinate", node, f"textには絶対座標の{key}が必要です")
            if prop("text-anchor", "start") not in {"start", "middle", "end"}:
                add("text-anchor", node, "text-anchorはstart/middle/endで指定してください")
            spans = [child for child in node if svg._tag(child) == "tspan"]
            if spans and ((node.text or "").strip() or any((span.tail or "").strip() for span in spans)):
                add("tspan-layout", node, "tspanの個別位置・書式や混在文字列は保持できません。各行を別textにしてください")
        if tag == "tspan" and (list(node) or set(node.attrib) - {"id"} or any(svg.get_prop(node, key, rules) is not None for key in _STYLE_PROPS)):
            add("tspan-layout", node, "tspanは位置・書式・子要素を持たない単純な行だけに対応します。各行を別textにしてください")
        if tag == "image" and not definition:
            data, _ = svg._load_image_data(node.get("href") or node.get(f"{{{svg.XLINK_NS}}}href") or "")
            try:
                if not data:
                    raise ValueError("base64形式のラスタ画像が必要です")
                with Image.open(io.BytesIO(data)) as image:
                    image.verify()
            except (OSError, ValueError) as exc:
                add("invalid-image", node, str(exc))
            try:
                x, y, width, height = (_number(node.get(key, "0")) for key in ("x", "y", "width", "height"))
                if width <= 0 or height <= 0:
                    add("invalid-image", node, "画像の幅・高さは正の値が必要です")
                elif x <= 0 and y <= 0 and x + width >= viewport[2] and y + height >= viewport[3]:
                    add("large-image", node, "画像がキャンバス全体を覆います。写真か図全体のラスタ化か確認してください", "warning")
            except ValueError:
                pass  # 上の数値検証で報告済み。
        if tag == "linearGradient":
            add("gradient-approximation", node, "グラデーションは平均色の単色で近似します", "warning")
        child_style = dict(inherited)
        for key in (*svg._INHERITABLE_PROPS, "visibility", "fill-opacity"):
            value = svg.get_prop(node, key, rules)
            if value is not None:
                child_style[key] = value
        for child in node:
            walk(child, child_style, hidden, effective_opacity, definition)

    walk(root, {})
    if len(text_nodes) > 1 and all(len("".join(node.itertext()).strip()) == 1 for node in text_nodes):
        add("fragmented-text", root, "全textが1文字ずつに分割されています。視覚上の行にまとめられるか確認してください", "warning")
    return issues


def validate_inputs(no_text: str | Path, text_only: str | Path) -> list[Issue]:
    paths = list(dict.fromkeys((Path(no_text).resolve(), Path(text_only).resolve())))
    issues = [issue for path in paths for issue in validate_svg(path)]
    if len(paths) == 2 and not any(issue.severity == "error" for issue in issues):
        if _viewport(ET.parse(paths[0]).getroot()) != _viewport(ET.parse(paths[1]).getroot()):
            issues.append(Issue("error", "pair-viewport", str(paths[1]), "svg", "ペアSVGのviewBox/キャンバス座標系が一致しません"))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", nargs="+", help="単一SVG、またはno_text/text_onlyペア")
    parser.add_argument("--json", action="store_true", help="構造化された診断を標準出力へ出力")
    args = parser.parse_args()
    if len(args.svg) > 2:
        parser.error("単一SVGまたはペアの2ファイルを指定してください")
    issues = validate_inputs(args.svg[0], args.svg[-1])
    if args.json:
        print(json.dumps({"profile": "generated", "issues": [asdict(issue) for issue in issues]}, ensure_ascii=False, indent=2))
    else:
        for issue in issues:
            print(f"{issue.severity.upper()} [{issue.code}] {issue.file} ({issue.element}): {issue.message}")
        if not issues:
            print("PASS: 生成SVGの入力契約に適合しています(視覚QAは別途必要)")
    return int(any(issue.severity == "error" for issue in issues))


if __name__ == "__main__":
    sys.exit(main())
