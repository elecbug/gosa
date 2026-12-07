"""Select questions once and assign their final printed numbers."""

from collections import defaultdict, deque
import random

from .bank import ExamError, _integer, read_json_object, select_questions


def _score_draw(bank, pools, quotas, target, rng, mandatory):
    """Track reachable quota counts and scores, using each candidate at most once."""
    counts = tuple(rule["selected"] for rule in quotas)
    impossible = f"no selection satisfies the quotas and target of {target} points"
    mandatory_points = [bank[i]["points"] for i in mandatory]
    if None in mandatory_points:
        raise ExamError(impossible)
    base_points = sum(mandatory_points)
    start = ((0,) * len(counts), base_points)
    goal = (counts, target)
    parents = {start: None}
    eligible = defaultdict(list)
    for rule, pool in enumerate(pools):
        for index in pool:
            eligible[index].append(rule)
    # Questions guaranteed by an all-matches rule contribute no additional points.
    cost = {i: 0 if i in mandatory else bank[i]["points"] for i in eligible}
    candidates = [i for i in eligible if cost[i] is not None and cost[i] <= target - base_points]
    scores = sorted(cost[i] for i in candidates)
    required = sum(counts)
    if (not required or len(scores) < required
            or not sum(scores[:required]) <= target - base_points <= sum(scores[-required:])):
        raise ExamError(impossible)
    rng.shuffle(candidates)
    for index in candidates:
        points = cost[index]
        for state in tuple(parents):
            used, score = state
            if score + points > target:
                continue
            for rule in eligible[index]:
                if used[rule] >= counts[rule]:
                    continue
                updated = list(used)
                updated[rule] += 1
                new = (tuple(updated), score + points)
                if new not in parents:
                    parents[new] = (state, rule, index)
        if goal in parents:
            groups = [[] for _ in counts]
            while goal != start:
                goal, rule, index = parents[goal]
                groups[rule].append(index)
            return groups
    raise ExamError(impossible)


def quota_includes_all(rule):
    if not isinstance(rule, dict):
        return False
    count = rule.get("count")
    return count is None or (type(count) is int and count == 0) or (isinstance(count, str) and not count.strip())


def _draw_quotas(bank, quotas, rng, target=None):
    if not isinstance(quotas, list) or not quotas:
        raise ExamError("quotas must be a nonempty array")
    pools, slot_rules, counts = [], [], []
    all_matches = {}
    for i, rule in enumerate(quotas, 1):
        if not isinstance(rule, dict) or rule.keys() - {"count", "match"}:
            raise ExamError(f"quota {i}: expected optional count and match fields")
        count = 0 if quota_includes_all(rule) else rule["count"]
        match = rule.get("match", {})
        if type(count) is not int or count < 0:
            raise ExamError(f"quota {i}: count must be a nonnegative integer or blank")
        if not isinstance(match, dict) or match.keys() - {"unit", "difficulty", "type", "points"}:
            raise ExamError(f"quota {i}: match accepts unit, difficulty, type and points")
        filters = {}
        for key, value in match.items():
            if key in ("unit", "difficulty") and isinstance(value, list):
                if any(not isinstance(item, str) or not item.strip() for item in value):
                    raise ExamError(f"quota {i}: {key} entries must be nonempty strings")
                if value:
                    filters[key] = set(value)
                continue
            if key == "points":
                if type(value) is not int or value < 0:
                    raise ExamError(f"quota {i}: points must be a nonnegative integer")
            elif not isinstance(value, str) or not value.strip():
                raise ExamError(f"quota {i}: {key} must be a nonempty string")
            filters[key] = {value}
        candidates = [n for n, q in enumerate(bank) if all(q[k] in allowed for k, allowed in filters.items())]
        if len(candidates) < count:
            raise ExamError(f"quota {i}: requested {count}, only {len(candidates)} match {match}")
        if len(slot_rules) + count > len(bank):
            raise ExamError(f"quota {i}: the bank has too few distinct questions to fill all slots")
        if count:
            rng.shuffle(candidates)
            pools.append(candidates)
        else:
            all_matches[i - 1] = candidates
            pools.append([])
        slot_rules.extend([i - 1] * count)
        counts.append({"match": match, "available": len(candidates), "selected": count})

    groups = _allocate_slots(pools, slot_rules)
    if target is not None:
        mandatory = {index for pool in all_matches.values() for index in pool}
        chosen = mandatory.union(index for group in groups for index in group)
        scores = [bank[index]["points"] for index in chosen]
        if None in scores or sum(scores) != target:
            groups = _score_draw(bank, pools, counts, target, rng, mandatory)

    # Fixed quotas own their draws. Assign remaining matches once, in blueprint order.
    used = {index for group in groups for index in group}
    for rule, pool in all_matches.items():
        groups[rule] = [index for index in pool if index not in used]
        used.update(groups[rule])
        counts[rule]["selected"] = len(groups[rule])
    return [bank[index] for group in groups for index in group], counts


def _allocate_slots(pools, slot_rules):
    # A broad quota may initially take the only candidate for a narrower quota.
    # Reassign previous slots along an alternating path until a free question is found.
    allocation = {}
    owners = {}
    remaining = [deque(pool) for pool in pools]
    for start in range(len(slot_rules)):
        free = remaining[slot_rules[start]]
        while free and free[0] in owners:
            free.popleft()
        if free:
            index = free.popleft()
            allocation[start] = index
            owners[index] = start
            continue
        pending = deque([start])
        parent = {start: None}
        seen = set()
        while pending:
            slot = pending.popleft()
            for index in pools[slot_rules[slot]]:
                if index in seen:
                    continue
                seen.add(index)
                if index not in owners:
                    while slot is not None:
                        previous = allocation.get(slot)
                        owners[index] = slot
                        allocation[slot] = index
                        slot, index = parent[slot], previous
                    break
                other = owners[index]
                if other not in parent:
                    parent[other] = slot
                    pending.append(other)
            else:
                continue
            break
        else:
            raise ExamError(f"quota {slot_rules[start] + 1}: overlapping quotas need more distinct questions")
    groups = [[] for _ in pools]
    for slot, rule in enumerate(slot_rules):
        groups[rule].append(allocation[slot])
    return groups


def assemble(bank, passages, *, question_range=None, random_count=None, seed=None,
             blueprint_path=None, total_points=None, sections=None):
    if total_points is not None and (type(total_points) is not int or total_points < 0):
        raise ExamError("expected total_points must be a nonnegative integer")
    passage_sections = {}
    for q in bank:
        if q["section"] and q["section"] not in (sections or {}):
            raise ExamError(f"unknown section {q['section']!r}")
        if q["passage_id"] and passage_sections.setdefault(q["passage_id"], q["section"]) != q["section"]:
            raise ExamError("questions sharing a passage_id must belong to the same section")
        if q["passage_id"] and q["passage_id"] not in passages:
            raise ExamError(f"bank position {q['position']}: unknown passage_id {q['passage_id']!r}")
    if seed is None and (random_count is not None or blueprint_path is not None):
        seed = random.SystemRandom().getrandbits(63)
    quotas = []
    if blueprint_path is not None:
        if question_range is not None or random_count is not None:
            raise ExamError("choose either a blueprint, a range, or a random count")
        plan = read_json_object(blueprint_path)
        if plan.keys() - {"quotas", "total_points"}:
            raise ExamError(f"{blueprint_path}: expected quotas and optional total_points")
        if "total_points" in plan:
            if type(plan["total_points"]) is not int or plan["total_points"] < 0:
                raise ExamError(f"{blueprint_path}: total_points must be a nonnegative integer")
            if total_points is not None and total_points != plan["total_points"]:
                raise ExamError("conflicting expected point totals")
            total_points = plan["total_points"]
        selected, quotas = _draw_quotas(bank, plan.get("quotas"), random.Random(seed), total_points)
    elif random_count is not None and question_range is None and total_points is not None:
        _integer(random_count, "random count", 1)
        selected, _ = _draw_quotas(bank, [{"count": random_count}], random.Random(seed), total_points)
    else:
        selected = select_questions(bank, question_range=question_range, random_count=random_count, seed=seed)
    missing = sum(q["points"] is None for q in selected)
    points = sum(q["points"] or 0 for q in selected)
    if total_points is not None:
        if type(total_points) is not int or total_points < 0:
            raise ExamError("expected total_points must be a nonnegative integer")
        if missing or points != total_points:
            raise ExamError(f"expected {total_points} points, selected {points} ({missing} unscored questions)")

    by_section = defaultdict(list)
    for q in selected:
        by_section[q["section"]].append(q)
    selected = [q for group in by_section.values() for q in group]
    groups = defaultdict(list)
    for q in sorted(selected, key=lambda q: q["position"]):
        if q["passage_id"]:
            groups[q["passage_id"]].append(q)
    ordered = []
    for q in selected:
        pid = q["passage_id"]
        if not pid:
            ordered.append(q)
        elif pid in groups:
            members = groups.pop(pid)
            start = len(ordered) + 1
            passage = passages[pid]
            first = dict(members[0], shared_blocks=passage["blocks"], shared_span=passage["span_columns"],
                         passage_end=start + len(members) - 1)
            ordered.extend([first, *members[1:]])
    report = {
        "count": len(ordered), "points": points, "unscored": missing, "seed": seed, "quotas": quotas,
        "missing_answers": [i for i, q in enumerate(ordered, 1) if (any(s["answer"] is None for s in q["subquestions"])
                            or (not q["subquestions"] and q["answer"] is None))],
        "questions": [{"number": i, "position": q["position"], "id": q["id"] or None,
                       "points": q["points"]} for i, q in enumerate(ordered, 1)],
    }
    return ordered, report
