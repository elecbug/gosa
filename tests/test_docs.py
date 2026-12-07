import json
import re
import unittest
from pathlib import Path

from markdown_it import MarkdownIt


ROOT = Path(__file__).resolve().parents[1]


def structure(tokens):
    elements = ("heading_open", "tr_open", "th_open", "td_open", "bullet_list_open",
                "ordered_list_open", "list_item_open", "fence")
    return [(tok.type, tok.tag, tok.info) for tok in tokens if tok.type in elements]


class DocumentationTests(unittest.TestCase):
    def test_language_pairs_have_matching_sections_tables_and_examples(self):
        parser = MarkdownIt().enable("table")
        files = {ROOT / "README.md", ROOT / "README.kr.md", *(ROOT / "docs").glob("*.md")}
        for english in sorted(p for p in files if not p.name.endswith(".kr.md")):
            with self.subTest(document=english.name):
                korean = english.with_suffix(".kr.md")
                self.assertIn(korean, files)
                source = english.read_text(encoding="utf-8")
                translated = korean.read_text(encoding="utf-8")
                self.assertIn(f"]({korean.name})", source)
                self.assertIn(f"]({english.name})", translated)
                self.assertEqual(structure(parser.parse(source)), structure(parser.parse(translated)))
        for korean in (p for p in files if p.name.endswith(".kr.md")):
            self.assertIn(korean.with_name(korean.name.removesuffix(".kr.md") + ".md"), files)

    def test_web_guide_names_the_controls_in_both_languages(self):
        catalog = json.loads((ROOT / "gosa/web/static/ko.json").read_text(encoding="utf-8"))
        for guide in ("web-editor", "input-formats"):
            source = (ROOT / f"docs/{guide}.md").read_text(encoding="utf-8")
            translated = (ROOT / f"docs/{guide}.kr.md").read_text(encoding="utf-8")
            prose = "\n".join(tok.content for tok in MarkdownIt().parse(source) if tok.type == "inline")
            for name in re.findall(r"\*\*([^*\n]+)\*\*", prose):
                for label in name.split(" → "):
                    if label in ("JSON", "−", "+"):
                        localized = label
                    else:
                        key = label.replace("Choice 1 settings", "Choice {n} settings")
                        localized = catalog[key].format(n=1)
                    self.assertIn(localized, translated, label)
