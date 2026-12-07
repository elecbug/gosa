"""Build matched forms and replay their recorded question and choice orders."""

import copy
import hashlib
import json
import random
from itertools import groupby
from math import factorial

from .bank import ExamError, read_json_object


def bank_fingerprint(bank, *, version=2):
    digest = hashlib.sha256()
    for q in bank:
        if version == 1:
            # Version 1 normalized an omitted workspace height to zero, including in subquestions.
            q = dict(q, subquestions=[part.copy() for part in q["subquestions"]])
            for part in (q, *q["subquestions"]):
                if part["work_space_mm"] is None:
                    part["work_space_mm"] = 0
        digest.update(json.dumps(q, sort_keys=True, ensure_ascii=False).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def load_manifest(path):
    plan = read_json_object(path)
    if plan.get("version") not in (1, 2):
        raise ExamError("manifest version is not supported")
    rows = plan.get("questions")
    form = plan.get("form")
    if not isinstance(form, str) or len(form) != 1 or form not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        raise ExamError("manifest has an invalid form label")
    if not isinstance(rows, list) or not all(isinstance(r, dict) and type(r.get("position")) is int for r in rows):
        raise ExamError("manifest requires question positions")
    if len({r["position"] for r in rows}) != len(rows):
        raise ExamError("manifest contains repeated questions")
    return plan


class FormOrdering:
    """Permute question groups within each section for a given form index."""

    def __init__(self, seed, form_index):
        self.rng = random.Random(seed)
        self.remaining = form_index
        self.offset = 0

    def permute(self, items):
        size = len(items)
        if size < 2:
            return items
        # The editor supports at most 26 forms. For five or more items we can
        # exhaust the form index without computing a potentially huge factorial.
        radix = factorial(size) if size < 5 else 26
        self.remaining, digit = divmod(self.remaining, radix)
        # Vary later lists even before this digit would advance on its own.
        rank = (digit + self.offset) % radix
        self.offset += digit
        slots = list(range(size))
        self.rng.shuffle(slots)
        ordered = list(items)
        for end in range(1, size):
            rank, move = divmod(rank, end + 1)
            if move:
                a, b = slots[end], slots[end - move]
                ordered[a], ordered[b] = ordered[b], ordered[a]
            if rank == 0:
                break
        return ordered


def _choice_order(q, recorded):
    choices = q["choices"]
    ids = [c["id"] for c in choices]
    order = ids
    if recorded is not None:
        order = recorded.get("choices")
        if (not isinstance(order, list) or not all(isinstance(key, str) for key in order)
                or sorted(order) != sorted(ids) or any(c["fixed"] and order[i] != ids[i] for i, c in enumerate(choices))):
            raise ExamError("manifest contains an invalid choice order")
        if order != ids:
            mapping = {c["id"]: c for c in choices}
            q["choices"] = [mapping[key] for key in order]
    if choices and q["answer"] is not None:
        q["answer"] = sorted(order.index(ids[i - 1]) + 1 for i in q["answer"])
    children = q["subquestions"]
    saved = [None] * len(children) if recorded is None else recorded.get("subquestions")
    if not isinstance(saved, list) or len(saved) != len(children) or (
        recorded is not None and not all(isinstance(r, dict) for r in saved)
    ):
        raise ExamError("manifest subquestions do not match the bank")
    return {"choices": order, "subquestions": [_choice_order(child, r)
                                              for child, r in zip(children, saved)]}


def make_form(questions, bank_digest, seed, index, *, shuffle_questions, manifest=None):
    selected = copy.deepcopy(questions)
    ordering = FormOrdering(seed, index)
    saved = {r["position"]: r for r in manifest["questions"]} if manifest is not None else {}
    choices = {}
    for q in selected:
        record = saved.get(q["position"])
        if record is not None and record.get("id") != (q["id"] or None):
            raise ExamError("manifest question ID does not match its position")
        choices[q["position"]] = _choice_order(q, record)
    if manifest is None:
        ordered = []
        for _, members in groupby(selected, key=lambda q: q["section"]):
            groups = [list(g) for _, g in groupby(members, key=lambda q: q["passage_id"] or q["position"])]
            if shuffle_questions:
                groups = ordering.permute(groups)
            ordered.extend(q for group in groups for q in group)
    else:
        by_position = {q["position"]: q for q in selected}
        ordered = [by_position[r["position"]] for r in manifest["questions"]]
    rows = []
    for i, q in enumerate(ordered, 1):
        rows.append({"position": q["position"], "id": q["id"] or None, **choices[q["position"]]})
        if "shared_blocks" in q:
            group = [item for item in ordered if item["passage_id"] == q["passage_id"]]
            if ordered[i - 1:i - 1 + len(group)] != group or group != sorted(group, key=lambda x: x["position"]):
                raise ExamError("manifest splits or reorders a shared passage")
            q["passage_end"] = i + len(group) - 1
    label = manifest["form"] if manifest is not None else chr(ord("A") + index)
    version = manifest["version"] if manifest is not None else 2
    return ordered, {"version": version, "form": label, "bank_sha256": bank_digest, "questions": rows}
