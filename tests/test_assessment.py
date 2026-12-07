import json
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from gosa import ExamError, check_exam, generate_exam
from gosa.assembly import assemble


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.meta = self.root / "exam.json"
        self.meta.write_text(json.dumps({"title": "Fieldwork", "language": "en",
                                         "passages": {"lab": "SharedObservation"}}))
        self.bank = self.root / "bank.jsonl"
        self.records = [
            {"id": "A", "prompt": "Alpha", "unit": "lab", "passage_id": "lab", "difficulty": "easy",
             "choices": ["Red", "Blue", "Both"], "answer": [1, 2], "points": 2,
             "explanation": "TeacherOnly", "rubric": "GradePrivately"},
            {"id": "B", "prompt": "Beta", "answer": "SecretModel", "points": 3, "answer_lines": 2},
            {"id": "C", "prompt": "Gamma", "passage_id": "lab", "choices": ["Up", "Down"],
             "answer": 2, "points": 2},
            {"prompt": "Delta", "points": 3},
        ]
        self.write_bank()
        self.plan = self.root / "plan.json"
        self.style = self.root / "style.json"
        self.style.write_text('{"layout":{"columns":1}}')

    def write_bank(self):
        self.bank.write_text("\n".join(json.dumps(q) for q in self.records), encoding="utf-8")

    def render(self, name, **kwargs):
        return generate_exam(self.meta, self.bank, self.root / name, style_path=self.style, **kwargs)

    def test_quota_matching_reassigns_broad_slots_and_replays_seed(self):
        self.plan.write_text(json.dumps({"quotas": [{"count": 1, "match": {"type": "choice"}},
                                                   {"count": 1, "match": {"unit": "lab"}}],
                                         "total_points": 4}))
        for seed in range(8):
            report = check_exam(self.meta, self.bank, blueprint_path=self.plan, seed=seed)
            self.assertEqual([q["id"] for q in report["questions"]], ["A", "C"])
            self.assertEqual([r["available"] for r in report["quotas"]], [2, 1])
        report = check_exam(self.meta, self.bank, random_count=3)
        self.assertEqual(report, check_exam(self.meta, self.bank, random_count=3, seed=report["seed"]))

    def test_quota_matches_multiple_units_and_difficulties(self):
        for record, (unit, level) in zip(self.records, [("lab", "easy"), ("field", "hard"),
                                                        ("lab", "medium"), ("studio", "easy")]):
            record.update(unit=unit, difficulty=level)
        self.write_bank()
        match = {"unit": ["lab", "field"], "difficulty": ["easy", "hard", "hard"]}
        for condition, count, expected in [
            (match, 2, {"A", "B"}),
            ({**match, "points": 3, "type": "written"}, 1, {"B"}),
            ({"unit": [], "difficulty": "medium"}, 1, {"C"}),
        ]:
            with self.subTest(match=condition):
                self.plan.write_text(json.dumps({"quotas": [{"count": count, "match": condition}]}))
                report = check_exam(self.meta, self.bank, blueprint_path=self.plan)
                self.assertEqual({q["id"] for q in report["questions"]}, expected)
                self.assertEqual(report["quotas"][0]["available"], count)
        for key, invalid in [("unit", ["lab", " "]), ("difficulty", [{}]), ("type", ["choice"]),
                             ("points", [2])]:
            with self.subTest(key=key):
                self.plan.write_text(json.dumps({"quotas": [{"count": 1, "match": {key: invalid}}]}))
                with self.assertRaisesRegex(ExamError, key):
                    check_exam(self.meta, self.bank, blueprint_path=self.plan)

    def test_zero_or_blank_quota_includes_all_matches(self):
        for data in ({"count": 0}, {}, {"count": None}, {"count": ""}):
            with self.subTest(data=data):
                self.plan.write_text(json.dumps({"quotas": [{**data, "match": {"type": "choice"}}]}))
                report = check_exam(self.meta, self.bank, blueprint_path=self.plan)
                self.assertEqual([q["id"] for q in report["questions"]], ["A", "C"])
                self.assertEqual(report["quotas"][0]["selected"], 2)
        self.plan.write_text(json.dumps({"quotas": [{"match": {"unit": "missing"}}]}))
        report = check_exam(self.meta, self.bank, blueprint_path=self.plan, total_points=0)
        self.assertEqual(report["count"], 0)
        self.assertEqual(report["quotas"][0]["selected"], 0)
        pdf, = self.render("empty.pdf", blueprint_path=self.plan)
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        for invalid in (False, -1, 1.5, "two"):
            self.plan.write_text(json.dumps({"quotas": [{"count": invalid}]}))
            with self.subTest(count=invalid), self.assertRaisesRegex(ExamError, "quota 1: count"):
                check_exam(self.meta, self.bank, blueprint_path=self.plan)
        with self.assertRaisesRegex(ExamError, "random count"):
            check_exam(self.meta, self.bank, random_count=0, total_points=10)

    def test_all_matches_overlap_fixed_quotas_and_count_points_once(self):
        rules = [{"match": {"type": "choice"}}, {"match": {"unit": "lab"}, "count": 0}, {"count": 1}]
        for quotas in (rules, list(reversed(rules))):
            self.plan.write_text(json.dumps({"quotas": quotas}))
            for seed in range(4):
                for target, count in ((4, 2), (7, 3)):
                    report = check_exam(self.meta, self.bank, blueprint_path=self.plan, seed=seed, total_points=target)
                    positions = {q["position"] for q in report["questions"]}
                    self.assertTrue({1, 3}.issubset(positions))
                    self.assertEqual(len(positions), count)
                    self.assertEqual(report["count"], count)
                    self.assertEqual(sum(rule["selected"] for rule in report["quotas"]), count)
                    self.assertEqual(report["points"], target)
            with self.assertRaisesRegex(ExamError, "no selection"):
                check_exam(self.meta, self.bank, blueprint_path=self.plan, total_points=2)
        del self.records[0]["points"]
        self.write_bank()
        with self.assertRaisesRegex(ExamError, "no selection"):
            check_exam(self.meta, self.bank, blueprint_path=self.plan, total_points=7)

    def test_invalid_plans_and_bank_data_fail_before_publication(self):
        self.plan.write_text('{"quotas":[{"count":2,"match":{"type":"choice"}},{"count":1,"match":{"unit":"lab"}}]}')
        with self.assertRaisesRegex(ExamError, "distinct"):
            self.render("out", blueprint_path=self.plan, document="bundle")
        self.assertFalse((self.root / "out").exists())
        with self.assertRaisesRegex(ExamError, "expected 12 points, selected 10"):
            self.render("out", total_points=12)
        self.records[0]["answer"] = [4]
        self.write_bank()
        with self.assertRaisesRegex(ExamError, r"bank.jsonl:1: answer"):
            check_exam(self.meta, self.bank)
        self.records[0]["answer"] = 1
        self.records[1]["id"] = "A"
        self.write_bank()
        with self.assertRaisesRegex(ExamError, "duplicate question id"):
            check_exam(self.meta, self.bank)
        self.records[1]["id"] = "B"
        self.records[2]["passage_id"] = "unknown"
        self.write_bank()
        with self.assertRaisesRegex(ExamError, "unknown passage_id"):
            check_exam(self.meta, self.bank)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF inspection requires pdftotext")
    def test_bundle_uses_same_draw_and_keeps_grading_off_student_copies(self):
        with patch("gosa.assemble", wraps=assemble) as selection:
            exam, key, sheet = self.render("bundle", document="bundle", random_count=4)
            selection.assert_called_once()
        def content(path):
            return subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode()
        paper, answers, blank = map(content, (exam, key, sheet))
        heading = r"(?m)^\s*(\d\d)\s+(Alpha|Beta|Gamma|Delta)"
        mapping = re.findall(heading, paper)
        self.assertEqual(len(mapping), 4)
        self.assertEqual(mapping, re.findall(heading, answers))
        self.assertEqual([n for n, _ in mapping], re.findall(r"(?m)^\s*(\d\d)\b", blank))
        numbers = {name: int(n) for n, name in mapping}
        self.assertEqual(numbers["Gamma"], numbers["Alpha"] + 1)
        self.assertIn(f"[{numbers['Alpha']}–{numbers['Gamma']}]", paper)
        self.assertEqual(paper.count("SharedObservation"), 1)
        for secret in ("TeacherOnly", "GradePrivately", "SecretModel", "[A]", "Not provided"):
            self.assertIn(secret, answers)
            self.assertNotIn(secret, paper + blank)
        self.assertIn("(1), (2)", answers)
        single, = self.render("partial.pdf", question_range="3")
        self.assertIn("[1]", content(single))
        self.assertNotIn("Alpha", content(single))

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF inspection requires pdftotext")
    def test_ordered_blocks_page_break_and_blank_workspace(self):
        self.records = [
            {"prompt": "First", "blocks": [{"type": "text", "text": "Before"},
                                          {"type": "table", "header": True, "rows": [["Cell"], [42]]},
                                          {"type": "math", "latex": r"\frac{1}{2}"},
                                          {"type": "text", "text": "After"}]},
            {"prompt": "Second"}, {"prompt": "Third", "page_break_before": True},
        ]
        def positions(name):
            self.write_bank()
            pdf, = self.render(name)
            raw = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
            return [{w.text: float(w.get("yMin")) for w in p.findall(".//{*}word")}
                    for p in ET.fromstring(raw).findall(".//{*}page")]
        initial = positions("initial.pdf")
        self.records[0]["work_space_mm"] = 25
        modified = positions("spaced.pdf")
        self.assertEqual(len(modified), 2)
        self.assertIn("Third", modified[1])
        y = modified[0]
        self.assertLess(y["Before"], y["Cell"])
        self.assertLess(y["42"], y["After"])
        self.assertAlmostEqual(y["Second"] - initial[0]["Second"], 25 * 72 / 25.4, delta=1)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF inspection requires pdftotext")
    def test_image_can_stay_with_first_choice_at_page_boundary(self):
        self.meta.write_text('{"title":"Layout","language":"en"}')
        self.style.write_text('{"layout":{"columns":1},"margins_mm":{"bottom":95}}')
        (self.root / "marker.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="90" height="45">'
            '<text x="3" y="22" font-family="sans-serif" font-size="14">Marker</text></svg>')
        figure = {"type": "image", "file": "marker.svg"}
        self.records = [{"prompt": "Observe", "choices": ["NextChoice", "LastChoice"],
                         "blocks": [{"type": "text", "text": "Filler row."}] * 14 + [figure]}]

        def pages():
            self.write_bank()
            pdf, = self.render("layout.pdf", figures_dir=self.root)
            raw = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
            return {w.text: i for i, page in enumerate(ET.fromstring(raw).findall(".//{*}page"))
                    for w in page.findall(".//{*}word")}

        # Fonts can shift the precise width at which this pair straddles a page.
        for width in (30, *range(20, 61, 2)):
            figure["width_mm"] = width
            plain = pages()
            if plain["Marker"] != plain["NextChoice"]:
                break
        else:
            self.fail("fixture did not reach a page boundary")
        figure["keep_with_next"] = True
        kept = pages()
        self.assertEqual(kept["Marker"], kept["NextChoice"])

    def test_png_bundle_and_rich_input_errors(self):
        paths = self.render("images", document="bundle", format="png", dpi=72)
        self.assertEqual([p.parent.name for p in paths], ["exam", "answer-key", "answer-sheet"])
        self.assertTrue(all(p.read_bytes().startswith(b"\x89PNG") for p in paths))
        for block in ({"type": "table", "rows": [["A", "B"], [1]]},
                      {"type": "image", "file": "../outside.png"}, {"type": "unknown"}):
            self.records[0]["blocks"] = [block]
            self.write_bank()
            with self.assertRaisesRegex(ExamError, r"bank.jsonl:1: blocks\[0\]"):
                self.render("invalid.pdf")
