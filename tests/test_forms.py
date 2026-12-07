import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from gosa import ExamError, check_exam, generate_exam


class FormTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.meta = self.root / "test.meta.json"
        self.bank = self.root / "test.questions.jsonl"
        self.style = self.root / "test.style.json"
        self.meta.write_text(json.dumps({"language": "en"}))
        self.style.write_text(json.dumps({"layout": {"columns": 1}}))

    def questions(self, *records):
        self.bank.write_text("\n".join(json.dumps(q) for q in records), encoding="utf-8")

    def render(self, name, **options):
        return generate_exam(self.meta, self.bank, self.root / name, style_path=self.style, **options)

    def words(self, pdf):
        data = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
        return [{word.text: (float(word.get("xMin")), float(word.get("yMin")))
                 for word in page.findall(".//{*}word")}
                for page in ElementTree.fromstring(data).findall(".//{*}page")]

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_layouts_use_real_width_and_keep_row_order(self):
        for layout in ("auto", "vertical", "horizontal", "two-column"):
            with self.subTest(layout=layout):
                self.questions({"prompt": "Pick", "choice_layout": layout, "choices": ["Alpha", "Beta", "Gamma"]})
                page, = self.words(self.render("layout.pdf")[0])
                a, b, c = [page[k] for k in ("Alpha", "Beta", "Gamma")]
                if layout == "vertical":
                    self.assertLess(a[1], b[1])
                    self.assertLess(b[1], c[1])
                else:
                    self.assertLess(a[0], b[0])
                    self.assertAlmostEqual(a[1], b[1])
                    if layout == "two-column":
                        self.assertGreater(c[1], a[1])
                        self.assertAlmostEqual(c[0], a[0])
                    else:
                        self.assertAlmostEqual(c[1], a[1])
        self.questions({"prompt": "Pick", "choice_layout": "auto", "choices": [
            "First " + "long answer " * 24, "Second " + "long answer " * 20]})
        page, = self.words(self.render("wrapped.pdf")[0])
        self.assertGreater(page["Second"][1], page["First"][1])

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_column_fill_uses_height_or_flows_from_the_left(self):
        questions = [
            {"prompt": "Charge $Q$?", "choices": ["$I t$", "$I/t$"], "min_height_mm": 45},
            {"prompt": "RMS voltage $V$?", "choices": [r"$V_m/2$", r"$\frac{V_m}{\sqrt{2}}$"],
             "min_height_mm": 50},
            {"prompt": "Connection?", "choices": [r"$\Delta$", "$Y$"], "min_height_mm": 35},
        ]
        self.questions(*questions)
        self.style.write_text("{}")
        default, = self.words(self.render("default.pdf")[0])
        self.style.write_text(json.dumps({"layout": {"column_fill": "balanced"}}))
        balanced, = self.words(self.render("balanced.pdf")[0])
        self.assertEqual(default, balanced)
        self.assertLess(balanced["01"][0], balanced["02"][0])
        self.assertEqual(balanced["02"][0], balanced["03"][0])

        self.style.write_text(json.dumps({"layout": {"column_fill": "left-first"}}))
        left, = self.words(self.render("left.pdf")[0])
        self.assertEqual(left["01"][0], left["02"][0])
        self.assertEqual(left["02"][0], left["03"][0])
        self.assertLess(left["01"][1], left["02"][1])
        self.assertLess(left["02"][1], left["03"][1])

        questions[1]["column_break_before"] = True
        self.questions(*questions)
        manual, = self.words(self.render("manual.pdf")[0])
        self.assertEqual(manual, balanced)

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_left_first_continues_in_the_right_column_then_on_the_next_page(self):
        self.questions(*({"prompt": f"Question {i}", "min_height_mm": 96} for i in range(1, 6)))
        self.style.write_text(json.dumps({"layout": {"column_fill": "left-first"}}))
        first, second = self.words(self.render("overflow.pdf")[0])
        self.assertEqual(first["01"][0], first["02"][0])
        self.assertLess(first["02"][0], first["03"][0])
        self.assertEqual(first["03"][0], first["04"][0])
        self.assertEqual(second["05"][0], first["01"][0])

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_mixed_columns_wide_passage_and_minimum_height(self):
        self.meta.write_text(json.dumps({
            "sections": {"part": {"columns": 2, "title": "Section"}},
            "passages": {"shared": {"span_columns": True, "blocks": [{"type": "text", "text": "SharedReading"}]}},
            "language": "en",
        }))
        self.style.write_text(json.dumps({"alignment": {"prompt": "right"}, "show": {"column_divider": True}}))
        self.questions({"section": "part", "prompt": "Left", "passage_id": "shared"},
                       {"section": "part", "prompt": "Right", "column_break_before": True, "passage_id": "shared"},
                       {"section": "part", "prompt": "Spanning", "span_columns": True, "min_height_mm": 35},
                       {"section": "part", "prompt": "Resume"},
                       {"section": "part", "prompt": "Newpage", "page_break_before": True})
        first, second = self.words(self.render("regions.pdf")[0])
        self.assertIn("Newpage", second)
        self.assertLess(first["SharedReading"][1], first["Left"][1])
        self.assertAlmostEqual(first["Left"][1], first["Right"][1], delta=1)
        self.assertLess(first["Left"][0] + 150, first["Right"][0])
        self.assertGreater(first["Spanning"][0], first["Left"][0] + 150)
        self.assertLess(first["Resume"][0], first["Spanning"][0] - 150)
        self.assertGreaterEqual(first["Resume"][1] - first["Spanning"][1], 35 * 72 / 25.4 - 1)

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_matched_forms_nested_answers_and_manifest_replay(self):
        self.questions({"id": "one", "prompt": "Parent", "subquestions": [
            {"prompt": "PartOne", "points": 2, "choices": [{"id": "red", "text": "Red"},
             {"id": "blue", "text": "Blue"}, {"id": "end", "text": "End", "fixed": True}],
             "answer": ["red", "end"]},
            {"prompt": "PartTwo", "points": 3, "answer_lines": 2, "answer": "PrivateAnswer"}]},
            {"id": "two", "prompt": "Other", "choices": ["First", "Second", "Third", "Fourth"],
             "answer": 4, "explanation": "정답 4", "points": 1})
        self.assertEqual(check_exam(self.meta, self.bank)["points"], 6)
        self.assertEqual(len(self.render("forms", forms=3, document="bundle", seed=5, shuffle_choices=True)), 12)

        def content(path):
            return subprocess.check_output(["pdftotext", "-layout", str(path), "-"])

        for label in "ABC":
            with self.subTest(form=label):
                directory = self.root / "forms" / label
                rows = json.loads((directory / "form.manifest.json").read_text())["questions"]
                self.assertEqual([q["id"] for q in rows], ["two", "one"] if label == "B" else ["one", "two"])
                by_id = {q["id"]: q for q in rows}
                self.assertEqual(by_id["two"]["choices"], ["1", "2", "3", "4"])
                self.assertEqual(by_id["one"]["subquestions"][0]["choices"], ["red", "blue", "end"])
                paper = content(directory / "exam.pdf")
                positions = [paper.index(word) for word in (b"First", b"Second", b"Third", b"Fourth")]
                self.assertEqual(positions, sorted(positions))
                key = content(directory / "answer-key.pdf")
                self.assertIn(b"Answer (1), (3)", key)
                self.assertIn(b"Answer (4)", key)
                self.assertIn("정답 4".encode(), key)
                self.assertNotIn("정답 4".encode(), paper)
        b = self.root / "forms" / "B"
        plan = b / "form.manifest.json"
        self.assertIn(b"PrivateAnswer", content(b / "answer-key.pdf"))
        for name in ("exam.pdf", "answer-sheet.pdf"):
            self.assertNotIn(b"PrivateAnswer", content(b / name))
            self.assertIn(b"(b)", content(b / name))
        for path in self.render("replay", manifest_path=plan, document="bundle"):
            self.assertEqual(content(path), content(b / path.name))
        self.assertEqual(check_exam(self.meta, self.bank, manifest_path=plan)["form"], "B")
        recorded = json.loads(plan.read_text())
        recorded["questions"][1]["subquestions"][0]["choices"] = ["blue", "red", "end"]
        historical = self.root / "historical.manifest.json"
        historical.write_text(json.dumps(recorded))
        old_key, = self.render("historical.pdf", manifest_path=historical, document="answer-key")
        self.assertIn(b"Answer (2), (3)", content(old_key))
        self.questions({"prompt": "Changed"})
        with self.assertRaisesRegex(ExamError, "fingerprint"):
            self.render("mismatch.pdf", manifest_path=plan)
        self.assertFalse((self.root / "mismatch.pdf").exists())

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_written_workspace_inheritance_and_overrides_in_print(self):
        records = [
            {"prompt": "Pick", "choices": ["yes", "no"]},
            {"prompt": "Group", "subquestions": [{"prompt": "ChoicePart", "choices": ["yes"]},
                                                 {"prompt": "WrittenPart", "answer_lines": 2}]},
            {"prompt": "Zero", "work_space_mm": 0}, {"prompt": "Custom", "work_space_mm": 12.5},
            {"prompt": "Inherit", "work_space_mm": None}, {"prompt": "End"},
        ]
        # Compare printed positions to the same paper with all additional workspace set to zero.
        self.questions(*(dict(r, work_space_mm=0) for r in records))
        baseline = [self.words(path)[0] for path in self.render("baseline", document="bundle")]
        self.questions(*records)
        for height in (0, 11.5):
            self.style.write_text(json.dumps({"layout": {"columns": 1}, "spacing_mm": {"work_space": height}}))
            output = self.render(f"workspace-{height}", document="bundle")
            expected = {"01": 0, "02": 0, "(a)": 0, "(b)": 0, "03": height, "04": height,
                        "05": height + 12.5, "06": 2 * height + 12.5}
            for path, original in zip(output, baseline):
                with self.subTest(height=height, document=path.name):
                    page, = self.words(path)
                    for label, mm in expected.items():
                        shift = (page[label][1] - original[label][1]) * 25.4 / 72
                        self.assertAlmostEqual(shift, 0 if path.stem == "answer-key" else mm, delta=0.1)

    def test_workspace_override_preserves_old_manifests_and_distinguishes_new_ones(self):
        parts = [{"prompt": "Child"}, {"prompt": "Other", "work_space_mm": 2}]
        self.questions({"prompt": "Parent", "subquestions": parts})
        self.render("forms", forms=1)
        current = self.root / "forms" / "A" / "form.manifest.json"
        plan = json.loads(current.read_text())
        self.assertEqual(plan["version"], 2)
        legacy = self.root / "old.manifest.json"
        # Digest of this same bank produced by the version 1 generator.
        legacy.write_text(json.dumps({
            **plan, "version": 1, "bank_sha256": "0cfbc486deccf2f572b294feae02c50630064a55a6f2a0ede80fe56424b8cef1",
        }))
        self.assertEqual(check_exam(self.meta, self.bank, manifest_path=legacy)["form"], "A")
        parts[0]["work_space_mm"] = 0
        self.questions({"prompt": "Parent", "subquestions": parts})
        with self.assertRaisesRegex(ExamError, "fingerprint"):
            check_exam(self.meta, self.bank, manifest_path=current)

    def test_exact_scores_under_overlapping_quotas(self):
        self.questions(*({"prompt": str(i), "unit": unit, "points": score} for i, (unit, score) in enumerate(
            [("u", 1), ("u", 3), ("v", 2), ("v", 8)])), {"prompt": "unscored"})
        blueprint = self.root / "draw.blueprint.json"
        blueprint.write_text(json.dumps({"quotas": [{"count": 1}, {"count": 1, "match": {"unit": "u"}}]}))
        for seed in range(8):
            report = check_exam(self.meta, self.bank, blueprint_path=blueprint, total_points=11, seed=seed)
            self.assertEqual({q["points"] for q in report["questions"]}, {3, 8})
            self.assertEqual(check_exam(self.meta, self.bank, random_count=2, total_points=5, seed=seed)["points"], 5)
        with self.assertRaisesRegex(ExamError, "no selection"):
            self.render("impossible.pdf", blueprint_path=blueprint, total_points=10)
        self.assertFalse((self.root / "impossible.pdf").exists())

    def test_scoring_and_choice_validation(self):
        for record, message in [
            ({"subquestions": [{"prompt": "Part", "points": 2}], "points": 3}, "sum"),
            ({"choices": [{"id": "2", "text": "X"}, "Y"]}, "duplicate choice"),
            ({"choices": ["A", "B"], "answer": "missing"}, "answer"),
            ({"choices": [{"blocks": [{"type": "image", "file": "gone.png"}]}]}, "figures"),
        ]:
            with self.subTest(message=message):
                self.questions({"prompt": "Parent", **record})
                with self.assertRaisesRegex(ExamError, message):
                    self.render("invalid.pdf")
