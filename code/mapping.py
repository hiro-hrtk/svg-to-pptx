"""マッピング層。TextElem を「所属するShapeElem」に対応付ける。

真の内包(contained)と最近傍フォールバックを区別する(ADR-003)。
コンテナ候補は rect / 塗りつぶしcircle・ellipse / image /
閉じた塗りつぶしpath(角丸矩形等をpathで描画したヘッダー等、ADR-014/030)。
線・開いたpathなどの装飾図形は文字を内包しない前提。
"""
from __future__ import annotations

import math


def _contained_point(px, py, bbox, margin):
    l, t, w, h = bbox
    return (l - margin <= px <= l + w + margin) and (t - margin <= py <= t + h + margin)


def _distance_to_bbox(px, py, bbox):
    l, t, w, h = bbox
    r, b = l + w, t + h
    dx = max(l - px, 0, px - r)
    dy = max(t - py, 0, py - b)
    return math.hypot(dx, dy)


def build_mapping(shapes, texts, config, svg_size=None):
    """
    Returns:
        mapping: {text_id: shape_id or None}
        contained_ids: set of text_id that are truly contained
    """
    mcfg = config.get("mapping", {})
    margin = mcfg.get("containment_margin_px", 2)
    fallback_max = mcfg.get("fallback_max_distance_px", 60)

    small_min_px = mcfg.get("image_container_min_px", 120)

    def _big_enough(s):
        return s.bbox[2] >= small_min_px and s.bbox[3] >= small_min_px

    containers = [
        s for s in shapes
        if s.kind == "rect"
        or (s.kind in ("circle", "ellipse") and s.fill)
        or (s.kind == "image" and _big_enough(s))
        or (s.kind == "path" and s.closed and s.fill and _big_enough(s))
    ]
    # 小さい<image>/<path>(アイコン画像・アイコン形状)はコンテナ候補から除外する(ADR-012/014)。
    # アイコン直下に置かれたキャプションが、本来無関係なアイコンの狭い幅に「内包」判定されて
    # しまい、単語の途中で折り返される事故を防ぐため。
    # 閉じた塗りつぶしpath(角丸矩形をpathで描画したヘッダー等)もコンテナ候補に含める(ADR-014)。
    # 塗りつぶしcircle/ellipseは、小さな結果ノード等の文字コンテナとして扱う(ADR-030)。

    # キャンバス全面を覆う背景矩形は「内包図形」の候補から除外する。
    # 除外しないと、すべてのテキストがこの巨大矩形に内包され(面積最小選択が機能せず)、
    # 本来のフォールバック/floating判定が働かなくなる。
    if svg_size:
        svg_w, svg_h = svg_size
        containers = [
            s for s in containers
            if not (s.bbox[2] >= 0.9 * svg_w and s.bbox[3] >= 0.9 * svg_h)
        ]

    mapping = {}
    contained_ids = set()

    for t in texts:
        # テキストの代表点: x=anchor_x, y=推定top(ベースラインからfont_size分上)
        px = t.x
        py = t.y - t.font_size

        best_shape = None
        best_area = None
        for s in containers:
            if _contained_point(px, py, s.bbox, margin):
                area = s.area
                if best_area is None or area < best_area:
                    best_area = area
                    best_shape = s

        if best_shape is not None:
            mapping[t.id] = best_shape.id
            contained_ids.add(t.id)
            continue

        nearest = None
        nearest_dist = None
        for s in containers:
            d = _distance_to_bbox(px, py, s.bbox)
            if nearest_dist is None or d < nearest_dist:
                nearest_dist = d
                nearest = s

        if nearest is not None and nearest_dist <= fallback_max:
            mapping[t.id] = nearest.id
        else:
            mapping[t.id] = None

    return mapping, contained_ids
