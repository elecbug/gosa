"""Translate portable editor projects into isolated CLI invocations."""

import base64
import binascii
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory

from flask import abort, current_app, jsonify, send_file
from werkzeug.exceptions import BadRequest, UnprocessableEntity

from .i18n import t
from ..assembly import quota_includes_all
from ..bank import ExamError
from ..style import resolve_style


class RenderInputError(UnprocessableEntity):
    """A content error for which the editor can still offer a printable form."""


def render_message(stderr):
    detail = next((line.removeprefix("gosa: ") for line in stderr.splitlines()
                   if line.startswith("gosa: ")), "")
    if not detail:
        return t("Check the questions and output settings.")
    if " is not a file inside " in detail:
        return t("Check the image file referenced by the question.")
    if detail.startswith(("range ", "invalid range ")):
        return t("Enter a range of positions from the question bank.")
    if detail.startswith("random count exceeds"):
        return t("The requested draw exceeds the number of questions in the bank.")
    if detail.startswith("expected ") and "points" in detail:
        return t("Check the question count and target score in Selection.")
    if detail.startswith("manifest "):
        return t("Check that the manifest matches the original question bank.")
    if detail.startswith("no selection satisfies"):
        return t("No selection satisfies both the question count and the target score.")
    if detail.startswith(("quota ", "quotas ")):
        return t("Check the quotas and the number of matching questions.")
    question = re.match(r"exam\.questions\.jsonl:(\d+): (.*)", detail)
    if question:
        field = question[2].split(" ", 1)[0].rstrip(":")
        part = re.match(r"subquestions\[(\d+)\]: (.*)", question[2])
        if part:
            return t("Question {n} · Check {field} in subquestion {part}.", n=question[1],
                     field=part[2].split(" ", 1)[0], part=int(part[1]) + 1)
        if field.startswith("choices["):
            return t("Question {n} · Check the choice content and IDs.", n=question[1])
        if question[2].startswith("points must equal"):
            return t("Question {n} · The question score must equal the sum of its subquestion scores.", n=question[1])
        messages = {"prompt": t("Enter a question prompt."), "choices": t("Enter the choice text."),
                    "answer": t("Check the answer against the question type and choice numbers.")}
        block = re.match(r"blocks\[(\d+)\]", field)
        message = (t("Check content block {n}.", n=int(block[1]) + 1) if block else
                   messages.get(field, t("Check the value of {field}.", field=field)))
        return t("Question {n} · {message}", n=question[1], message=message)
    if detail.startswith("exam.meta.json:"):
        return t("Check {field} in Exam details.", field=detail.split(": ", 1)[1].split(" ", 1)[0])
    if detail.startswith("exam.style.json:"):
        return t("Check the stylesheet fields, margins and font sizes.")
    if detail.startswith("exam.blueprint.json:"):
        return t("Check the selection blueprint and target score.")
    if "invalid math" in detail:
        return t("Check the LaTeX syntax.")
    if "passage_id" in detail:
        return t("Check the shared passage ID referenced by the question.")
    return t("Check the questions and output settings.")


def _normalize_target(selection):
    settings = selection["settings"]
    source = settings.pop("score_source", None)
    saved = selection["blueprint"].pop("total_points", None)
    total = settings.get("total_points")
    if source == "blueprint" or (source is None and "total_points" not in settings):
        total = saved
    if source == "none" or total is None or (isinstance(total, str) and not total.strip()):
        settings.pop("total_points", None)
    else:
        settings["total_points"] = total


def project_data(data):
    if not isinstance(data, dict) or data.get("version") != 1:
        abort(400, t("Use a version 1 project file."))
    try:
        json.dumps(data, allow_nan=False)
    except (ValueError, RecursionError):
        abort(400, t("Enter valid JSON values."))
    for key in ("metadata", "style", "settings", "blueprint", "figures"):
        if not isinstance(data.get(key), dict):
            abort(400, t("{key} must be a JSON object.", key=key))
    limit = current_app.config["MAX_IMAGES_PER_PROJECT"]
    if limit and len(data["figures"]) > limit:
        abort(400, t("The number of images in a project cannot exceed {limit}.", limit=limit))
    presets = data.get("selection_presets", [])
    if not isinstance(presets, list):
        abort(400, t("Each saved selection needs a unique name, settings and a blueprint."))
    names = set()
    for preset in presets:
        name = preset.get("name") if isinstance(preset, dict) else None
        if (not isinstance(name, str) or not name.strip() or name.strip() in names
                or not isinstance(preset.get("settings"), dict) or not isinstance(preset.get("blueprint"), dict)):
            abort(400, t("Each saved selection needs a unique name, settings and a blueprint."))
        names.add(name.strip())
    bank = data.get("questions")
    if not isinstance(bank, list) or not all(isinstance(q, dict) for q in bank):
        abort(400, t("The question bank must be an array of question objects."))
    question_limit = current_app.config["MAX_QUESTIONS_PER_PROJECT"]
    if question_limit and len(bank) > question_limit:
        abort(400, t("The number of questions in a project cannot exceed {limit}.", limit=question_limit))
    if data["metadata"].get("title") is not None and not isinstance(data["metadata"]["title"], str):
        abort(400, t("The exam title must be a string."))
    for name, encoded in data["figures"].items():
        if (not name.strip() or len(name.encode()) > 255 or name in (".", "..") or "\0" in name
                or PureWindowsPath(name).name != name or not isinstance(encoded, str)):
            abort(400, t("The image filename or data is invalid."))
        try:
            base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            abort(400, t("{name} is not a valid Base64 image.", name=name))
    _normalize_target(data)
    for preset in presets:
        _normalize_target(preset)
    return data


def numeric(settings, key, minimum, maximum, required=False):
    value = settings.get(key)
    if value is None and not required:
        return None
    if type(value) is not int or not minimum <= value <= maximum:
        abort(400, t("{key} must be an integer between {minimum} and {maximum}.", key=key, minimum=minimum, maximum=maximum))
    return value


def blank_header(meta):
    header = {key: meta[key] for key in ("title", "subject", "organization", "date", "instructions")
              if isinstance(meta.get(key), str)}
    if meta.get("language") in ("ko", "en"):
        header["language"] = meta["language"]
    if type(meta.get("duration_minutes")) is int and meta["duration_minutes"] > 0:
        header["duration_minutes"] = meta["duration_minutes"]
    fields = meta.get("candidate_fields")
    if isinstance(fields, list):
        header["candidate_fields"] = [label for label in fields if isinstance(label, str) and label.strip()]
    return header


def run_project(payload, action):
    data = project_data(payload.get("project"))
    deadline = time.monotonic() + 50
    try:
        return _render(data, action, deadline)
    except (RenderInputError, BadRequest) as error:
        if action != "preview" or payload.get("allow_blank") is not True:
            raise
        reason = error.description

    settings = data["settings"]
    # Keep the requested artifact type when bypassing question selection.
    blank_settings = {}
    if settings.get("document") in ("exam", "answer-key", "answer-sheet", "bundle"):
        blank_settings["document"] = settings["document"]
    if settings.get("format") in ("pdf", "png"):
        blank_settings["format"] = settings["format"]
    if type(settings.get("dpi")) is int and 36 <= settings["dpi"] <= 300:
        blank_settings["dpi"] = settings["dpi"]
    blank = {**data, "questions": [], "blueprint": {}, "figures": {}, "settings": blank_settings,
             "metadata": blank_header(data["metadata"])}
    try:
        resolve_style(blank["style"])
    except ExamError:
        blank["style"] = {}
    try:
        return _render(blank, action, deadline, warning=reason)
    except RenderInputError:
        # An invalid header (for example an unfinished formula) can also prevent typesetting.
        return _render({**blank, "metadata": {}, "style": {}}, action, deadline, warning=reason)


def _render(data, action, deadline, warning=None):
    settings = data["settings"]
    mode = settings.get("mode", "all")
    document = settings.get("document", "exam")
    fmt = settings.get("format", "pdf")
    if mode not in ("all", "range", "random", "blueprint", "manifest") or document not in (
        "exam", "answer-key", "answer-sheet", "bundle"
    ) or fmt not in ("pdf", "png"):
        abort(400, t("Check the selection and output formats."))
    dpi = 180
    if action == "download" and fmt == "png":
        dpi = numeric(settings, "dpi", 36, 300) or 180
    if action == "preview":
        fmt, dpi = "png", 150
        if document == "bundle":
            document = "exam"
    blueprint = data["blueprint"]
    total = None
    quotas = blueprint.get("quotas")
    all_matches = mode == "blueprint" and isinstance(quotas, list) and any(map(quota_includes_all, quotas))
    if mode != "manifest" and not all_matches:
        total = numeric(settings, "total_points", 0, 2**31 - 1)
    with TemporaryDirectory(prefix="exam-web-") as tmp:
        root = Path(tmp)
        for suffix, value in (("meta", data["metadata"]), ("style", data["style"]), ("blueprint", blueprint)):
            (root / f"exam.{suffix}.json").write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        (root / "exam.questions.jsonl").write_text(
            "\n".join(json.dumps(q, ensure_ascii=False) for q in data["questions"]), encoding="utf-8")
        assets = root / "figures"
        assets.mkdir()
        for name, encoded in data["figures"].items():
            (assets / name).write_bytes(base64.b64decode(encoded))
        cmd = [sys.executable, "-m", "gosa.web.worker", "exam.meta.json", "exam.questions.jsonl",
               "--style", "exam.style.json", "--figures", "figures"]
        if mode == "range":
            if not isinstance(settings.get("range"), str):
                abort(400, t("Enter a question range."))
            cmd.extend(["--range", settings["range"]])
        if mode == "blueprint":
            cmd.extend(["--blueprint", "exam.blueprint.json"])
        if mode == "random":
            if not data["questions"]:
                raise RenderInputError(t("The requested draw exceeds the number of questions in the bank."))
            cmd.extend(["--random", str(numeric(settings, "count", 1, len(data["questions"]), True))])
        if mode == "manifest":
            if not isinstance(settings.get("manifest"), dict):
                abort(400, t("Choose the manifest for the form to reprint."))
            (root / "form.manifest.json").write_text(json.dumps(settings["manifest"]), encoding="utf-8")
            cmd.extend(["--manifest", "form.manifest.json"])
        forms = numeric(settings, "forms", 1, 26) if mode != "manifest" else None
        if forms and action != "check":
            cmd.extend(["--forms", str(1 if action == "preview" else forms)])
            if settings.get("shuffle_questions", True) is False:
                cmd.append("--keep-question-order")
        if mode in ("random", "blueprint") or (forms and action != "check"):
            seed = numeric(settings, "seed", -(2**53 - 1), 2**53 - 1)
            cmd.extend(["--seed", str(seed if seed is not None else 17)])
        if total is not None:
            cmd.extend(["--total-points", str(total)])
        if action == "check":
            cmd.append("--check")
        else:
            cmd.extend(["--document", document, "--format", fmt, "--dpi", str(dpi), "-o", "result"])
        try:
            env = {**os.environ, "RAYON_NUM_THREADS": "2",
                   "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
            process = subprocess.run(cmd, cwd=root, capture_output=True,
                                     timeout=max(0, deadline - time.monotonic()), env=env)
        except subprocess.TimeoutExpired:
            abort(422, t("Generation timed out. Reduce the question count or resolution."))
        if process.returncode == 2:
            raise RenderInputError(render_message(process.stderr.decode(errors="replace")))
        if process.returncode:
            abort(422, t("Could not generate the document. Reduce the question count or resolution."))
        if action == "check":
            return jsonify(json.loads(process.stdout))
        result = root / "result"
        paths = sorted(result.rglob("*")) if result.is_dir() else [result]
        files = [p for p in paths if p.is_file()]
        if sum(p.stat().st_size for p in files) > 64 * 1024**2:
            abort(422, t("The output exceeds the size limit. Reduce the resolution."))
        if action == "preview":
            return jsonify(pages=[base64.b64encode(p.read_bytes()).decode("ascii") for p in files if p.suffix == ".png"], warning=warning)
        name = document
        if result.is_file():
            response = send_file(io.BytesIO(result.read_bytes()), mimetype="application/pdf",
                                 as_attachment=True, download_name=f"{name}.pdf")
        else:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                for path in files:
                    archive.write(path, path.relative_to(result))
            buffer.seek(0)
            response = send_file(buffer, mimetype="application/zip", as_attachment=True, download_name=f"{name}.zip")
        return response
