"""Read a synthetic P7 evidence directory. Never authorize or run a comparison.

PYTHONPATH=scion:. python -B scion/tools/p7_prospective_isolation.py BUNDLE
The fixture in test_p7_prospective_isolation.py defines the small offline input format.
"""

from __future__ import annotations

import argparse
import ast
import json
import stat
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from tools.p7_synthetic_cases import GENERATORS, case_key, reproduce

INVALID = (
    OSError,
    KeyError,
    TypeError,
    ValueError,
    IndexError,
    OverflowError,
    RecursionError,
)
SIDES = ("baseline", "candidate")
SPLITS = ("frozen", "retained")
EVENTS = ("plan", "start", "terminal", "reviews", "lock", "draw", "panel", "cutoff")
ROOT_ENTRIES = {
    "plan.json",
    "events.json",
    "terminal.json",
    "random-source.json",
    "panel.json",
    "access.json",
    "exposures.json",
    "history",
    "research",
    "lock",
    "draw",
    "panel",
    "inputs",
    "observed",
}


def _require(condition):
    if not condition:
        raise ValueError("invalid evidence")


def _object(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs))
    return obj


def _decode(data):
    return json.loads(data, object_pairs_hook=_object, parse_constant=lambda _: _require(False))


def _path(root, ref):
    """Allow canonical relative paths to ordinary files/directories only."""
    _require(type(ref) is str and ref and ref == Path(ref).as_posix())
    relative = Path(ref)
    _require(relative.parts and not relative.is_absolute() and ".." not in relative.parts)
    current = root
    for part in relative.parts:
        current /= part
        _require(not stat.S_ISLNK(current.lstat().st_mode))
    return current


def _bytes(root, ref, *, frozen=False):
    path = _path(root, ref)
    info = path.stat()
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    if frozen:
        _require(not info.st_mode & 0o222)
    return path.read_bytes()


def _json(root, ref):
    return _decode(_bytes(root, ref, frozen=True))


def _tree(root, directory, *, frozen=False):
    base = _path(root, directory)
    result = {}

    def collect(folder):
        _require(folder.is_dir())
        for p in folder.iterdir():
            name = p.relative_to(root).as_posix()
            if _path(root, name).is_dir():
                collect(p)
            else:
                result[p.relative_to(base).as_posix()] = _bytes(root, name, frozen=frozen)

    collect(base)
    _require(result)
    return result


def _positive(n):
    _require(type(n) is int and n > 0)
    return n


def _id(value):
    _require(type(value) is str and value.isascii() and value.replace("-", "").isalnum())
    return value


@dataclass
class Findings:
    conflicts: set[str] = field(default_factory=set)
    gaps: set[str] = field(default_factory=set)
    counts: Counter = field(default_factory=Counter)
    missing_paths: set[str] = field(default_factory=set)

    def report(self):
        if self.conflicts:
            prospective = "conflict"
            overlap = {
                "case_source_overlap",
                "case_bytes_overlap",
                "case_content_overlap",
                "research_access",
            }
            history = "conflict" if self.conflicts & overlap else "unverified"
        elif self.gaps:
            history = prospective = "unverified"
        else:
            history = "unverified" if self.missing_paths else "recorded_cases_disjoint"
            prospective = "recorded_draw_consistent"
        return {
            "scope": "synthetic_preconfirmation_only",
            "global_history": history,
            "prospective_draw": prospective,
            "counts": {
                **self.counts,
                "historical_missing_paths": len(self.missing_paths),
            },
            "conflicts": sorted(self.conflicts),
            "evidence_gaps": sorted(
                self.gaps | ({"historical_bytes_missing"} if self.missing_paths else set())
            ),
            "admission": False,
            "effect": "untested",
        }


@dataclass
class Cases:
    paths: set[str] = field(default_factory=set)
    origins: set[str] = field(default_factory=set)
    payloads: set[bytes] = field(default_factory=set)
    normalized: set[tuple] = field(default_factory=set)

    def compare(self, ref, origin, raw, findings, *, panel=False):
        if ref in self.paths or origin in self.origins:
            findings.conflicts.add("case_source_overlap")
        if raw is None:
            return
        if raw in self.payloads:
            findings.conflicts.add("case_bytes_overlap")
        try:
            key = case_key(_decode(raw))
        except INVALID:
            findings.gaps.add("unsupported_case")
            return
        if key in self.normalized:
            findings.conflicts.add("case_content_overlap")
        if panel:
            self.paths.add(ref)
            self.origins.add(origin)
            self.payloads.add(raw)
            self.normalized.add(key)


def _timeline(root):
    times = _json(root, "events.json")
    _require(isinstance(times, list) and [r["event"] for r in times] == list(EVENTS))
    clock = {r["event"]: _positive(r["at"]) for r in times}
    _require(list(clock.values()) == sorted(set(clock.values())))
    return clock


def _selection(root, plan, terminal, clock, findings):
    locked = _json(root, "lock/comparisons.json")
    _require(
        set(plan)
        == {
            "schema",
            "at",
            "slots",
            "history_uses",
            "planned",
            "budget",
            "generators",
            "random_source",
            "positions",
        }
    )
    _require(set(locked) == {"at", "slots", "budget"})
    _require(set(terminal) == {"at", "reviews_at", "actual", "outcomes"})
    if _bytes(root, "plan.json") != _bytes(root, "lock/plan.json", frozen=True):
        findings.conflicts.add("plan_changed")
    _require(plan["at"] == clock["plan"] and terminal["at"] == clock["terminal"])
    _require(terminal["reviews_at"] == clock["reviews"] and locked["at"] == clock["lock"])
    if _positive(locked["budget"]) != _positive(plan["budget"]):
        findings.conflicts.add("budget_changed")
    slots = {}
    comparisons = []
    for row, result in zip(plan["slots"], terminal["outcomes"], strict=True):
        _require(set(row) == {"slot", "problem", "reserved"} and set(result) == {"slot", "outcome"})
        slot, problem, reserved = _id(row["slot"]), row["problem"], row["reserved"]
        _require(slot not in slots and problem in GENERATORS and type(reserved) is bool)
        _require(result["slot"] == slot)
        outcome = result["outcome"]
        _require(
            outcome
            in (
                "not_run",
                "no_candidate",
                "nomination_incomplete",
                "nominated",
                "driver_unsupported",
            )
        )
        slots[slot] = (problem, outcome)
        if reserved and outcome == "nominated":
            comparisons.append(slot)
    _require(comparisons and sum(r["reserved"] for r in plan["slots"]) <= plan["budget"])
    if locked["slots"] != comparisons:
        findings.conflicts.add("comparison_substitution")
    findings.counts.update(allocated=len(slots), comparisons=len(comparisons))
    return slots, comparisons


def _json_literal_cases(value):
    """Inspect string/byte literals without executing calls such as json.loads."""
    raw = value.encode("utf-8") if isinstance(value, str) else value
    if not raw.lstrip().startswith((b"{", b"[")):
        return
    try:
        parsed = _decode(raw)
    except ValueError:
        # Partial format strings such as "[" need not be embedded inputs.
        if b'"nodes"' in raw or b'"orders"' in raw:
            yield raw
        return
    pending = [(parsed, raw)]
    while pending:
        item, original = pending.pop()
        if isinstance(item, dict):
            if "nodes" in item or "orders" in item:
                yield original if original is not None else json.dumps(item).encode()
            else:
                pending.extend((child, None) for child in item.values())
        elif isinstance(item, list):
            pending.extend((child, None) for child in item)


def _sources(root, comparisons, panel, findings):
    """Compare complete trees and inspect stored cases without running source."""
    sources = _tree(root, "research")
    lock = _path(root, "lock")
    _require({p.name for p in lock.iterdir()} == {"plan.json", "comparisons.json", *comparisons})
    for slot in comparisons:
        _require({p.name for p in _path(lock, slot).iterdir()} == set(SIDES))
    locked = _tree(root, "lock", frozen=True)
    expected = {f"{slot}/{side}" for slot in comparisons for side in SIDES}
    _require({"/".join(k.split("/")[:2]) for k in locked if "/" in k} == expected)
    for slot in comparisons:
        for side in SIDES:
            prefix = f"{slot}/{side}/"
            original = {k: v for k, v in sources.items() if k.startswith(prefix)}
            copy = {k: v for k, v in locked.items() if k.startswith(prefix)}
            if not original or original != copy:
                findings.conflicts.add("tree_changed")
    for name, data in sources.items():
        if data in panel.payloads:
            findings.conflicts.add("case_bytes_overlap")
        if name.endswith(".json"):
            panel.compare(name, None, data, findings)
        elif name.endswith(".py"):
            for node in ast.walk(ast.parse(data.decode("utf-8"))):
                if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
                    for raw in _json_literal_cases(node.value):
                        panel.compare(name, None, raw, findings)
                if isinstance(node, ast.Dict) and any(
                    isinstance(k, ast.Constant) and k.value in ("nodes", "orders") for k in node.keys
                ):
                    panel.compare(name, None, json.dumps(ast.literal_eval(node)), findings)
        else:
            findings.gaps.add("unsupported_source")


def _panel(root, plan, clock, slots, comparisons, findings):
    # Exactly one input file delivered by the simulated external source.
    record = _json(root, "random-source.json")
    _require(record == {"source": "external-once", "at": clock["draw"], "ref": "draw/input.bin"})
    positions = plan["positions"]
    _require(plan["random_source"] == record["source"] and plan["generators"] == GENERATORS)
    random_files = _tree(root, "draw", frozen=True)
    raw = random_files["input.bin"]
    _require(len(random_files) == 1 and len(raw) == len(positions) * 16)
    seeds = [int.from_bytes(raw[i : i + 16], "big") for i in range(0, len(raw), 16)]
    if len(set(seeds)) != len(seeds):
        findings.conflicts.add("duplicate_generation_seed")
    manifest = _json(root, "panel.json")
    _require(set(manifest) == {"at", "positions"} and manifest["at"] == clock["panel"])
    files = _tree(root, "panel", frozen=True)
    if set(files) != {f"{i}.json" for i in range(len(positions))}:
        findings.conflicts.add("panel_inventory")
    cases = Cases()
    splits = defaultdict(list)
    for i, (position, actual, seed) in enumerate(zip(positions, manifest["positions"], seeds, strict=True)):
        _require(set(position) == {"problem", "split", "template"})
        problem, split = position["problem"], position["split"]
        _require(split in SPLITS)
        splits[problem, split].append(position["template"])
        origin, expected = reproduce(problem, position["template"], seed)
        ref = f"panel/{i}.json"
        body = files.get(f"{i}.json")
        if body is None:
            findings.gaps.add("missing_panel_file")
        elif body != expected:
            findings.conflicts.add("draw_differs")
        cases.compare(ref, origin, body, findings, panel=True)
        readings = {slot: dict.fromkeys(SIDES, ref) for slot in comparisons if slots[slot][0] == problem}
        _require(readings)
        if actual != {**position, "origin": origin, "readings": readings}:
            findings.conflicts.add("panel_binding")
        findings.counts["positions"] += 1
    for problem in {slots[slot][0] for slot in comparisons}:
        _require(splits[problem, "frozen"] and splits[problem, "frozen"] == splits[problem, "retained"])
    return cases


def _exposures(root, plan, terminal, clock, slots, panel, findings):
    history = _json(root, "history/terminal.json")
    ended = _positive(history["ended"])
    _require(ended < clock["plan"] and history["uses"] and history["uses"] == plan["history_uses"])
    refs = _json(root, "exposures.json")
    _require(isinstance(refs, dict))
    inputs = _tree(root, "inputs", frozen=True)
    observed = _tree(root, "observed", frozen=True)
    # Also look for known matches in unlisted files or in the surviving side
    # of a broken source-to-observation link.
    for folder, contents in (("inputs", inputs), ("observed", observed)):
        for name, raw in contents.items():
            panel.compare(f"{folder}/{name}", None, raw, findings)
    known_inputs, known_observed = set(), set()
    seen, planned, actual, old_origins = set(), set(), set(), set()
    pairs = defaultdict(dict)
    for phase, rows in (
        ("history", history["uses"]),
        ("planned", plan["planned"]),
        ("actual", terminal["actual"]),
    ):
        _require(type(rows) is list)
        for row in rows:
            event, source, origin = _id(row["event"]), row["path"], row["origin"]
            _require(
                event not in seen
                and type(origin) is str
                and origin
                and origin == origin.strip()
                and origin.lower() != "unknown"
            )
            fields = {"event", "path", "origin", "at"}
            seen.add(event)
            at = _positive(row["at"])
            findings.counts[phase + "_uses"] += 1
            if phase == "history":
                _require(at <= ended)
            else:
                fields.add("slot")
                slot = row["slot"]
                _require(slot in slots)
                if phase == "planned":
                    _require(at <= clock["plan"])
                    planned.add(slot)
                else:
                    fields.add("side")
                    _require(clock["start"] <= at <= clock["terminal"] and slots[slot][1] != "not_run")
                    actual.add(slot)
                    side = row["side"]
                    if side != "public":
                        fields.add("pair")
                        group = pairs[slot, _id(row["pair"])]
                        _require(side in SIDES and side not in group)
                        group[side] = event
                if source in findings.missing_paths or origin in old_origins:
                    findings.gaps.add("current_historical_dependency")
            _require(set(row) == fields)
            panel.compare(source, origin, None, findings)
            if event not in refs:
                findings.gaps.add("missing_use")
                continue
            ref = refs[event]
            try:
                expected = f"{event}.json"
                name = Path(source).name
                _require(source == f"inputs/{_id(Path(source).stem)}.json")
                if ref is None:
                    _require(phase == "history" and name not in inputs and expected not in observed)
                    findings.missing_paths.add(source)
                    old_origins.add(origin)
                    findings.counts["historical_missing_uses"] += 1
                    continue
                _require(ref == f"observed/{expected}")
                known_inputs.add(name)
                known_observed.add(expected)
                if observed[expected] != inputs[name]:
                    findings.conflicts.add("exposure_bytes_changed")
            except INVALID:
                findings.gaps.add("unverified_use")
    started = {k for k, (_, state) in slots.items() if state != "not_run"}
    if (
        set(refs) != seen
        or planned != set(slots)
        or actual != started
        or set(inputs) != known_inputs
        or set(observed) != known_observed
    ):
        findings.gaps.add("exposure_coverage")
    for sides in pairs.values():
        if set(sides) != set(SIDES) or None in (
            observed.get(sides["baseline"] + ".json"),
            observed.get(sides["candidate"] + ".json"),
        ):
            findings.gaps.add("missing_actual_side")
        elif observed[sides["baseline"] + ".json"] != observed[sides["candidate"] + ".json"]:
            findings.conflicts.add("actual_side_mismatch")


def _access(root, clock, findings):
    # These are fixture process records, not a claim about the live machine.
    expected = {
        (phase, resource, role, action)
        for phase in ("before", "after")
        for resource in ("inputs", "results")
        for role, actions in (
            ("research", ("list", "read", "alias", "write")),
            ("evaluator", ("read",)),
        )
        for action in actions
    }
    for row in _json(root, "access.json"):
        at = _positive(row["at"])
        if clock["plan"] < at < clock["start"]:
            phase = "before"
        elif clock["panel"] < at <= clock["cutoff"]:
            phase = "after"
        else:
            phase = "outside"
        key = phase, row["resource"], row["role"], row["operation"]
        if key not in expected:
            findings.conflicts.add("unexpected_access")
            continue
        expected.remove(key)
        code = row["errno"]
        _require(type(code) is int)
        if row["role"] == "research" and code == 0:
            findings.conflicts.add("research_access")
        elif code != (13 if row["role"] == "research" else 0):
            findings.gaps.add("probe_inconclusive")
        findings.counts["access_probes"] += 1
    if expected:
        findings.gaps.add("missing_probe")


def audit(root: Path) -> dict:
    """Mechanical checks only. Never emit input paths, raw values or exceptions."""
    findings = Findings()
    try:
        _require(root.is_dir() and not root.is_symlink())
        plan = _json(root, "plan.json")
        _require(plan["schema"] == "p7-synthetic-v1")
        if {p.name for p in root.iterdir()} != ROOT_ENTRIES:
            findings.gaps.add("bundle_inventory")
        if {p.name for p in _path(root, "history").iterdir()} != {"terminal.json"}:
            findings.gaps.add("history_inventory")
        clock = _timeline(root)
        terminal = _json(root, "terminal.json")
        slots, comparisons = _selection(root, plan, terminal, clock, findings)
        panel = _panel(root, plan, clock, slots, comparisons, findings)
    except INVALID:
        findings.gaps.add("plan_or_draw_unverified")
    else:
        try:
            _sources(root, comparisons, panel, findings)
        except (*INVALID, SyntaxError):
            findings.gaps.add("source_unverified")
        try:
            _exposures(root, plan, terminal, clock, slots, panel, findings)
        except INVALID:
            findings.gaps.add("exposure_unverified")
        try:
            _access(root, clock, findings)
        except INVALID:
            findings.gaps.add("access_unverified")
    return findings.report()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    report = audit(parser.parse_args().bundle)
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(0 if report["prospective_draw"] == "recorded_draw_consistent" else 1)
