"""Load a partial JSON stylesheet over the built-in A4 layout."""

import re
import sys

from .bank import CHOICE_LAYOUTS, ExamError, read_json_object


NUMBER_STYLES = ("padded", "plain", "parenthesized", "circled", "dotted")

# An unset text attribute inherits from its surroundings. Some sizes use
# relative defaults in paper.typ so that changing the body size scales them.
TEXT_ROLES = (
    "body", "title", "organization", "date", "document_label", "exam_details", "candidate_fields",
    "instructions", "section_title", "question_info", "question_number", "prompt", "points",
    "passage", "shared_passage", "blocks", "table", "code", "choice_number", "choices",
    "question_id", "answer_label", "answer", "explanation", "rubric", "footer_subject", "page_numbers",
)

DEFAULT_STYLE = {
    "layout": {"columns": 2, "column_fill": "balanced", "choice_layout": "vertical",
               "candidate_fields_position": "top", "candidate_fields_columns": 2,
               "question_number_style": "padded", "choice_number_style": "parenthesized"},
    "figures": {"width_percent": 100},
    "margins_mm": {"top": 17, "right": 17, "bottom": 19, "left": 17},
    "spacing_mm": {"columns": 10, "questions": 6, "choices": 1.2, "answer_lines": 7, "work_space": 0,
                   "candidate_fields_top": 2.5, "candidate_row_gap": 2.5, "candidate_column_gap": 6,
                   "instructions_top": 3, "header_bottom": 5, "blocks": 1.8, "passage_indent": 2.5,
                   "choice_column_gap": 3, "subquestions": 2},
    "stroke_pt": {"header": 1.5, "footer": 0.5, "column_divider": 0.5, "candidate_fields": 0.6,
                  "answer_lines": 0.45, "passage": 1, "table": 0.4},
    "alignment": {"organization": "left", "date": "right", "document_label": "left",
                  "title": "left", "exam_details": "left", "instructions": "left",
                  "candidate_fields": "left", "section_title": "left", "prompt": "left",
                  "passage": "left", "choices": "left", "footer_subject": "left", "page_numbers": "right"},
    "typography": {"leading_em": 0.62, "block_spacing_pt": 6},
    "font_family": dict.fromkeys(TEXT_ROLES) | {"body": "sans", "title": "serif", "passage": "serif"},
    "font_size_pt": dict.fromkeys(TEXT_ROLES) | {
        "body": 10, "title": 26, "organization": 9, "date": 9, "document_label": 13, "exam_details": 9,
        "candidate_fields": 9, "instructions": 9, "question_id": 8, "footer_subject": 8, "page_numbers": 8,
    },
    "font_weight": dict.fromkeys(TEXT_ROLES) | {
        "body": 400, "title": 700, "organization": 700, "document_label": 700, "section_title": 700,
        "question_number": 700, "answer_label": 700, "page_numbers": 700,
    },
    "font_style": dict.fromkeys(TEXT_ROLES) | {"body": "normal"},
    "tracking_pt": dict.fromkeys(TEXT_ROLES) | {"body": 0},
    "font_color": dict.fromkeys(TEXT_ROLES) | {
        "body": "text", "organization": "accent", "date": "muted", "document_label": "accent", "exam_details": "muted",
        "section_title": "accent", "question_info": "muted", "question_number": "accent", "points": "muted",
        "question_id": "muted", "footer_subject": "muted",
    },
    "show": {
        "title": True, "organization": True, "subject": True, "date": True,
        "duration_minutes": True, "instructions": True, "question_count": True,
        "candidate_fields": True, "page_numbers": True, "points": True, "answer_lines": True,
        "column_divider": False, "unit": False, "difficulty": False,
    },
    "colors": {
        "text": "#192c32", "accent": "#245850", "muted": "#4f6265",
        "rule": "#afbfbe", "instruction_background": "#f0f5f3",
    },
}


def _validate_value(group, key, value, location):
    if value is None and DEFAULT_STYLE[group][key] is None:
        return
    if group == "font_family":
        if not isinstance(value, str) or not value or value != value.strip() or not value.isprintable():
            raise ExamError(f"{location} must be a nonempty font family name")
        if key == "body" and value == "body":
            raise ExamError(f"{location} cannot inherit from itself")
    elif group == "font_weight":
        if type(value) is not int or value not in range(100, 1000, 100):
            raise ExamError(f"{location} must be a multiple of 100 from 100 to 900")
    elif group == "font_style":
        if value not in ("normal", "italic"):
            raise ExamError(f"{location} must be 'normal' or 'italic'")
    elif group == "tracking_pt":
        if type(value) not in (int, float) or not abs(value) <= sys.float_info.max:
            raise ExamError(f"{location} must be a finite number")
    elif group == "layout" and key == "candidate_fields_position":
        if value not in ("top", "bottom"):
            raise ExamError(f"{location} must be 'top' or 'bottom'")
    elif group == "layout" and key == "column_fill":
        if value not in ("balanced", "left-first"):
            raise ExamError(f"{location} must be 'balanced' or 'left-first'")
    elif group == "layout" and key == "choice_layout":
        if value not in CHOICE_LAYOUTS:
            raise ExamError(f"{location} must be one of {', '.join(CHOICE_LAYOUTS)}")
    elif group == "layout" and key in ("question_number_style", "choice_number_style"):
        if value not in NUMBER_STYLES:
            raise ExamError(f"{location} must be one of {', '.join(NUMBER_STYLES)}")
    elif group == "layout" and key == "candidate_fields_columns":
        if type(value) is not int or value < 1:
            raise ExamError(f"{location} must be a positive integer")
    elif group == "layout":
        if type(value) is not int or value not in (1, 2):
            raise ExamError(f"{location} must be the integer 1 or 2")
    elif group == "figures":
        if type(value) not in (int, float) or not 0 < value <= 100:
            raise ExamError(f"{location} must be greater than zero and at most 100")
    elif group == "show":
        if type(value) is not bool:
            raise ExamError(f"{location} must be true or false")
    elif group == "alignment":
        allowed = ("left", "center", "right")
        if key in ("prompt", "passage", "choices", "instructions"):
            allowed += ("justify",)
        if value not in allowed:
            raise ExamError(f"{location} must be one of {', '.join(allowed)}")
    elif group == "font_color" and value in ("text", "accent", "muted"):
        return
    elif group in ("colors", "font_color"):
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ExamError(f"{location} must be a hex color in #RRGGBB format")
    else:
        if type(value) not in (int, float) or not 0 <= value <= sys.float_info.max:
            raise ExamError(f"{location} must be a finite nonnegative number")
        if group == "font_size_pt" and value == 0:
            raise ExamError(f"{location} must be greater than zero")


def read_style(path=None):
    return resolve_style(read_json_object(path) if path is not None else {}, path)


def resolve_style(overrides, source="style"):
    """Validate a partial stylesheet and merge it with the print defaults."""
    if not isinstance(overrides, dict):
        raise ExamError(f"{source}: expected a JSON object")
    style = {group: settings.copy() for group, settings in DEFAULT_STYLE.items()}
    for group, settings in overrides.items():
        if group not in style:
            raise ExamError(f"{source}: unknown style group {group!r}")
        if not isinstance(settings, dict):
            raise ExamError(f"{source}: {group} must be a JSON object")
        for key, value in settings.items():
            location = f"{source}: {group}.{key}"
            if key not in style[group]:
                raise ExamError(f"{location} is an unknown style setting")
            _validate_value(group, key, value, location)
            style[group][key] = value

    if (style["layout"]["candidate_fields_position"] == "bottom"
            and "candidate_fields_top" not in overrides.get("spacing_mm", {})):
        style["spacing_mm"]["candidate_fields_top"] = 4

    margins = style["margins_mm"]
    gutter = style["spacing_mm"]["columns"] if style["layout"]["columns"] == 2 else 0
    if margins["left"] + margins["right"] + gutter >= 210:
        raise ExamError(f"{source}: horizontal margins and active gutters must total less than 210 mm")
    field_gap = style["spacing_mm"]["candidate_column_gap"]
    field_columns = style["layout"]["candidate_fields_columns"]
    if ("candidate_fields_columns" in overrides.get("layout", {}) or "candidate_column_gap" in overrides.get("spacing_mm", {})):
        if field_gap and field_columns - 1 >= (210 - margins["left"] - margins["right"]) / field_gap:
            raise ExamError(f"{source}: layout.candidate_fields_columns and spacing_mm.candidate_column_gap "
                            "leave no room for fields")
    if margins["top"] + margins["bottom"] >= 297:
        raise ExamError(f"{source}: top and bottom margins must total less than 297 mm")
    return style
