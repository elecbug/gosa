import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from itertools import product
from pathlib import Path

from gosa import ExamError, generate_exam
from gosa.style import DEFAULT_STYLE, resolve_style


class StyleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.style = self.root / "style.json"
        self.meta = self.root / "meta.json"
        self.meta.write_text(json.dumps({
            "title": "Orbit", "subject": "Physics", "organization": "Hanbit",
            "date": "June", "duration_minutes": 45, "instructions": "Explain.",
            "language": "en", "candidate_fields": ["Name", "ID", "Class"],
        }), encoding="utf-8")
        self.bank = self.root / "bank.jsonl"
        self.bank.write_text("\n".join(json.dumps({"prompt": prompt, "points": 17})
                                       for prompt in ("Cedar", "Birch", "Maple", "Oak")),
                             encoding="utf-8")

    def pdf_words(self, style, document="exam"):
        self.style.write_text(json.dumps(style), encoding="utf-8")
        pdf, = generate_exam(self.meta, self.bank, self.root / "paper.pdf", style_path=self.style,
                             document=document)
        xml = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
        return ET.fromstring(xml).findall(".//{*}word")

    @unittest.skipUnless(shutil.which("pdftohtml"), "PDF font inspection requires pdftohtml")
    def test_independent_text_styles_across_documents(self):
        self.bank.write_text(json.dumps({
            "prompt": "Cedar", "choices": ["Willow", "Maple"], "answer": 1, "explanation": "Autumn",
            "blocks": [{"type": "code", "text": "print(x)"}, {"type": "table", "rows": [["Column"]]}],
        }))
        self.style.write_text(json.dumps({
            "font_family": {"body": "Libertinus Serif", "title": "body", "choices": "mono"},
            "font_size_pt": {"candidate_fields": 14, "question_number": 16, "choice_number": 13, "choices": 12,
                             "explanation": 15, "code": 11, "table": 8, "prompt": 17},
            "font_weight": {"candidate_fields": 700, "title": 400}, "font_style": {"candidate_fields": "italic"},
            "font_color": {"candidate_fields": "#993366", "choices": "accent", "question_number": "#112233"},
            "stroke_pt": dict.fromkeys(DEFAULT_STYLE["stroke_pt"], 0),
        }))
        files = generate_exam(self.meta, self.bank, self.root / "bundle", document="bundle", style_path=self.style)
        for kind, path in zip(("exam", "key", "sheet"), files):
            with self.subTest(kind=kind):
                xml = subprocess.check_output(["pdftohtml", "-zoom", "1", "-xml", "-i", "-nomerge", "-stdout", str(path)])
                root = ET.fromstring(xml)
                fonts = {font.get("id"): font for font in root.iter("fontspec")}
                elements = {word: node for node in root.iter("text") for word in "".join(node.itertext()).split()}
                def font(word):
                    return fonts[elements[word].get("font")]

                self.assertIsNone(elements["Orbit"].find(".//b"))
                self.assertEqual(font("01").get("size"), "16")
                self.assertEqual(font("01").get("color"), "#112233")
                self.assertEqual(font("(1)").get("size"), "13")
                if kind != "key":
                    self.assertEqual(font("Name").get("size"), "14")
                    self.assertIn("LibertinusSerif", font("Name").get("family"))
                    self.assertEqual(font("Name").get("color"), "#993366")
                    self.assertIsNotNone(elements["Name"].find(".//b"))
                    self.assertIsNotNone(elements["Name"].find(".//i"))
                if kind != "sheet":
                    self.assertEqual(font("Cedar").get("size"), "17")
                if kind == "exam":
                    self.assertEqual(font("print(x)").get("size"), "11")
                    self.assertEqual(font("Column").get("size"), "8")
                    self.assertEqual(font("Willow").get("size"), "12")
                    self.assertEqual(font("Willow").get("color"), DEFAULT_STYLE["colors"]["accent"])
                if kind == "key":
                    self.assertEqual(font("Autumn").get("size"), "15")

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_field_gaps_tracking_and_automatic_choice_layout(self):
        self.bank.write_text(json.dumps({"prompt": "Cedar", "choices": ["Willow", "Spruce", "Maple"]}))
        base = {"layout": {"choice_layout": "auto"}}
        before = {w.text: w for w in self.pdf_words(base)}
        after = {w.text: w for w in self.pdf_words({
            **base, "font_size_pt": {"choices": 26}, "tracking_pt": {"prompt": 0.5},
            "spacing_mm": {"candidate_row_gap": 6.5, "candidate_column_gap": 10, "header_bottom": 7},
        })}
        def delta(word, key):
            return float(after[word].get(key)) - float(before[word].get(key))

        mm = 72 / 25.4
        self.assertAlmostEqual(delta("ID", "xMin"), 2 * mm, delta=0.1)
        self.assertAlmostEqual(delta("Class", "yMin"), 4 * mm, delta=0.1)
        self.assertAlmostEqual(delta("Cedar", "yMin"), 6 * mm, delta=0.1)
        self.assertAlmostEqual(delta("Cedar", "xMax"), 2, delta=0.1)
        self.assertEqual(before["Willow"].get("yMin"), before["Maple"].get("yMin"))
        self.assertLess(float(after["Willow"].get("yMin")), float(after["Maple"].get("yMin")))

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_unit_and_difficulty_above_each_prompt(self):
        questions = [{"prompt": "Cedar", "unit": "Trees", "difficulty": "Easy",
                      "subquestions": [{"prompt": "Birch", "difficulty": "Hard"}]},
                     {"prompt": "Maple"}]
        self.bank.write_text("\n".join(json.dumps(q) for q in questions), encoding="utf-8")
        style = {"layout": {"columns": 1}}
        baseline = self.pdf_words(style)
        for unit, difficulty in product((False, True), repeat=2):
            with self.subTest(unit=unit, difficulty=difficulty):
                words = self.pdf_words({**style, "show": {"unit": unit, "difficulty": difficulty}})
                labels = [w.text for w in words]
                self.assertEqual(labels.count("Unit:"), int(unit))
                self.assertEqual(labels.count("Difficulty:"), 2 * int(difficulty))
                top = {w.text: float(w.attrib["yMin"]) for w in words}
                for enabled, value, prompt in [(unit, "Trees", "Cedar"), (difficulty, "Easy", "Cedar"),
                                               (difficulty, "Hard", "Birch")]:
                    if enabled:
                        self.assertLess(top[value], top[prompt])
                        self.assertLess(top[prompt] - top[value], 25)
                    else:
                        self.assertNotIn(value, top)
                if unit and difficulty:
                    self.assertEqual(top["Trees"], top["Easy"])
                if not unit and not difficulty:
                    self.assertEqual([(w.text, w.attrib) for w in words], [(w.text, w.attrib) for w in baseline])

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_independent_header_and_footer_alignment(self):
        mm = 72 / 25.4
        anchors = {"left": 25 * mm, "right": (210 - 13) * mm, "center": 111 * mm}

        def check_anchor(words, mode):
            start = min(float(w.get("xMin")) for w in words)
            end = max(float(w.get("xMax")) for w in words)
            position = {"left": start, "center": (start + end) / 2, "right": end}[mode]
            self.assertAlmostEqual(position, anchors[mode], delta=0.5)

        for first, second in product(anchors, repeat=2):
            with self.subTest(first=first, second=second):
                words = self.pdf_words({"margins_mm": {"left": 25, "right": 13}, "alignment": {
                    "organization": first, "date": second, "footer_subject": first, "page_numbers": second,
                }})
                org = next(w for w in words if w.text == "Hanbit")
                date = next(w for w in words if w.text == "June")
                footer = [w for w in words if float(w.get("yMin")) > 780]
                subject = next(w for w in footer if w.text == "Physics")
                numbers = [w for w in footer if w.text in ("1", "/")]
                self.assertEqual(len(numbers), 3)
                for a, b in (([org], [date]), ([subject], numbers)):
                    check_anchor(a, first)
                    check_anchor(b, second)
                    if first == second:
                        self.assertLess(float(a[0].get("yMax")), float(b[0].get("yMin")))
                    else:
                        self.assertAlmostEqual(float(a[0].get("yMin")), float(b[0].get("yMin")), delta=0.1)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_aligned_metadata_with_long_or_hidden_neighbors(self):
        meta = json.loads(self.meta.read_text())
        meta.update({"organization": "Institute " * 14 + "Campus", "instructions": "Read carefully. " * 18 + "Finish",
                     "sections": {"science": {"title": "Measurements"}}})
        self.meta.write_text(json.dumps(meta))
        self.bank.write_text(json.dumps({"section": "science", "prompt": "Pick one."}))
        style = {"show": {"subject": False}, "alignment": {
            "date": "center", "page_numbers": "center", "exam_details": "right", "instructions": "right",
            "candidate_fields": "right", "document_label": "right", "section_title": "right",
        }}
        for document in ("exam", "answer-key", "answer-sheet"):
            with self.subTest(document=document):
                words = {w.text: w for w in self.pdf_words(style, document)}
                self.assertGreater(float(words["June"].get("yMin")), float(words["Campus"].get("yMax")))
                for label in ("June", "/"):
                    mid = (float(words[label].get("xMin")) + float(words[label].get("xMax"))) / 2
                    self.assertAlmostEqual(mid, 105 * 72 / 25.4, delta=0.5)
                right_edge = (210 - 17) * 72 / 25.4
                for label in ("min", "Measurements"):
                    self.assertAlmostEqual(float(words[label].get("xMax")), right_edge, delta=0.5)
                if document == "exam":
                    self.assertAlmostEqual(float(words["Finish"].get("xMax")), right_edge - 3 * 72 / 25.4, delta=0.5)
                else:
                    last = "key" if document == "answer-key" else "sheet"
                    self.assertAlmostEqual(float(words[last].get("xMax")), right_edge, delta=0.5)
                if document != "answer-key":
                    self.assertAlmostEqual(float(words["Class"].get("xMin")), float(words["ID"].get("xMin")))

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF numbering check requires pdftotext")
    def test_question_number_styles_match_across_documents(self):
        for kind, first, last in (("padded", "01", "04"), ("plain", "1", "4"),
                                  ("parenthesized", "(1)", "(4)"), ("circled", "①", "④"),
                                  ("dotted", "1.", "4.")):
            for document in ("exam", "answer-key", "answer-sheet"):
                with self.subTest(kind=kind, document=document):
                    style = {"layout": {"question_number_style": kind},
                             "show": {"page_numbers": False, "question_count": False}}
                    words = [w.text for w in self.pdf_words(style, document)]
                    self.assertIn(first, words)
                    self.assertIn(last, words)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF numbering check requires pdftotext")
    def test_choice_number_styles_match_exam_key_and_sheet(self):
        choices = ["Red", "Blue", "Green"]
        self.bank.write_text(json.dumps({"prompt": "Pick", "choices": choices, "answer": [1, 3]}))
        for kind, labels in ((None, ["(1)", "(2)", "(3)"]), ("padded", ["01", "02", "03"]),
                             ("circled", ["①", "②", "③"]), ("plain", ["1", "2", "3"]),
                             ("dotted", ["1.", "2.", "3."])):
            with self.subTest(kind=kind):
                layout = {"question_number_style": "dotted", "choice_layout": "auto"}
                if kind:
                    layout["choice_number_style"] = kind
                self.style.write_text(json.dumps({"layout": layout}))
                files = generate_exam(self.meta, self.bank, self.root / (kind or "default"), style_path=self.style,
                                      document="bundle")
                exam, key, sheet = [" ".join(subprocess.check_output(
                    ["pdftotext", "-layout", str(path), "-"]).decode().split()) for path in files]
                self.assertIn("1. Pick", exam)
                for label, choice in zip(labels, choices):
                    self.assertIn(f"{label} {choice}", exam)
                self.assertIn("1. Pick", key)
                self.assertIn(f"Answer {labels[0]}, {labels[2]}", key)
                self.assertIn("1. " + " ".join(labels), sheet)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF numbering check requires pdftotext")
    def test_circled_question_numbers_past_unicode_range(self):
        self.bank.write_text("\n".join(json.dumps({"prompt": f"Item{i}", "answer_lines": 0})
                                      for i in range(1, 101)), encoding="utf-8")
        words = {w.text: w for w in self.pdf_words({"layout": {"question_number_style": "circled"}})}
        for marker in ("①", "⑳", "㉑", "㉟", "㊱", "㊿", "51", "100"):
            self.assertIn(marker, words)
        for number in ("51", "100"):
            label, prompt = words[number], words["Item" + number]
            self.assertLess(float(label.get("xMax")), float(prompt.get("xMin")))
            self.assertLess(float(label.get("yMax")) - float(label.get("yMin")),
                            float(prompt.get("yMax")) - float(prompt.get("yMin")))

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_candidate_field_columns_and_position_in_print(self):
        labels = ["Name", "ID", "Class", "Group", "Seat"]
        meta = json.loads(self.meta.read_text(encoding="utf-8"))
        self.meta.write_text(json.dumps({**meta, "candidate_fields": labels}), encoding="utf-8")
        for document, position, columns in (("exam", "top", 1), ("exam", "top", 3),
                                             ("exam", "bottom", 3), ("answer-sheet", "bottom", 4)):
            with self.subTest(document=document, position=position, columns=columns):
                layout = {"columns": 2, "candidate_fields_position": position, "candidate_fields_columns": columns}
                words = {w.text: w for w in self.pdf_words({"layout": layout}, document)}
                xs = [float(words[k].get("xMin")) for k in labels]
                ys = [float(words[k].get("yMin")) for k in labels]
                self.assertEqual(len(set(xs)), columns)
                for i in range(1, len(labels)):
                    if i % columns:
                        self.assertGreater(xs[i], xs[i - 1])
                        self.assertAlmostEqual(ys[i], ys[i - 1], delta=0.1)
                    else:
                        self.assertAlmostEqual(xs[i], xs[0], delta=0.1)
                        self.assertGreater(ys[i], ys[i - 1])
                if position == "bottom":
                    self.assertGreater(ys[0], 650)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_candidate_fields_top_spacing(self):
        def positions(style, document):
            return {w.text: float(w.get("yMin")) * 25.4 / 72 for w in self.pdf_words(style, document)}

        spaced = {"spacing_mm": {"candidate_fields_top": 8.25}}
        for document in ("exam", "answer-sheet"):
            with self.subTest(document=document):
                original = positions({}, document)
                zero = positions({"spacing_mm": {"candidate_fields_top": 0}}, document)
                moved = positions(spaced, document)
                self.assertEqual(moved["min"], zero["min"])
                for label in ("Name", "Class", "01"):
                    self.assertAlmostEqual(original[label] - zero[label], 2.5, delta=0.05)
                    self.assertAlmostEqual(moved[label] - zero[label], 8.25, delta=0.05)
        hidden = {"show": {"candidate_fields": False}}
        self.assertEqual(positions(hidden, "exam"), positions({**hidden, **spaced}, "exam"))
        self.assertEqual(positions({}, "answer-key"), positions(spaced, "answer-key"))

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF content check requires pdftotext")
    def test_empty_bank_prints_only_the_configured_form(self):
        self.bank.write_text("\n \n", encoding="utf-8")
        style = {"layout": {"candidate_fields_position": "bottom"},
                 "show": {"column_divider": True}}
        words = {w.text: w for w in self.pdf_words(style)}
        self.assertTrue({"Orbit", "Explain.", "Name", "0", "questions"} <= words.keys())
        self.assertGreater(float(words["Name"].get("yMin")), 700)
        self.assertNotIn("01", words)
        page, = generate_exam(self.meta, self.bank, self.root / "divided",
                              format="png", dpi=72, style_path=self.style)
        style["show"]["column_divider"] = False
        self.style.write_text(json.dumps(style), encoding="utf-8")
        plain, = generate_exam(self.meta, self.bank, self.root / "plain",
                               format="png", dpi=72, style_path=self.style)
        self.assertNotEqual(page.read_bytes(), plain.read_bytes())

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_style_controls_printed_geometry(self):
        original = {w.text: w for w in self.pdf_words({})}
        modified = {w.text: w for w in self.pdf_words({
            "margins_mm": {"left": 25, "right": 21, "top": 25},
            "spacing_mm": {"columns": 12, "questions": 15},
            "alignment": {"title": "center", "prompt": "right"},
            "show": {"points": False},
        })}

        def coord(word, key):
            return float(modified[word].get(key))

        pt = 72 / 25.4
        self.assertAlmostEqual(coord("Hanbit", "xMin"), 25 * pt, delta=0.5)
        self.assertAlmostEqual(coord("Orbit", "yMin") - float(original["Orbit"].get("yMin")),
                               8 * pt, delta=0.5)
        title_center = (coord("Orbit", "xMin") + coord("Orbit", "xMax")) / 2
        self.assertAlmostEqual(title_center, (25 + 210 - 21) / 2 * pt, delta=1)
        self.assertAlmostEqual(coord("Maple", "xMax"), (210 - 21) * pt, delta=0.5)
        body_center = (25 + 210 - 21) / 2 * pt
        self.assertAlmostEqual(body_center - coord("Cedar", "xMax"), 6 * pt, delta=0.5)
        old_gap = float(original["Birch"].get("yMin")) - float(original["Cedar"].get("yMin"))
        self.assertAlmostEqual(coord("Birch", "yMin") - coord("Cedar", "yMin") - old_gap,
                               9 * pt, delta=0.5)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF content check requires pdftotext")
    def test_fields_can_be_hidden_independently(self):
        markers = {
            "title": "Orbit", "subject": "Physics", "organization": "Hanbit",
            "date": "June", "duration_minutes": "min", "instructions": "Explain.",
            "question_count": "questions", "candidate_fields": "Name", "page_numbers": "/", "points": "pts)",
        }
        default = [w.text for w in self.pdf_words({})]
        self.assertEqual(default.count("Physics"), 2)
        for field, marker in markers.items():
            with self.subTest(field=field):
                words = [w.text for w in self.pdf_words({"show": {field: False}})]
                self.assertNotIn(marker, words)
                self.assertTrue((set(markers.values()) - {marker}) <= set(words))
        hidden = [w.text for w in self.pdf_words({"show": dict.fromkeys(markers, False)})]
        self.assertTrue(set(markers.values()).isdisjoint(hidden))
        self.assertIn("Cedar", hidden)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF content check requires pdftotext")
    def test_candidate_fields_are_opt_in_and_ordered(self):
        words = {w.text: w for w in self.pdf_words({})}
        self.assertLess(float(words["Name"].get("xMin")), float(words["ID"].get("xMin")))
        self.assertAlmostEqual(float(words["Name"].get("yMin")), float(words["ID"].get("yMin")))
        self.assertGreater(float(words["Class"].get("yMin")), float(words["ID"].get("yMin")))
        hidden = [w.text for w in self.pdf_words({"show": {"candidate_fields": False}})]
        self.assertTrue({"Name", "ID", "Class"}.isdisjoint(hidden))
        meta = json.loads(self.meta.read_text(encoding="utf-8"))
        del meta["candidate_fields"]
        for optional in ({}, {"candidate_fields": []}):
            self.meta.write_text(json.dumps({**meta, **optional}), encoding="utf-8")
            self.assertEqual(hidden, [w.text for w in self.pdf_words({})])
        for invalid in ("Name", ["ID", " "], [17]):
            with self.subTest(invalid=invalid):
                self.meta.write_text(json.dumps({**meta, "candidate_fields": invalid}), encoding="utf-8")
                with self.assertRaisesRegex(ExamError, "candidate_fields"):
                    self.pdf_words({})

    def test_cli_hidden_answer_lines_match_question_without_writing_space(self):
        question = {"prompt": "Cedar", "points": 17, "answer_lines": 100}
        self.bank.write_text(json.dumps(question), encoding="utf-8")
        self.style.write_text('{"show":{"answer_lines":false}}', encoding="utf-8")
        output = self.root / "hidden"
        subprocess.run([sys.executable, "-m", "gosa", str(self.meta), str(self.bank),
                        "--format", "png", "--dpi", "72", "--style", str(self.style),
                        "-o", str(output)], check=True, capture_output=True)
        visible = generate_exam(self.meta, self.bank, self.root / "visible", format="png", dpi=72)
        self.assertGreater(len(visible), 1)
        del question["answer_lines"]
        self.bank.write_text(json.dumps(question), encoding="utf-8")
        expected, = generate_exam(self.meta, self.bank, self.root / "plain", format="png", dpi=72)
        hidden, = output.iterdir()
        self.assertEqual(hidden.read_bytes(), expected.read_bytes())

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_bottom_fields_are_reserved_once_on_the_first_page(self):
        self.bank.write_text("\n".join(json.dumps({"prompt": f"Prompt{i}."}) for i in range(150)),
                             encoding="utf-8")
        style = {"layout": {"candidate_fields_position": "bottom"}, "show": {"column_divider": True},
                 "spacing_mm": {"candidate_fields_top": 20}}
        self.pdf_words(style)
        data = subprocess.check_output(["pdftotext", "-bbox", str(self.root / "paper.pdf"), "-"])
        pages = ET.fromstring(data).findall(".//{*}page")
        self.assertGreater(len(pages), 1)
        words = pages[0].findall(".//{*}word")
        name = next(w for w in words if w.text == "Name")
        self.assertGreater(float(name.get("yMin")), 700)
        last_prompt = max(float(w.get("yMax")) for w in words if w.text.startswith("Prompt"))
        self.assertGreaterEqual(float(name.get("yMin")) - last_prompt, 20 * 72 / 25.4 - 1)
        self.assertFalse(any(w.text == "Name" for page in pages[1:] for w in page.findall(".//{*}word")))
        style["show"]["candidate_fields"] = False
        self.assertNotIn("Name", [w.text for w in self.pdf_words(style)])

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF coordinates require pdftotext")
    def test_single_column_uses_full_width_and_ignores_divider(self):
        style = {"layout": {"columns": 1}, "alignment": {"prompt": "right"}}
        words = self.pdf_words(style)
        scores = [w for w in words if w.text == "pts)"]
        self.assertEqual(len(scores), 4)
        for word in scores:
            self.assertAlmostEqual(float(word.get("xMax")), (210 - 17) * 72 / 25.4, delta=0.5)
        by_text = {w.text: w for w in words}
        rows = [float(by_text[q].get("yMin")) for q in ("Cedar", "Birch", "Maple", "Oak")]
        self.assertEqual(rows, sorted(set(rows)))
        images = []
        for flag in (False, True):
            style["show"] = {"column_divider": flag}
            self.style.write_text(json.dumps(style), encoding="utf-8")
            page, = generate_exam(self.meta, self.bank, self.root / str(flag), format="png",
                                  dpi=72, style_path=self.style)
            images.append(page.read_bytes())
        self.assertEqual(*images)

    @unittest.skipUnless(shutil.which("pdftoppm"), "PDF raster comparison requires pdftoppm")
    def test_divider_stays_inside_question_area_across_pages(self):
        self.bank.write_text(json.dumps({"prompt": "Cedar", "answer_lines": 120}), encoding="utf-8")
        papers = []
        for flag in (False, True):
            self.style.write_text(json.dumps({"show": {"column_divider": flag}}), encoding="utf-8")
            pdf, = generate_exam(self.meta, self.bank, self.root / f"{flag}.pdf", style_path=self.style)
            papers.append(pdf)
        for page in ("1", "2"):
            rasters = []
            for pdf in papers:
                image = subprocess.check_output(["pdftoppm", "-gray", "-r", "72", "-singlefile",
                                                 "-f", page, "-l", page, str(pdf)])
                _, dimensions, _, pixels = image.split(b"\n", 3)
                width, height = map(int, dimensions.split())
                rasters.append(pixels)
            changed = [divmod(i, width) for i, (a, b) in enumerate(zip(*rasters)) if a != b]
            self.assertTrue(changed)
            self.assertTrue(all(abs(x - width / 2) < 2 for y, x in changed))
            start, end = changed[0][0], changed[-1][0]
            if page == "1":
                self.assertGreater(start, 120)  # Below the header.
            else:
                self.assertAlmostEqual(start, 17 * 72 / 25.4, delta=2)
            self.assertAlmostEqual(end, height - 19 * 72 / 25.4, delta=2)

    def test_invalid_styles_preserve_existing_files(self):
        self.assertEqual(resolve_style(DEFAULT_STYLE), DEFAULT_STYLE)
        pdf = self.root / "paper.pdf"
        pdf.write_bytes(b"previous")
        for invalid, field in [
            ({"layout": {"columns": True}}, "layout.columns"),
            ({"layout": {"columns": 3}}, "layout.columns"),
            ({"layout": {"column_fill": "right-first"}}, "layout.column_fill"),
            ({"show": {"points": 0}}, "show.points"),
            ({"show": {"dates": True}}, "show.dates"),
            ({"alignment": {"title": "diagonal"}}, "alignment.title"),
            ({"alignment": {"page_numbers": "justify"}}, "alignment.page_numbers"),
            ({"font_size_pt": {"title": 0}}, "font_size_pt.title"),
            ({"font_size_pt": {"choices": -2}}, "font_size_pt.choices"),
            ({"font_family": {"body": "body"}}, "font_family.body"),
            ({"font_family": {"prompt": " "}}, "font_family.prompt"),
            ({"font_family": {"title": 123}}, "font_family.title"),
            ({"font_weight": {"title": 550}}, "font_weight.title"),
            ({"font_style": {"candidate_fields": "bold"}}, "font_style.candidate_fields"),
            ({"font_color": {"answer": "blue"}}, "font_color.answer"),
            ({"tracking_pt": {"body": True}}, "tracking_pt.body"),
            ({"typography": {"leading_em": -1}}, "typography.leading_em"),
            ({"stroke_pt": {"table": -0.5}}, "stroke_pt.table"),
            ({"spacing_mm": {"candidate_column_gap": 176}}, "spacing_mm.candidate_column_gap"),
            ({"colors": {"accent": "blue"}}, "colors.accent"),
            ({"layout": {"candidate_fields_columns": 0}}, "layout.candidate_fields_columns"),
            ({"layout": {"question_number_style": "oval"}}, "layout.question_number_style"),
            ({"layout": {"choice_number_style": "oval"}}, "layout.choice_number_style"),
            ({"layout": {"candidate_fields_columns": 1.5}}, "layout.candidate_fields_columns"),
            ({"layout": {"candidate_fields_columns": True}}, "layout.candidate_fields_columns"),
            ({"layout": {"candidate_fields_columns": 1000}}, "layout.candidate_fields_columns"),
            ({"spacing_mm": {"questions": -1}}, "spacing_mm.questions"),
            ({"spacing_mm": {"candidate_fields_top": -1}}, "spacing_mm.candidate_fields_top"),
            ({"spacing_mm": {"work_space": -1}}, "spacing_mm.work_space"),
            ({"spacing_mm": {"columns": 200}}, "horizontal margins"),
            ({"margins_mm": {"bottom": 290}}, "top and bottom margins"),
        ]:
            with self.subTest(style=invalid):
                self.style.write_text(json.dumps(invalid), encoding="utf-8")
                with self.assertRaises(ExamError) as error:
                    generate_exam(self.meta, self.bank, pdf, style_path=self.style)
                self.assertIn(field, str(error.exception))
                self.assertEqual(pdf.read_bytes(), b"previous")
        with self.assertRaisesRegex(ExamError, "also an input"):
            generate_exam(self.meta, self.bank, self.style, style_path=self.style)
