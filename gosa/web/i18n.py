"""Localize the editor chrome and API feedback independently of exam metadata."""

import json
from pathlib import Path

from flask import g, request


KOREAN = json.loads((Path(__file__).parent / "static" / "ko.json").read_text(encoding="utf-8"))
LANGUAGES = ("ko", "en")
GUEST_LANGUAGE_COOKIE = "exam_ui_language"


def language_settings(preference):
    preference = preference if preference in LANGUAGES else None
    for tag, quality in request.accept_languages:
        language = tag.lower().split("-")[0]
        if quality > 0 and language in LANGUAGES:
            break
    else:
        language = "ko"
    return {"language": preference or language, "preference": preference}


def t(key_text, **values):
    template = KOREAN[key_text] if g.ui["language"] == "ko" else key_text
    return template.format(**values)
