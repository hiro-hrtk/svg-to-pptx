"""設計原則の回帰テスト。スナップショットとは独立した期待値を確認する。"""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import ImageFont
from pptx import Presentation

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code"))
import build_pptx
import concat_text
import fit_text
import mapping
from svg_elements import ShapeElem, TextElem


def text(tid, x=20, y=26, **style):
    return TextElem(tid, x, y, style.get("anchor", "start"), style.get("size", 16),
                    style.get("weight", "400"), style.get("fill", "000000"), [tid])


class MappingAndConcatTests(unittest.TestCase):
    def setUp(self):
        self.card = ShapeElem("card", "rect", x=0, y=0, w=100, h=30)

    def test_contained_nearby_and_independent(self):
        items = [text("inside"), text("nearby", y=53), text("solo", x=500)]
        assigned, contained = mapping.build_mapping([self.card], items, {})
        self.assertEqual(assigned, {"inside": "card", "nearby": "card", "solo": None})
        self.assertEqual(contained, {"inside"})
        blocks = concat_text.build_text_blocks(items, assigned, contained, [self.card], {})
        self.assertEqual([(b.paragraphs, b.contained) for b in blocks],
                         [(["inside"], True), (["nearby"], False), (["solo"], False)])

    def test_different_styles_are_not_flattened(self):
        for style in ({"weight": "700"}, {"fill": "FF0000"}, {"size": 18}, {"anchor": "end"}):
            with self.subTest(style=style):
                items = [text("first", y=20), text("second", y=30, **style)]
                blocks = concat_text.build_text_blocks(
                    items, {t.id: "card" for t in items}, {t.id for t in items}, [self.card], {})
                self.assertEqual(len(blocks), 2)
                self.assertEqual((blocks[1].font_weight, blocks[1].fill),
                                 (items[1].font_weight, items[1].fill))

    def test_same_style_still_concatenates(self):
        items = [text("first", y=20), text("second", y=30)]
        blocks = concat_text.build_text_blocks(
            items, {t.id: "card" for t in items}, {t.id for t in items}, [self.card], {})
        self.assertEqual([b.paragraphs for b in blocks], [["first", "second"]])

    def test_distance_boundary_and_image_dimensions(self):
        assigned, _ = mapping.build_mapping([self.card], [text("edge", x=160), text("far", x=160.01)], {})
        self.assertEqual(assigned, {"edge": "card", "far": None})
        for width, height, expected in ((119, 120, None), (120, 119, None), (120, 120, "image")):
            with self.subTest(width=width, height=height):
                image = ShapeElem("image", "image", w=width, h=height)
                assigned, _ = mapping.build_mapping([image], [text("label")], {})
                self.assertEqual(assigned["label"], expected)

    def test_background_exclusion_uses_each_canvas_dimension(self):
        for size, expected in ((89, "background"), (90, None)):
            with self.subTest(size=size):
                background = ShapeElem("background", "rect", w=size, h=size)
                assigned, _ = mapping.build_mapping([background], [text("label")], {}, svg_size=(100, 100))
                self.assertEqual(assigned["label"], expected)

    def test_filled_circle_and_ellipse_are_text_containers(self):
        outer = ShapeElem("outer", "rect", w=200, h=120, fill="FFFFFF")
        for kind in ("circle", "ellipse"):
            with self.subTest(kind=kind):
                node = ShapeElem("node", kind, x=60, y=20, w=80, h=80, fill="21B6B2")
                assigned, contained = mapping.build_mapping(
                    [outer, node], [text("result", x=100, y=62)], {})
                self.assertEqual(assigned["result"], "node")
                self.assertEqual(contained, {"result"})

    def test_unfilled_circle_remains_decorative(self):
        outer = ShapeElem("outer", "rect", w=200, h=120, fill="FFFFFF")
        ring = ShapeElem("ring", "circle", x=60, y=20, w=80, h=80)
        assigned, _ = mapping.build_mapping(
            [outer, ring], [text("result", x=100, y=62)], {})
        self.assertEqual(assigned["result"], "outer")


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.presentation = Presentation()
        self.slide = self.presentation.slides.add_slide(self.presentation.slide_layouts[6])
        self.cm = build_pptx.CoordMapper(400, 200, 4000000, 2000000)

    def place(self, *, anchor="start", contained=False, card=None, paragraphs=None, lines=None):
        block = concat_text.TextBlock("block", card.id if card else None, contained, anchor,
                                      100, 40, 16, "400", "000000", paragraphs or ["label"])
        fit = fit_text.FitResult(16, lines or ["label"], 40, 32 if lines else 16)
        with patch.object(fit_text, "fit_block", return_value=fit):
            box, _ = build_pptx.place_text_block(
                self.slide, block, {card.id: card} if card else {}, self.cm, {})
        return box

    def test_anchor_uses_text_position_and_measured_width(self):
        for anchor, expected_x in (("start", 100), ("middle", 80), ("end", 60)):
            with self.subTest(anchor=anchor):
                box = self.place(anchor=anchor)
                self.assertEqual((box.left, box.top), self.cm.point_emu(expected_x, 40))

    def test_nearby_container_does_not_move_text_or_constrain_width(self):
        card = ShapeElem("card", "rect", x=200, y=10, w=100, h=70)
        self.assertEqual(self.place(card=card).left, self.cm.point_emu(100, 40)[0])

    def test_small_middle_exception_does_not_apply_to_start_or_end(self):
        card = ShapeElem("card", "rect", x=70, y=20, w=100, h=70)
        self.assertEqual(self.place(anchor="middle", contained=True, card=card).left,
                         self.cm.point_emu(74, 40)[0])
        for anchor, x in (("start", 100), ("end", 60)):
            self.assertEqual(self.place(anchor=anchor, contained=True, card=card).left,
                             self.cm.point_emu(x, 40)[0])

    def test_small_container_area_boundary(self):
        for height, x in ((600, 74), (600.01, 80)):
            with self.subTest(height=height):
                card = ShapeElem("card", "rect", x=70, y=20, w=100, h=height)
                box = self.place(anchor="middle", contained=True, card=card)
                self.assertEqual(box.left, self.cm.point_emu(x, 40)[0])

    def test_only_newly_wrapped_contained_line_is_vertically_adjusted(self):
        card = ShapeElem("card", "rect", x=70, y=20, w=100, h=100)
        wrapped = self.place(contained=True, card=card, lines=["la", "bel"])
        self.assertEqual(wrapped.top, self.cm.point_emu(0, 54)[1])
        original_multiline = self.place(contained=True, card=card, paragraphs=["la", "bel"], lines=["la", "bel"])
        self.assertEqual(original_multiline.top, self.cm.point_emu(0, 40)[1])
        self.assertEqual(self.place(card=card, lines=["la", "bel"]).top, self.cm.point_emu(0, 40)[1])

    def test_white_background_only_for_associated_floating_label(self):
        card = ShapeElem("card", "rect", w=200, h=100)
        for contained, related, white in ((False, None, False), (False, card, True), (True, card, False)):
            box = self.place(contained=contained, card=related)
            self.assertEqual(bool(box._element.xpath('./p:spPr/a:solidFill')), white)

    def test_open_path_has_explicit_no_fill_and_zero_opacity_is_preserved(self):
        path = ShapeElem("path", "path", points=[(10, 10), (30, 30)], fill="FF0000", stroke="000000")
        shape = build_pptx.draw_freeform(self.slide, path, self.cm)
        self.assertTrue(shape._element.xpath('./p:spPr/a:noFill'))
        rect = ShapeElem("transparent", "rect", w=20, h=20, fill="FF0000", opacity=0)
        shape = build_pptx.draw_rect(self.slide, rect, self.cm)
        self.assertEqual(shape._element.xpath('./p:spPr/a:solidFill/a:srgbClr/a:alpha')[0].get("val"), "0")


class FontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = build_pptx.load_config()

    def test_long_latin_token_is_not_split_and_cjk_can_wrap(self):
        token = "Embedding"
        width = fit_text.measure_width_px(token, 16, self.config) / 2
        self.assertEqual(fit_text._wrap_paragraph(token, 16, width, self.config), [token])
        lines = fit_text._wrap_paragraph("日本語の折返し", 16, width, self.config)
        self.assertGreater(len(lines), 1)
        self.assertEqual("".join(lines), "日本語の折返し")

    def test_bold_measurement_is_conservative_for_configured_font(self):
        regular = fit_text.measure_width_px("太字 ABC", 16, self.config)
        self.assertGreater(fit_text.measure_width_px("太字 ABC", 16, self.config, bold=True), regular)

    def test_font_settings_do_not_share_measurements(self):
        candidates = [Path('/System/Library/Fonts/Helvetica.ttc'), Path('C:/Windows/Fonts/arial.ttf'),
                      Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')]
        other_path = next((p for p in candidates if p.is_file()), None)
        if other_path is None:
            self.skipTest('比較用の追加フォントがありません')
        other = fit_text.resolve_font_config({'font': {'font_file': str(other_path)}})
        for config in (self.config, other, self.config):
            font = config['font']
            expected = ImageFont.truetype(font['font_file'], 18, index=font['font_file_index']).getlength('ABC 日本語')
            self.assertEqual(fit_text.measure_width_px('ABC 日本語', 18, config), expected)


class NativeOutputTests(unittest.TestCase):
    def test_attribute_fixture_preserves_semantics_and_native_formatting(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "attributes.svg"
            source.write_text('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 240">
<rect x="20" y="20" width="200" height="100" fill="#eeeeee"/>
<text x="40" y="55" font-size="18" fill="#000000">Inside</text>
<text x="225" y="55" font-size="18" fill="#000000">Nearby</text>
<text x="40" y="160" font-size="18" fill="#000000">Normal</text>
<text x="40" y="190" font-size="18" font-weight="bold" fill="#000000">Bold</text>
<text x="160" y="190" font-size="18" font-weight="bold" fill="#ff0000">Bold red</text>
</svg>''', encoding="utf-8")
            pptx, mapping_path = build_pptx.build(str(source), str(source), "attributes", Path(directory),
                                                  validation_profile="generated")
            records = json.loads(mapping_path.read_text(encoding="utf-8"))
            self.assertTrue(next(item for item in records if item["paragraphs"] == ["Inside"])["contained"])
            self.assertFalse(next(item for item in records if item["paragraphs"] == ["Nearby"])["contained"])
            boxes = {shape.text: shape for shape in Presentation(pptx).slides[0].shapes if shape.has_text_frame and shape.text}
            for label, bold, color in (("Normal", False, "000000"), ("Bold", True, "000000"), ("Bold red", True, "FF0000")):
                run = boxes[label].text_frame.paragraphs[0].runs[0]
                self.assertEqual((run.font.bold, str(run.font.color.rgb)), (bold, color))


if __name__ == "__main__":
    unittest.main()
