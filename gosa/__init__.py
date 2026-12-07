"""Create printable exam papers from a JSON metadata file and a JSONL bank."""

import json
import random
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import typst

from .assembly import assemble
from .bank import ExamError, read_bank, read_metadata
from .markup import format_exam
from .style import read_style
from .variants import bank_fingerprint, load_manifest, make_form

__all__ = ["ExamError", "check_exam", "generate_exam"]
__version__ = "1.0.10"


def _figure_root(directory, questions, destination):
    root = Path(directory).resolve() if directory is not None else None
    if root is not None and not root.is_dir():
        raise ExamError(f"{directory}: expected a figures directory")
    for number, question in enumerate(questions, 1):
        parts = [question, *question["subquestions"]]
        blocks = [*question.get("shared_blocks", []), *(b for q in parts for b in q["blocks"]),
                  *(b for q in parts for c in q["choices"] for b in c["blocks"])]
        for figure in [*(f for q in parts for f in q["figures"]), *(b["figure"] for b in blocks if b["type"] == "image")]:
            name = figure["file"]
            if root is None:
                raise ExamError(f"question {number} uses {name!r}: supply --figures or figures_dir")
            path = (root / name).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ExamError(f"question {number}: figure {name!r} is not a file inside {root}")
            if path == destination:
                raise ExamError(f"{destination}: the output path is also an input figure")
    return root


def _prepare(metadata_path, bank_path, style_path, figures_dir, destination, selection, *, document="bundle",
             require_prompts=True, manifest=None, record_order=False):
    meta = read_metadata(metadata_path)
    style = read_style(style_path)
    bank = read_bank(bank_path, require_prompts=require_prompts)
    digest = bank_fingerprint(bank) if record_order else None
    if manifest is not None:
        digest = bank_fingerprint(bank, version=manifest["version"])
        if manifest.get("bank_sha256") != digest:
            raise ExamError("manifest question bank fingerprint does not match")
        if any(v is not None for v in selection.values()):
            raise ExamError("use manifest replay without selection or seed options")
        positions = {r["position"] for r in manifest["questions"]}
        if not positions <= {q["position"] for q in bank}:
            raise ExamError("manifest references an unknown bank position")
        bank = [q for q in bank if q["position"] in positions]
    questions, report = assemble(bank, meta.pop("passages"), sections=meta["sections"], **selection)
    if any(meta["sections"][q["section"]]["columns"] == 2 for q in questions if q["section"]):
        margins = style["margins_mm"]
        if margins["left"] + margins["right"] + style["spacing_mm"]["columns"] >= 210:
            raise ExamError("section horizontal margins and gutter must total less than 210 mm")
    if digest is not None:
        report["bank_sha256"] = digest
    exam = {"meta": meta, "style": style, "questions": questions}
    root = _figure_root(figures_dir, questions, destination) if document in ("exam", "bundle") else None
    format_exam(meta, questions, style, document)
    return exam, report, root


def check_exam(metadata_path, bank_path, *, style_path=None, figures_dir=None, manifest_path=None, **selection):
    """Validate the selection and return its counts, score and final numbering."""
    manifest = load_manifest(manifest_path) if manifest_path is not None else None
    exam, report, _ = _prepare(metadata_path, bank_path, style_path, figures_dir, None, selection, manifest=manifest)
    if manifest is not None:
        ordered, _ = make_form(exam["questions"], manifest["bank_sha256"], None, 0,
                               shuffle_questions=False, manifest=manifest)
        original = {row["position"]: row for row in report["questions"]}
        missing = {row["position"] for row in report["questions"] if row["number"] in report["missing_answers"]}
        report["questions"] = [dict(original[q["position"]], number=i) for i, q in enumerate(ordered, 1)]
        report["missing_answers"] = [i for i, q in enumerate(ordered, 1) if q["position"] in missing]
        report["form"] = manifest["form"]
    return report


def _student_question(question):
    public = {k: v for k, v in question.items() if k not in ("answer", "explanation", "rubric")}
    public["subquestions"] = [_student_question(child) for child in question["subquestions"]]
    return public


def _write_document(exam, document, target, root, format, dpi):
    questions = exam["questions"]
    if document != "answer-key":
        questions = [_student_question(q) for q in questions]
    payload = json.dumps({**exam, "document": document, "questions": questions}, ensure_ascii=False)
    try:
        rendered = typst.compile(files(__package__).joinpath("paper.typ").read_bytes(),
                                 root=root, sys_inputs={"exam": payload}, format=format, ppi=dpi)
    except typst.TypstError as exc:
        raise ExamError(f"could not typeset the {document}: {exc}") from exc
    if format == "pdf":
        target.write_bytes(rendered)
        return [target]
    target.mkdir()
    paths = []
    for number, page in enumerate([rendered] if isinstance(rendered, bytes) else rendered, 1):
        path = target / f"page-{number:03d}.png"
        path.write_bytes(page)
        paths.append(path)
    return paths


def generate_exam(
    metadata_path, bank_path, output, *, format="pdf", question_range=None,
    random_count=None, seed=None, dpi=180, style_path=None, figures_dir=None,
    document="exam", blueprint_path=None, total_points=None, forms=None, manifest_path=None,
    shuffle_questions=True, shuffle_choices=False,
) -> list[Path]:
    """Write exam documents and return their paths.

    New forms use bank choice order. The legacy shuffle_choices keyword is ignored.
    """
    destination = Path(output)
    if format not in ("pdf", "png"):
        raise ExamError("format must be 'pdf' or 'png'")
    if type(dpi) is not int or dpi <= 0:
        raise ExamError("dpi must be a positive integer")
    documents = ("exam", "answer-key", "answer-sheet")
    if document not in (*documents, "bundle"):
        raise ExamError("document must be exam, answer-key, answer-sheet or bundle")
    if forms is not None and (type(forms) is not int or not 1 <= forms <= 26):
        raise ExamError("forms must be between 1 and 26")
    if forms is not None and manifest_path is not None:
        raise ExamError("choose forms or a manifest to replay")
    manifest = load_manifest(manifest_path) if manifest_path is not None else None
    inputs = (metadata_path, bank_path, style_path, figures_dir, blueprint_path, manifest_path)
    if destination.resolve() in {Path(path).resolve() for path in inputs if path is not None}:
        raise ExamError("the output path is also an input file")
    directory = format == "png" or document == "bundle" or forms is not None
    if directory and destination.exists():
        if not destination.is_dir() or any(destination.iterdir()):
            raise ExamError(f"{destination}: choose a new or empty directory for output")
    if not directory and destination.is_dir():
        raise ExamError(f"{destination}: PDF output requires a file path")

    variant_seed = random.SystemRandom().getrandbits(63) if forms is not None and seed is None else seed
    if forms is not None:
        seed = variant_seed if random_count is not None or blueprint_path is not None else None
    exam, report, root = _prepare(
        metadata_path, bank_path, style_path, figures_dir, destination.resolve(),
        dict(question_range=question_range, random_count=random_count, seed=seed,
             blueprint_path=blueprint_path, total_points=total_points),
        document=document, require_prompts=False, manifest=manifest, record_order=forms is not None,
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "export"
        paths = []
        if forms is not None:
            staged.mkdir()
        for index in range(forms or 1):
            current = exam
            folder = staged
            if forms is not None or manifest is not None:
                questions, plan = make_form(exam["questions"], report["bank_sha256"], variant_seed, index,
                                            shuffle_questions=shuffle_questions, manifest=manifest)
                current = {**exam, "questions": questions, "form": plan["form"]}
                if forms is not None:
                    folder = staged / plan["form"]
                    folder.mkdir()
                    path = folder / "form.manifest.json"
                    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
                    paths.append(path)
            if document == "bundle" and forms is None:
                folder.mkdir()
            for kind in documents if document == "bundle" else (document,):
                target = folder
                if document == "bundle" or forms is not None:
                    target = folder / (f"{kind}.pdf" if format == "pdf" else kind)
                paths.extend(_write_document(current, kind, target, root, format, dpi))
        if directory and destination.is_dir():
            destination.rmdir()  # Windows requires the destination to be absent.
        staged.replace(destination)
        return [destination / path.relative_to(staged) for path in paths]
