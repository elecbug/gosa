"""Parse printable prose into data for Typst without evaluating user markup."""

import re

from markdown_it import MarkdownIt
from markdown_it.rules_inline.state_inline import Delimiter

from .bank import ExamError


# Single dollars delimit one inline expression. Backslash escapes consume a pair,
# including an escaped dollar inside LaTeX. Keep prices such as "$5 and $10" literal.
_formula = re.compile(r"\$(?![\s$])((?:\\[^\n]|[^\\$\n])+?)(?<!\s)\$(?![\d$])")


def _math_inline(state, silent):
    start = state.pos
    if start and state.src[start - 1] == "$":
        return False
    match = _formula.match(state.src, start, state.posMax)
    if not match:
        return False
    if not silent:
        token = state.push("math_inline", "math", 0)
        token.content = match[1]
    state.pos = match.end()
    return True


_parser = MarkdownIt("zero").enable(["newline", "escape", "fence", "backticks", "emphasis", "strikethrough"])
_parser.inline.ruler.before("escape", "math_inline", _math_inline)


def _underline(state, silent):
    tag = next((tag for tag in ("<u>", "</u>") if state.src.startswith(tag, state.pos)), None)
    if tag is None or silent:
        return False
    state.push("text", "", 0).content = tag
    state.delimiters.append(Delimiter(marker=ord("u"), length=0, token=len(state.tokens) - 1,
                                      end=-1, open=tag == "<u>", close=tag == "</u>"))
    state.pos += len(tag)
    return True


def _pair_underlines(state):
    for opener in state.delimiters:
        if opener.marker == ord("u") and opener.end >= 0:
            closer = state.delimiters[opener.end]
            for index, direction in ((opener.token, 1), (closer.token, -1)):
                token = state.tokens[index]
                token.type = "u_open" if direction == 1 else "u_close"
                token.tag, token.nesting, token.content = "u", direction, ""


_parser.inline.ruler.before("escape", "underline", _underline)
_parser.inline.ruler2.after("balance_pairs", "underline", _pair_underlines)


class Formatter:
    def __init__(self, body_size):
        self.size = body_size * 4 / 3
        self.equations = {}

    def formula(self, latex, *, inline, location):
        from ziamath import Latex

        key = (latex, inline)
        if key not in self.equations:
            try:
                equation = Latex(latex, size=self.size, inline=inline)
                self.equations[key] = {
                    "kind": "math", "latex": latex, "svg": equation.svg(),
                    "width_em": (equation.getsize()[0] + 2 * equation.margin) / self.size,
                    "depth_em": (equation.margin - equation.getyofst()) / self.size,
                }
            except Exception as exc:
                raise ExamError(f"{location}: invalid math {latex!r}: {exc}") from exc
        return self.equations[key]

    def text(self, source, location):
        if not re.search(r"[\\`*_~$]|<u>", source):
            return source
        parts = []
        plain = []
        previous = None
        for block in _parser.parse(source):
            if block.type not in ("inline", "fence"):
                continue
            if previous == "inline" and block.type == "inline":
                parts.append("\n\n")
                plain.append("\n\n")
            previous = block.type
            if block.type == "fence":
                code = block.content.removesuffix("\n")
                parts.append({"kind": "code_block", "text": code})
                plain.append(code)
                continue
            stack = [parts]
            for token in block.children:
                if token.nesting == 1:
                    children = []
                    stack[-1].append({"kind": token.tag, "children": children})
                    stack.append(children)
                elif token.nesting == -1:
                    stack.pop()
                elif token.type == "math_inline":
                    stack[-1].append(self.formula(token.content, inline=True, location=location))
                    plain.append(token.content)
                elif token.type == "code_inline":
                    stack[-1].append({"kind": "code", "text": token.content})
                    plain.append(token.content)
                else:
                    value = "\n" if token.type in ("softbreak", "hardbreak") else token.content
                    if value:
                        stack[-1].append(value)
                        plain.append(value)
        if all(isinstance(part, str) for part in parts):
            return "".join(parts)
        return {"parts": parts, "plain": "".join(plain)}


def format_exam(meta, questions, style, document):
    formatter = Formatter(style["font_size_pt"]["body"])
    for key in ("title", "subject", "organization", "date", "instructions"):
        meta[key] = formatter.text(meta[key], f"metadata.{key}")
    def format_question(q, location):
        if document != "answer-sheet":
            q["prompt"] = formatter.text(q["prompt"], location + ".prompt")
        if document in ("answer-key", "bundle"):
            for key in ("answer", "explanation", "rubric"):
                if isinstance(q[key], str):
                    q[key] = formatter.text(q[key], location + "." + key)
        if document in ("exam", "bundle"):
            q["passage"] = formatter.text(q["passage"], location + ".passage")
            blocks = [*q["blocks"], *q.get("shared_blocks", [])]
            for choice in q["choices"]:
                choice["text"] = formatter.text(choice["text"], location + ".choices")
                blocks.extend(choice["blocks"])
            for block in blocks:
                if block["type"] == "math":
                    block["svg"] = formatter.formula(block["latex"], inline=False, location=location)["svg"]
                elif block["type"] == "text":
                    block["text"] = formatter.text(block["text"], location + ".text")
                elif block["type"] == "table":
                    block["rows"] = [[formatter.text(cell, location + ".table") for cell in row]
                                     for row in block["rows"]]
        for i, part in enumerate(q["subquestions"], 1):
            format_question(part, f"{location}.subquestions[{i}]")

    for q in questions:
        format_question(q, f"bank position {q['position']}")
