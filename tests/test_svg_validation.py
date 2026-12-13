"""生成入力の拒否・警告と既存入力との互換性を確認する。"""
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from pptx import Presentation

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code"))
import build_pptx
import validate_svg


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        image = io.BytesIO()
        Image.new("RGB", (1, 1), "white").save(image, format="PNG")
        self.href = "data:image/png;base64," + base64.b64encode(image.getvalue()).decode()

    def svg(self, content, name="input.svg", root_attrs=""):
        path = self.folder / name
        path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" {root_attrs}>{content}</svg>', encoding="utf-8")
        return path

    def codes(self, path, severity="error"):
        return {item.code for item in validate_svg.validate_svg(path) if item.severity == severity}

    def test_explicit_invisible_text_is_rejected_including_css_and_ancestors(self):
        examples = [
            '<text x="10" y="30" opacity="0">OCR</text>',
            '<text x="10" y="30" fill-opacity="0">OCR</text>',
            '<text x="10" y="30" fill="none">OCR</text>',
            '<text x="10" y="30" style="visibility:hidden">OCR</text>',
            '<style>.hidden {display:none}</style><text class="hidden" x="10" y="30">OCR</text>',
            '<g opacity="0"><text x="10" y="30">OCR</text></g>',
            '<g style="display:none"><text x="10" y="30" display="inline">OCR</text></g>',
            '<text x="10" y="30" font-size="0">OCR</text>',
        ]
        for content in examples:
            with self.subTest(content=content):
                self.assertIn("invisible-text", self.codes(self.svg(content)))

    def test_positive_text_opacity_is_rejected_as_unrepresentable(self):
        self.assertIn("text-opacity", self.codes(self.svg('<text x="10" y="30" opacity="0.5">Text</text>')))

    def test_ocr_overlay_is_rejected_but_full_canvas_photo_with_visible_text_is_not(self):
        picture = f'<image width="400" height="200" href="{self.href}"/>'
        hidden = self.svg(picture + '<text x="10" y="30" opacity="0">OCR</text>')
        self.assertIn("invisible-text", self.codes(hidden))
        visible = self.svg(picture + '<text x="10" y="30">Photo caption</text>')
        self.assertFalse(self.codes(visible))
        self.assertIn("large-image", self.codes(visible, "warning"))

    def test_fragmentation_is_review_warning_not_rejection(self):
        path = self.svg(''.join(f'<text x="{10 + i * 20}" y="30">{char}</text>' for i, char in enumerate("過剰分割")))
        self.assertFalse(self.codes(path))
        self.assertIn("fragmented-text", self.codes(path, "warning"))

    def test_unsupported_elements_references_and_transforms_fail(self):
        for content in ('<foreignObject/>', '<use href="#x"/>', '<mask/>', '<filter/>',
                        '<rect width="20" height="20" filter="url(#shadow)"/>',
                        '<g transform="translate(5 5)"><text x="10" y="30">Text</text></g>'):
            with self.subTest(content=content):
                self.assertTrue(self.codes(self.svg(content)))

    def test_tspan_custom_layout_and_mixed_content_are_rejected(self):
        for content in ('<text x="10" y="30"><tspan dy="20">Text</tspan></text>',
                        '<text x="10" y="30">Lost<tspan>Text</tspan></text>',
                        '<text x="10" y="30"><tspan fill="red">Text</tspan></text>'):
            with self.subTest(content=content):
                self.assertIn("tspan-layout", self.codes(self.svg(content)))
        simple = self.svg('<text x="10" y="30"><tspan>One</tspan><tspan>Two</tspan></text>')
        self.assertFalse(self.codes(simple))

    def test_malformed_xml_nonfinite_geometry_and_unsupported_css_fail(self):
        path = self.folder / 'invalid.svg'
        path.write_text('<svg>')
        self.assertIn("invalid-svg", self.codes(path))
        self.assertIn("invalid-number", self.codes(self.svg('<rect x="NaN" width="20" height="20"/>')))
        self.assertIn("unsupported-css", self.codes(self.svg('<style>#hidden {opacity:0}</style><text id="hidden" x="10" y="30">OCR</text>')))

    def test_unsupported_paint_css_shorthand_and_nested_tspan_are_not_silently_accepted(self):
        for content, code in (
            ('<text x="10" y="30" fill="rgba(0,0,0,0)">OCR</text>', 'unsupported-paint'),
            ('<text x="10" y="30" style="font:0px sans-serif">OCR</text>', 'unsupported-style'),
            ('<style>text {font:0px sans-serif}</style><text x="10" y="30">OCR</text>', 'unsupported-css'),
            ('<style>text {opacity:0</style><text x="10" y="30">OCR</text>', 'unsupported-css'),
            ('<text x="10" y="30"><tspan><tspan opacity="0">OCR</tspan></tspan></text>', 'tspan-layout'),
            ('<style>tspan {fill:none}</style><text x="10" y="30"><tspan>OCR</tspan></text>', 'tspan-layout'),
        ):
            with self.subTest(content=content):
                self.assertIn(code, self.codes(self.svg(content)))

    def test_native_shapes_and_text_are_accepted(self):
        path = self.svg('<rect x="10" y="10" width="180" height="60" fill="white" stroke="black"/><text x="20" y="40">編集可能な図</text>')
        self.assertFalse(self.codes(path))
        pptx, _ = build_pptx.build(str(path), str(path), 'valid', self.folder / 'out', validation_profile='generated')
        slide = Presentation(pptx).slides[0]
        self.assertEqual(len(slide.shapes), 2)
        self.assertEqual(slide.shapes[1].text, '編集可能な図')

    def test_invalid_generated_input_fails_before_creating_output(self):
        path = self.svg('<text x="10" y="30" opacity="0">OCR</text>')
        destination = self.folder / 'out'
        with self.assertRaises(ValueError):
            build_pptx.build(str(path), str(path), 'bad', destination, validation_profile='generated')
        self.assertFalse(destination.exists())
        completed = subprocess.run([sys.executable, str(ROOT / 'code/build_pptx.py'),
            '--session', 'bad', '--no-text', str(path), '--text-only', str(path),
            '--output-dir', str(destination), '--validation-profile', 'generated'], capture_output=True)
        self.assertEqual(completed.returncode, 1)
        self.assertFalse(destination.exists())

    def test_pair_coordinate_systems_must_match_in_generated_mode(self):
        shapes = self.svg('<rect width="100" height="30"/>', name='shapes.svg')
        text = self.svg('<text x="10" y="30">Text</text>', name='text.svg')
        text.write_text(text.read_text().replace('0 0 400 200', '0 0 800 400'))
        with self.assertRaises(ValueError):
            build_pptx.build(str(shapes), str(text), 'pair', self.folder / 'out', validation_profile='generated')

    def test_legacy_translate_and_existing_sample_remain_convertible(self):
        path = self.svg('<g transform="translate(10 20)"><rect width="100" height="60" fill="white"/><text x="20" y="40">Legacy</text></g>')
        pptx, _ = build_pptx.build(str(path), str(path), 'legacy', self.folder / 'out')
        self.assertTrue(pptx.exists())
        self.assertIn('unsupported-transform', self.codes(ROOT / 'input/test/github-repo-flow.svg'))

    def test_validator_cli_reports_json_and_exit_status(self):
        path = self.svg('<text x="10" y="30" opacity="0">OCR</text>')
        result = subprocess.run([sys.executable, str(ROOT / 'code/validate_svg.py'), str(path), '--json'], capture_output=True,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(result.returncode, 1)
        data = json.loads(result.stdout)
        self.assertTrue(any(item['code'] == 'invisible-text' for item in data['issues']))

    def test_invalid_images_and_inherited_group_css_are_diagnosed(self):
        for content, expected in (
            ('<image width="40" height="20" href="missing.png"/>', 'invalid-image'),
            ('<style>.hidden {fill:none}</style><g class="hidden"><text x="10" y="30">Text</text></g>', 'group-css'),
            ('<rect width="10" height="10" fill="#ffffff00"/>', 'unsupported-paint'),
        ):
            with self.subTest(content=content):
                self.assertIn(expected, self.codes(self.svg(content)))

    def test_matching_pair_is_accepted_and_root_opacity_is_not_ignored(self):
        shapes = self.svg('<rect width="100" height="30"/>', name='shapes.svg')
        texts = self.svg('<text x="10" y="30">Text</text>', name='texts.svg')
        self.assertFalse([i for i in validate_svg.validate_inputs(shapes, texts) if i.severity == 'error'])
        hidden = self.svg('<text x="10" y="30">Text</text>', root_attrs='opacity="0"')
        self.assertIn('invisible-text', self.codes(hidden))


if __name__ == "__main__":
    unittest.main()
