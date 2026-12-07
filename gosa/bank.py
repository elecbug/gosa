"""Read an exam and select questions by their one-based bank positions."""

import json
import random
import re
import sys
from pathlib import Path, PureWindowsPath


class ExamError(ValueError):
    """An input or output that GOSA cannot use."""


def _object(source, location):
    try:
        record = json.loads(source)
    except ValueError as exc:
        raise ExamError(f"{location}: invalid JSON ({exc})") from exc
    if not isinstance(record, dict):
        raise ExamError(f"{location}: expected a JSON object")
    return record


def read_json_object(path):
    return _object(Path(path).read_text(encoding="utf-8-sig"), path)


def _text(record, key, *, required=False):
    value = record.get(key, "")
    if not isinstance(value, str):
        raise ExamError(f"{key} must be a string")
    if required and not value.strip():
        raise ExamError(f"{key} must be a nonempty string")
    return value.strip()


def _integer(value, key, minimum):
    if type(value) is not int or value < minimum:
        raise ExamError(f"{key} must be an integer of at least {minimum}")
    return value


def _string_list(record, key):
    values = record.get(key, [])
    if not isinstance(values, list) or not all(
        isinstance(value, str) and value.strip() for value in values
    ):
        raise ExamError(f"{key} must be an array of nonempty strings")
    return [value.strip() for value in values]


def _figures(record):
    entries = record.get("figures", [])
    if not isinstance(entries, list):
        raise ExamError("figures must be an array")
    figures = []
    for index, entry in enumerate(entries):
        field = f"figures[{index}]"
        if isinstance(entry, str):
            entry = {"file": entry}
        if not isinstance(entry, dict) or entry.keys() - {"file", "width_percent", "width_mm"}:
            raise ExamError(f"{field} must be a filename or an object with file and optional width")
        name = entry.get("file")
        if (not isinstance(name, str) or not name.strip() or name in (".", "..")
                or "\x00" in name or PureWindowsPath(name).name != name):
            raise ExamError(f"{field}.file must be a filename inside the figures directory")
        figure = {"file": name}
        if "width_percent" in entry and "width_mm" in entry:
            raise ExamError(f"{field}: choose width_percent or width_mm")
        for key in ("width_percent", "width_mm"):
            if key in entry:
                width = entry[key]
                limit = 100 if key == "width_percent" else sys.float_info.max
                if type(width) not in (int, float) or not 0 < width <= limit:
                    raise ExamError(f"{field}.{key} must be positive and finite"
                                    + (" and at most 100" if key == "width_percent" else ""))
                figure[key] = width
        figures.append(figure)
    return figures


def _flag(record, key):
    value = record.get(key, False)
    if type(value) is not bool:
        raise ExamError(f"{key} must be true or false")
    return value


def _blocks(entries):
    if not isinstance(entries, list):
        raise ExamError("blocks must be an array")
    result = []
    for i, entry in enumerate(entries):
        try:
            if not isinstance(entry, dict):
                raise ExamError("expected an object")
            kind = entry.get("type")
            block = {"type": kind, "keep_with_next": _flag(entry, "keep_with_next")}
            if kind == "text":
                block["text"] = _text(entry, "text", required=True)
            elif kind == "code":
                # Keep indentation and trailing newlines in literal source code.
                _text(entry, "text", required=True)
                block["text"] = entry["text"]
            elif kind == "math":
                block["latex"] = _text(entry, "latex", required=True)
            elif kind == "image":
                figure = {k: v for k, v in entry.items() if k not in ("type", "keep_with_next")}
                block["figure"], = _figures({"figures": [figure]})
            elif kind == "table":
                rows = entry.get("rows")
                if not isinstance(rows, list) or not rows or not isinstance(rows[0], list) or not rows[0]:
                    raise ExamError("table requires nonempty rows")
                if not all(isinstance(row, list) and len(row) == len(rows[0])
                           and all(type(cell) in (str, int, float) for cell in row) for row in rows):
                    raise ExamError("table rows must have equal widths and text or numeric cells")
                block["rows"] = [[str(cell) for cell in row] for row in rows]
                block["header"] = _flag(entry, "header")
            else:
                raise ExamError("type must be text, code, math, table or image")
            result.append(block)
        except ExamError as exc:
            raise ExamError(f"blocks[{i}]: {exc}") from exc
    return result


CHOICE_LAYOUTS = ("vertical", "horizontal", "two-column", "auto")


def _choices(record):
    entries = record.get("choices", [])
    if not isinstance(entries, list):
        raise ExamError("choices must be an array")
    choices = []
    ids = set()
    for i, entry in enumerate(entries, 1):
        try:
            if isinstance(entry, str):
                entry = {"text": entry}
            if not isinstance(entry, dict):
                raise ExamError("expected text or a choice object")
            key = _text(entry, "id", required="id" in entry) or str(i)
            if key in ids:
                raise ExamError(f"duplicate choice id {key!r}")
            ids.add(key)
            text = _text(entry, "text")
            blocks = _blocks(entry.get("blocks", []))
            if not text and not blocks:
                raise ExamError("enter text or content blocks")
            choices.append({"id": key, "text": text, "blocks": blocks, "fixed": _flag(entry, "fixed")})
        except ExamError as exc:
            raise ExamError(f"choices[{i - 1}]: {exc}") from exc
    return choices


def _length(record, key):
    value = record.get(key, 0)
    if type(value) not in (int, float) or not 0 <= value <= sys.float_info.max:
        raise ExamError(f"{key} must be a finite nonnegative number")
    return value


def _question(record, require_prompts, *, child=False):
    if not isinstance(record, dict):
        raise ExamError("expected a question object")
    choices = _choices(record)
    layout = record.get("choice_layout")
    if layout is not None and layout not in CHOICE_LAYOUTS:
        raise ExamError(f"choice_layout must be one of {', '.join(CHOICE_LAYOUTS)}")
    children = record.get("subquestions", [])
    if not isinstance(children, list) or (child and children):
        raise ExamError("subquestions must be an array with one level of nesting")
    parts = []
    for i, entry in enumerate(children):
        try:
            parts.append(_question(entry, require_prompts, child=True))
        except ExamError as exc:
            raise ExamError(f"subquestions[{i}]: {exc}") from exc
    points = _integer(record["points"], "points", 0) if "points" in record else None
    if parts and all(part["points"] is not None for part in parts):
        subtotal = sum(part["points"] for part in parts)
        if points is not None and points != subtotal:
            raise ExamError("points must equal the sum of scored subquestions")
        points = subtotal
    return {
        **{k: _text(record, k) for k in ("unit", "difficulty", "section", "explanation", "rubric", "passage_id", "passage")},
        **{k: _flag(record, k) for k in ("page_break_before", "span_columns", "column_break_before")},
        "keep_together": _flag(record, "keep_together") if "keep_together" in record else None,
        "id": _text(record, "id", required="id" in record),
        "type": _text(record, "type") or ("choice" if choices else "written"),
        "answer": _answer(record, choices), "choices": choices, "choice_layout": layout,
        "blocks": _blocks(record.get("blocks", [])), "figures": _figures(record),
        "work_space_mm": _length(record, "work_space_mm") if record.get("work_space_mm") is not None else None,
        "min_height_mm": _length(record, "min_height_mm"),
        "prompt": _text(record, "prompt", required=require_prompts), "points": points, "subquestions": parts,
        "answer_lines": _integer(record.get("answer_lines", 0), "answer_lines", 0),
    }


def _answer(record, choices):
    if "answer" not in record:
        return None
    value = record["answer"]
    if not choices:
        return _text(record, "answer", required=True)
    indices = value if isinstance(value, list) else [value]
    by_id = {choice["id"]: i for i, choice in enumerate(choices, 1)}
    indices = [by_id.get(i) if isinstance(i, str) else i for i in indices]
    if not indices or not all(type(i) is int and 1 <= i <= len(choices) for i in indices):
        raise ExamError("answer must contain one-based choice numbers within the available choices")
    if len(set(indices)) != len(indices):
        raise ExamError("answer contains a repeated choice")
    return indices


def read_metadata(path):
    record = read_json_object(path)
    try:
        if record.get("title") is None:
            record["title"] = ""
        meta = {key: _text(record, key) for key in ("title", "organization", "subject", "date", "instructions")}
        meta["candidate_fields"] = _string_list(record, "candidate_fields")
        sections = record.get("sections", {})
        if not isinstance(sections, dict):
            raise ExamError("sections must be an object keyed by section ID")
        meta["sections"] = {}
        for key, section in sections.items():
            if not key.strip() or key != key.strip() or not isinstance(section, dict):
                raise ExamError("sections require a nonempty ID and an object")
            columns = section.get("columns")
            if columns is not None and (type(columns) is not int or columns not in (1, 2)):
                raise ExamError(f"sections.{key}.columns must be 1 or 2")
            meta["sections"][key] = {"title": _text(section, "title"), "columns": columns}
        passages = record.get("passages", {})
        if not isinstance(passages, dict):
            raise ExamError("passages must be an object keyed by passage ID")
        meta["passages"] = {}
        for name, value in passages.items():
            if not name.strip() or name != name.strip():
                raise ExamError("passage IDs must be nonempty and trimmed")
            try:
                span = False
                if isinstance(value, dict):
                    span = _flag(value, "span_columns")
                    value = value.get("blocks")
                entries = [{"type": "text", "text": value}] if isinstance(value, str) else value
                blocks = _blocks(entries)
                if not blocks:
                    raise ExamError("passage is empty")
            except ExamError as exc:
                raise ExamError(f"passages.{name}: {exc}") from exc
            meta["passages"][name] = {"blocks": blocks, "span_columns": span}
        meta["language"] = record.get("language", "ko")
        if meta["language"] not in ("en", "ko"):
            raise ExamError("language must be 'en' or 'ko'")
        meta["duration_minutes"] = None
        if "duration_minutes" in record:
            meta["duration_minutes"] = _integer(record["duration_minutes"], "duration_minutes", 1)
        return meta
    except ExamError as exc:
        raise ExamError(f"{path}: {exc}") from exc


def read_bank(path, *, require_prompts=True):
    questions = []
    ids = set()
    with Path(path).open(encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            location = f"{path}:{line_no}"
            record = _object(line, location)
            try:
                q = _question(record, require_prompts)
                if q["id"] and q["id"] in ids:
                    raise ExamError(f"duplicate question id {q['id']!r}")
                ids.add(q["id"])
                questions.append(dict(q, position=len(questions) + 1))
            except ExamError as exc:
                raise ExamError(f"{location}: {exc}") from exc
    return questions


def select_questions(questions, *, question_range=None, random_count=None, seed=None):
    if question_range is not None and random_count is not None:
        raise ExamError("choose either a range or a random sample")
    if seed is not None and random_count is None:
        raise ExamError("a seed requires random selection")
    size = len(questions)
    if random_count is not None:
        _integer(random_count, "random count", 1)
        if random_count > size:
            raise ExamError(f"random count exceeds the {size} questions in the bank")
        return random.Random(seed).sample(questions, random_count)
    if question_range is None:
        return questions
    positions = set()
    for part in question_range.split(","):
        match = re.fullmatch(r"\s*([0-9]+)(?:\s*-\s*([0-9]+))?\s*", part)
        if not match:
            raise ExamError(f"invalid range {part!r}; use positions such as 1-3,5")
        first = int(match[1])
        last = int(match[2] or match[1])
        if not 1 <= first <= last <= size:
            raise ExamError(f"range {part.strip()!r} must be ascending and within 1-{size}")
        positions.update(range(first, last + 1))
    return [questions[position - 1] for position in sorted(positions)]
