import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from gosa import ExamError, generate_exam
from gosa.bank import read_bank, select_questions


class ExamTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.meta = self.root / "meta.json"
        self.meta.write_text('{"title":"Orbit","language":"en"}', encoding="utf-8")
        self.bank = self.root / "bank.jsonl"
        self.bank.write_text(
            '\n{"prompt":"Cedar"}\n{"prompt":"Birch"}\n\n{"prompt":"Maple"}\n',
            encoding="utf-8",
        )

    def test_range_positions_ignore_blank_lines_and_duplicate_positions(self):
        questions = read_bank(self.bank)
        selected = select_questions(questions, question_range="3,1-2,2")
        self.assertEqual([q["prompt"] for q in selected], ["Cedar", "Birch", "Maple"])
        for invalid in ("0", "3-1", "1-4", "1,", "two"):
            with self.subTest(invalid=invalid), self.assertRaises(ExamError):
                select_questions(questions, question_range=invalid)

    def test_random_selection_is_repeatable_and_distinct(self):
        questions = read_bank(self.bank)
        sample = select_questions(questions, random_count=2, seed=19)
        self.assertEqual(sample, select_questions(questions, random_count=2, seed=19))
        self.assertEqual(len({q["prompt"] for q in sample}), 2)
        for options in ({"seed": 0}, {"random_count": 4}, {"random_count": 0},
                        {"random_count": 1, "question_range": "1"}):
            with self.subTest(options=options), self.assertRaises(ExamError):
                select_questions(questions, **options)

    def test_bank_error_reports_physical_line_and_preserves_previous_output(self):
        with self.bank.open("a", encoding="utf-8") as stream:
            stream.write('{"prompt":"Bad","choices":"one"}\n')
        target = self.root / "exam.pdf"
        target.write_bytes(b"previous paper")
        with self.assertRaisesRegex(ExamError, r"bank\.jsonl:6: choices"):
            generate_exam(self.meta, self.bank, target)
        self.assertEqual(target.read_bytes(), b"previous paper")

    def test_single_page_png_and_pdf(self):
        directory = self.root / "pages"
        directory.mkdir()
        pages = generate_exam(self.meta, self.bank, directory, format="png", dpi=72)
        self.assertEqual([p.name for p in pages], ["page-001.png"])
        data = pages[0].read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", data[16:24]), (595, 842))
        with self.assertRaisesRegex(ExamError, "new or empty directory"):
            generate_exam(self.meta, self.bank, directory, format="png")
        self.assertEqual(pages[0].read_bytes(), data)
        pdf, = generate_exam(self.meta, self.bank, self.root / "exam.pdf")
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF content check requires pdftotext")
    def test_number_and_points_follow_prompt_line_breaks(self):
        self.meta.write_text('{"title":"과학"}', encoding="utf-8")
        prompt = "다음 중 " + "관찰한 내용을 바탕으로 " * 6 + "고르시오."
        self.bank.write_text(json.dumps({"prompt": prompt, "points": 2}), encoding="utf-8")
        pdf, = generate_exam(self.meta, self.bank, self.root / "wrapped.pdf")
        lines = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"]).decode().splitlines()
        first = next(i for i, line in enumerate(lines) if line.lstrip().startswith("01"))
        last = next(i for i, line in enumerate(lines) if "(2점)" in line)
        self.assertRegex(lines[first], r"01\s+다음 중")
        self.assertGreater(last, first)
        self.assertRegex(lines[last].strip(), r"오\.\s+\(2점\)$")

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF content check requires pdftotext")
    def test_long_passage_reaches_last_page_in_both_formats(self):
        passage = "\n".join(f"Observation {i:03d}" for i in range(220))
        self.bank.write_text(json.dumps({"prompt": "Read #pagebreak().", "passage": passage}),
                             encoding="utf-8")
        pdf, = generate_exam(self.meta, self.bank, self.root / "long.pdf")
        extracted = subprocess.check_output(["pdftotext", "-raw", str(pdf), "-"]).decode()
        pdf_pages = extracted.rstrip("\f").split("\f")
        self.assertGreater(len(pdf_pages), 1)
        self.assertIn("#pagebreak()", pdf_pages[0])
        self.assertIn("Observation 000", pdf_pages[0])
        self.assertIn("Observation 219", pdf_pages[-1])
        self.assertEqual(extracted.count("Observation "), 220)
        pages = generate_exam(self.meta, self.bank, self.root / "long-png", format="png", dpi=72)
        self.assertEqual(len(pages), len(pdf_pages))


if __name__ == "__main__":
    unittest.main()
