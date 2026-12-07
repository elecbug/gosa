import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from gosa import generate_exam
from gosa.markup import Formatter


class MarkupTests(unittest.TestCase):
    def test_literals_nested_marks_and_latex(self):
        formatter = Formatter(10)
        def parse(value):
            return formatter.text(value, "prompt")
        self.assertEqual(parse(r"\$5 and \$10 for A_B"), "$5 and $10 for A_B")
        self.assertEqual(parse("Costs $5 or $10"), "Costs $5 or $10")
        self.assertEqual(parse("Print <b> #pagebreak()"), "Print <b> #pagebreak()")
        self.assertEqual(parse("<u>label</u>")["parts"], [{"kind": "u", "children": ["label"]}])
        runs = parse(r"**bold *nested*** ~~out~~ `$x$` $\frac{1}{2}$")["parts"]
        self.assertEqual(runs[0], {"kind": "strong", "children": [
            "bold ", {"kind": "em", "children": ["nested"]}]})
        self.assertEqual(runs[2]["kind"], "s")
        self.assertEqual(runs[4], {"kind": "code", "text": "$x$"})
        self.assertIn("<svg", runs[-1]["svg"])
        literal = "    **x** = '$y$'"
        self.assertEqual(parse("```py\n" + literal + "\n```")["parts"],
                         [{"kind": "code_block", "text": literal}])

    @unittest.skipUnless(shutil.which("pdftohtml"), "PDF font inspection requires pdftohtml")
    def test_prompts_use_regular_weight_except_for_explicit_bold(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            meta, bank = root / "form.meta.json", root / "form.questions.jsonl"
            meta.write_text(json.dumps({"title": "Exam", "language": "en"}))
            bank.write_text("\n".join(json.dumps(q) for q in (
                {"prompt": "PlainPrompt"},
                {"prompt": "BeforeMath $x$ AfterMath"},
                {"prompt": "BeforeMark **ExplicitBold**", "subquestions": [{"prompt": "PlainPart"}]},
            )))
            paper, key, _ = generate_exam(meta, bank, root / "bundle", document="bundle")
            for pdf in (paper, key):
                with self.subTest(document=pdf.name):
                    xml = subprocess.check_output(["pdftohtml", "-xml", "-i", "-nomerge", "-stdout", str(pdf)])
                    page = ElementTree.fromstring(xml)
                    printed = set(" ".join(page.itertext()).split())
                    bold = set(" ".join("".join(b.itertext()) for b in page.iter("b")).split())
                    regular = {"PlainPrompt", "BeforeMath", "AfterMath", "BeforeMark", "PlainPart"}
                    self.assertTrue(regular <= printed)
                    self.assertFalse(regular & bold)
                    self.assertTrue({"01", "ExplicitBold"} <= bold)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF inspection requires pdftotext")
    def test_formatted_exam_key_and_png(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            meta, bank = root / "form.meta.json", root / "form.questions.jsonl"
            meta.write_text(json.dumps({"title": "**Algebra**", "subject": "*Physics*",
                "language": "en", "passages": {"id": "**Shared**"}}))
            bank.write_text(json.dumps({"prompt": r"Before $\frac{1}{2}$ after **bold**",
                "passage_id": "id", "blocks": [
                    {"type": "code", "text": "    **literal**"},
                    {"type": "text", "text": "```py\namount = '$x$'\n```"},
                    {"type": "table", "rows": [["*Label*"]]}],
                "answer": "*Private*", "rubric": "**Score**"}))
            paper, key, sheet = generate_exam(meta, bank, root / "bundle", document="bundle")
            def words(pdf):
                xml = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
                return {w.text: w for w in ElementTree.fromstring(xml).findall(".//{*}word")}
            printed = words(paper)
            self.assertTrue({"Algebra", "Physics", "bold", "Shared", "Label", "**literal**", "'$x$'"} <= printed.keys())
            self.assertAlmostEqual(float(printed["Before"].get("yMin")), float(printed["after"].get("yMin")), delta=1)
            self.assertIn("Private", words(key))
            self.assertNotIn("Private", printed.keys() | words(sheet).keys())
            image, = generate_exam(meta, bank, root / "png", format="png", dpi=72)
            self.assertTrue(image.read_bytes().startswith(b"\x89PNG"))
