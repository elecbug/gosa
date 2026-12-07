import base64
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from gosa import ExamError, generate_exam


class FigureTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.meta = self.root / "metadata.json"
        self.meta.write_text('{"title":"Figures"}', encoding="utf-8")
        self.bank = self.root / "questions.jsonl"
        self.figures = self.root / "images"
        self.figures.mkdir()
        self.name = "관찰 사진.png"
        # Opaque 60 by 30 pixel PNG.
        (self.figures / self.name).write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAADwAAAAeCAIAAAD/+uoYAAAAQElEQVR4nO3OQQ3AIAAAMUDK"
            "DCEaY/Owx5ElrYLOs5/xN+t24AvpinRFuiJdka5IV6Qr0hXpinRFuiJdka5IV14WXwFwtK"
            "AaswAAAABJRU5ErkJggg=="
        ))

    def write_bank(self, *records):
        self.bank.write_text("\n".join(json.dumps(row) for row in records), encoding="utf-8")

    @unittest.skipUnless(shutil.which("pdftohtml"), "Physical image measurements require pdftohtml")
    def test_print_width_order_and_aspect_ratio(self):
        self.write_bank({"prompt": "Compare.", "figures": [
            self.name, {"file": self.name, "width_percent": 40}, {"file": self.name, "width_mm": 20},
        ]})
        style = self.root / "style.json"
        for columns, column_mm in ((1, 176), (2, 83)):
            style.write_text(json.dumps({
                "layout": {"columns": columns}, "figures": {"width_percent": 25},
            }), encoding="utf-8")
            pdf, = generate_exam(self.meta, self.bank, self.root / "exam.pdf",
                                 figures_dir=self.figures, style_path=style)
            data = subprocess.check_output(["pdftohtml", "-xml", "-stdout", "-zoom", "1", str(pdf)],
                                           cwd=self.root)
            images = ET.fromstring(data).findall(".//image")
            self.assertEqual(len(images), 3)
            bottom = 0
            for image, mm in zip(images, (column_mm * 0.25, column_mm * 0.4, 20)):
                width, height, top = (int(image.get(key)) for key in ("width", "height", "top"))
                self.assertAlmostEqual(width, mm * 72 / 25.4, delta=1)
                self.assertAlmostEqual(height, width / 2, delta=1)
                self.assertGreater(top, bottom)
                bottom = top + height

    def test_cli_renders_only_selected_images(self):
        self.write_bank({"prompt": "Look.", "figures": [self.name]},
                        {"prompt": "Unused.", "figures": ["missing.jpg"]})
        pages = self.root / "pages"
        subprocess.run([sys.executable, "-m", "gosa", str(self.meta), str(self.bank),
                        "--figures", str(self.figures), "--range", "1", "--format", "png",
                        "--dpi", "72", "-o", str(pages)], check=True, capture_output=True)
        pictured, = pages.iterdir()
        with self.assertRaisesRegex(ExamError, "missing.jpg"):
            generate_exam(self.meta, self.bank, self.root / "exam.pdf", figures_dir=self.figures)
        with self.assertRaisesRegex(ExamError, "--figures"):
            generate_exam(self.meta, self.bank, self.root / "exam.pdf")
        self.write_bank({"prompt": "Look."})
        plain, = generate_exam(self.meta, self.bank, self.root / "plain", format="png", dpi=72)
        self.assertNotEqual(pictured.read_bytes(), plain.read_bytes())

    def test_bad_figure_references_and_widths_report_bank_line(self):
        output = self.root / "exam.pdf"
        output.write_bytes(b"previous")
        for invalid in ("../escape.png", "/outside.jpg", {"file": self.name, "width_percent": 0},
                        {"file": self.name, "width_mm": True},
                        {"file": self.name, "width_mm": 30, "width_percent": 50}):
            with self.subTest(invalid=invalid):
                self.write_bank({"prompt": "First."}, {"prompt": "Second.", "figures": [invalid]})
                with self.assertRaisesRegex(ExamError, r"questions\.jsonl:2: figures"):
                    generate_exam(self.meta, self.bank, output, figures_dir=self.figures)
                self.assertEqual(output.read_bytes(), b"previous")
