"""Offline Elara comparison. No model, campaign or execution of prior materials."""

import argparse
import json
import os
import sys
import tempfile
import time
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path

import yaml
from scion.observation.config import load_public_research
from scion.observation.service import ObservationService
from scion.observation.source import SourceBinding, SourceCopier, prepare_source
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
EXPERIMENTS = REPO.parent / "scion-experiments"
OUT = EXPERIMENTS / "v05-p6-delivery-offline-20261214/wh"
A = EXPERIMENTS / "v05-p6-focus-a-sol62-20261213"
B = EXPERIMENTS / "v05-p6-focus-b-sol62-20261213"
SOURCE = REPO / "surrogate"
FRAMEWORK = REPO / "scion/scion"
PROVIDER = WarehousePublicObservationProvider()
ARGS = {"max_iterations": 150, "time_limit_sec": 2}
REGISTRY = {"operator_selection": "registry"}
OP = "operators/destroy_rebuild.py"
FIXTURE = "data/instance_development.json"
TARGET = [1, 6600]

# Repository utilities only. No old experiment entry point is called.
sys.path.insert(0, str(HERE.parent / "p6_inquiry"))
try:
    from wh_probe import checked, files, load, match_source, save
    from wh_trace import instrument, replace_once, replay, require
finally:
    sys.path.pop(0)


def matrix():
    for case in ("current", "prior"):
        for i, seed in enumerate((1, 2, 3, 17)):
            order = "RT" if i % 2 == 0 else "TR"
            for trace in (False, True):
                for arm in order[::-1] if trace else order:
                    yield {"case": case, "seed": seed, "arm": arm, "trace": trace}


def budget():
    limits = load_public_research(B / "inputs/grouped.json").budget
    return replace(
        limits,
        per_action=replace(limits.per_action, wall_seconds=8, cpu_seconds=4, memory_bytes=2**28),
        max_subject_runs=32,
        max_checker_runs=32,
        total_wall_seconds=256,
        total_cpu_seconds=128,
    )


# The solver already imports all these names. Only the temporary operator changes.
STATE = """        self.phase = phase
        self._index = 0
        self._enabled = self._small_group()
        self._last_trial = None
        self.validation_transfer_diagnostics = {
            "operator_invocations": 0,
            "eligible_vehicle_or_order_groups_seen": 0,
            "improving_move_count": 0,
        }

    def _small_group(self):
        orders = self.instance.orders
        if self.phase != 1 or self.instance.phase != 1 or not 2 <= len(orders) <= 9:
            return False
        if any(o.locked_vehicle_id is not None or o.hazard_flag or o.hazard_quantity
               for o in orders.values()):
            return False
        keys = {(o.vehicle_category, o.vehicle_subcategory, get_region(o.pickup_city),
                 o.pickup_name, o.destination_country, o.ship_method)
                for o in orders.values()}
        if len(keys) != 1:
            return False
        _, _, self._region, _, country, method = keys.pop()
        limit = self.instance.amount_limits.get(f"{country},{method}")
        if limit is not None and sum(o.declaration_amount for o in orders.values()) > limit:
            return False
        self._ids = sorted(orders)
        self._size = [calc_pallets(orders[i].spu_list) for i in self._ids]
        capacity = VEHICLE_TYPES["HQ40"].capacity
        self._total = sum(self._size)
        return (all(0 < n <= capacity for n in self._size)
                and capacity + VEHICLE_TYPES["T10"].capacity < self._total <= 2 * capacity)

    def _trial(self, solution):
        # Exactly one unordered partition replaces this original proposal.
        hq = VEHICLE_TYPES["HQ40"]
        if (solution.objective is None or len(solution.vehicles) < 2
                or solution.objective.as_tuple()[:2] <= (1, 2 * hq.cost)
                or self._index >= (1 << (len(self._ids) - 1)) - 1):
            self._enabled = False
            return None
        mask = self._index
        self._index += 1
        self._last_trial = mask
        self.validation_transfer_diagnostics["eligible_vehicle_or_order_groups_seen"] += 1
        left = [self._ids[0]]
        right = []
        load = self._size[0]
        for i, oid in enumerate(self._ids[1:]):
            if mask & (1 << i):
                left.append(oid)
                load += self._size[i + 1]
            else:
                right.append(oid)
        if max(load, self._total - load) > hq.capacity:
            return solution.deep_copy()
        self._enabled = False
        vehicles, assignment = {}, {}
        for vid, group in zip(sorted(solution.vehicles)[:2], (left, right)):
            vehicles[vid] = Vehicle(vid, hq.code, self._region, group)
            assignment.update((oid, vid) for oid in group)
        self.validation_transfer_diagnostics["improving_move_count"] += 1
        return Solution(vehicles, assignment)
"""
ENTRY = """        self.validation_transfer_diagnostics["operator_invocations"] += 1
        self._last_trial = None
        if self._enabled:
            result = self._trial(solution)
            if result is not None:
                return result
"""


def operator_text(raw):
    source = replace_once(raw, "        self.phase = phase\n", STATE)
    anchor = "        vehicle_ids = list(solution.vehicles.keys())"
    return replace_once(source, anchor, ENTRY + anchor)


def overlay(original, arm, trace):
    work = dict(original["subject"])
    if arm == "T":
        work[OP] = operator_text(work[OP].decode()).encode()
    if trace:
        code = instrument(work["vns.py"].decode())
        call = "            candidate = op.execute(sol, rng)\n"
        code = replace_once(
            code,
            call,
            call
            + """            if type(op).__name__ == "DestroyRebuild":
                tape.setdefault("trials", []).append(getattr(op, "_last_trial", None))
""",
        )
        work["vns.py"] = code.encode()
    for name in (OP, "vns.py"):
        compile(work[name], name, "exec")
    return {**original, "subject": work}


def source_copy():
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        prepare_source(
            binding=SourceBinding(SOURCE, "current", "elara", REGISTRY),
            problem_root=SOURCE,
            framework_root=FRAMEWORK,
            spec=PROVIDER.describe(),
            destination=root,
            copier=SourceCopier(forbidden_files=(), max_files=128, max_bytes=8 * 1024**2),
        )
        return {name: files(root / name) for name in ("subject", "runner", "checker")}


def published(public, name):
    index = load(public / "continuity/index.json")
    (entry,) = [
        e
        for e in index["entries"]
        if e["origin_scope"] == "session-000001" and e["origin_ref"] == name
    ]
    raw = (public / name).read_bytes()
    require(
        raw == (public / "continuity" / entry["ref"]).read_bytes() and len(raw) == entry["bytes"],
        "material drift",
    )
    return raw


def references(original):
    inputs = {}
    historical = []
    for case, root, start, fixture in (
        ("current", B, 1, "wh"),
        ("prior", A, 7, "wh-original"),
    ):
        execution = root / "operator/execution"
        terminal = load(execution / "batch-terminal.json")
        require(
            terminal["stop_reason"] is None and terminal["started"] == (4 if root == B else 8),
            "incomplete historical batch",
        )
        rows = load(execution / "results.json")["dispositions"]
        base = root / f"fixtures/{fixture}/current"
        inputs[case] = load(base / "tree" / FIXTURE)
        for n in (start, start + 1):
            slot = f"slot-{n:02}"
            public = root / "runs" / slot / "public_research"
            row = rows[n - 1]
            require(
                row["run_ref"] == slot
                and row["terminal_reason"] == "research_concluded"
                and json.loads(published(public, "materials/000001.input")) == inputs[case],
                "assignment mismatch",
            )
            if root == A:
                continue
            note = "materials/000006.note" if n == 1 else "materials/000004.note"
            text = published(public, note).decode()
            claim = load(Path(row["trace_refs"][-1]))["response"]
            require(
                claim["action"] == "conclude_research"
                and note in claim["note_refs"]
                and ("two-load exact partitioning" if n == 1 else "DestroyRebuild.execute") in text,
                "proposal drift",
            )
            for number in (3,) if n == 1 else (1, 3):
                folder = public / f"observation-{number:06}"
                match_source(folder, original)
                old = checked(folder, inputs[case], 1, ARGS)
                require(old["objective"] == [2, 8400], "historical result")
                historical.append({"folder": str(folder), **old})
    changed = deepcopy(inputs["prior"])
    require(
        [o["spu_list"][0]["quantity"] for o in changed["orders"]] == [6, 10, 8, 9, 8, 11, 7, 13, 7],
        "prior mismatch",
    )
    for o, count in zip(changed["orders"][-2:], (9, 11)):
        o["spu_list"][0]["quantity"] = count
    require(changed == inputs["current"], "extra order changes")
    spec = yaml.safe_load((B / "fixtures/wh/current/problem-v1.yaml").read_bytes())["search_space"]
    require(
        "operators/*.py" in spec["editable"] and OP not in spec["frozen"],
        "editable surface",
    )
    return inputs, historical


def tree_name(item):
    return f"{item['case']}-{item['arm']}-{'count' if item['trace'] else 'main'}"


def freeze(prepare):
    original = source_copy()
    inputs, history = references(original)
    sources = {}
    for item in matrix():
        name = tree_name(item)
        if name in sources:
            continue
        src = overlay(original, item["arm"], item["trace"])
        sources[name] = src
        root = OUT / "trees" / name
        data = json.dumps(inputs[item["case"]], ensure_ascii=False).encode()
        workspace = {**src["subject"], FIXTURE: data}
        if prepare:
            for file, raw in workspace.items():
                path = root / file
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(raw)
        require(files(root) == workspace, "tree drift")
    plan = {
        "runs": list(matrix()),
        "args": ARGS,
        "config": REGISTRY,
        "budget": asdict(budget()),
        "history": history,
    }
    if prepare:
        save(OUT / "plan.json", plan)
    require(load(OUT / "plan.json") == plan, "plan drift")
    for file in ("wh_delivery.py", "test_wh_delivery.py"):
        raw = (HERE / file).read_bytes()
        if prepare:
            with (OUT / file).open("xb") as stream:
                stream.write(raw)
        require((OUT / file).read_bytes() == raw, "program drift")
    return inputs, sources


def quantities(instance):
    sizes = {}
    for order in instance["orders"]:
        (spu,) = order["spu_list"]
        require(spu["packing_type"] == "FULL_PLT", "unexpected packing")
        sizes[order["order_id"]] = spu["quantity"]
    require(len(sizes) == 9 and sum(sizes.values()) == 79, "unexpected demand")
    return sizes


def loads(layout, instance, objective):
    sizes = quantities(instance)
    require(sorted(o for _, _, group in layout for o in group) == sorted(sizes), "coverage")
    limits = {
        "HQ40": (40, 3300),
        "HQ40_DG": (40, 6600),
        "T10": (14, 1800),
        "T5": (6, 1200),
        "T3": (3, 800),
    }
    totals = []
    cost = 0
    for vtype, region, group in layout:
        cap, price = limits[vtype]
        count = sum(sizes[o] for o in group)
        require(0 < count <= cap and region == "Shenzhen", "invalid load")
        totals.append(count)
        cost += price
    require([len(totals) - 1, cost] == objective, "value mismatch")
    return totals


def verify_trials(tape, arm, instance, counts, updates):
    positions = []
    for row in tape["rounds"]:
        offset = len(positions)
        positions.extend((offset + i, *p) for i, p in enumerate(row["proposals"], 1))
    require(len(positions) <= 6000, "proposal budget")
    calls = [(i, score, layout) for i, op, score, layout in positions if op == "DestroyRebuild"]
    trace = tape.get("trials", [])
    require(len(trace) == len(calls), "missing operator call")
    k = sum(m is not None for m in trace)
    require(k <= 255 and trace == [*range(k), *([None] * (len(calls) - k))], "trial order")
    hit = None
    loads_by_id = quantities(instance)
    ids = sorted(loads_by_id)
    for mask, (position, score, layout) in enumerate(calls[:k]):
        require(hit is None, "enumerated after hit")
        group = {ids[0]} | {o for j, o in enumerate(ids[1:]) if (mask >> j) % 2}
        if sum(loads_by_id[i] for i in group) in (39, 40):
            hit = position
            require(score == TARGET + [0], "missing feasible improvement")
            if layout is not None:
                expect = sorted([sorted(group), sorted(set(ids) - group)])
                require([v[2] for v in layout] == expect, "different partition")
    if arm == "R":
        require(k == 0 and counts is None, "trials on control")
    else:
        require(counts == [len(calls), k, int(hit is not None)], "operator counts")
    retained = any(40 * (u["round"] - 1) + u["position"] == hit for u in updates)
    return {
        "proposals": len(positions),
        "calls": len(calls),
        "trials": k,
        "random_path_calls": len(calls) - k,
        "first_call": calls[0][0] if calls else None,
        "hit": hit,
        "retained": retained,
    }


def inspect(folder, source, item, instance, plain):
    match_source(folder, source)
    record = load(folder / "record.json")
    usage = record["usage"]
    require(
        record["requested_limits"] == asdict(budget().per_action)
        and record["source_condition"] == {"role": "current", "source_ref": tree_name(item)}
        and load(folder / "public" / FIXTURE) == instance,
        "scope drift",
    )
    result = checked(folder, instance, item["seed"], ARGS)
    subject = load(folder / "subject.result")
    diag = subject["diagnostics"]["runtime"].get("operator_diagnostics", {})
    counts = None
    if item["arm"] == "T":
        op = diag.get("destroy_rebuild", {})
        counts = [
            op.get(key, 0)
            for key in (
                "operator_invocations",
                "eligible_vehicle_or_order_groups_seen",
                "improving_move_count",
            )
        ]
    details = {
        **result,
        "loads": loads(result["layout"], instance, result["objective"]),
        "counts": counts,
    }
    if item["trace"]:
        require(
            all(plain[key] == val for key, val in details.items()),
            "trace changed result",
        )
        tape = load(folder / "subject.stdout")
        ops = yaml.safe_load(source["subject"]["registry.yaml"])["operators"]
        path = replay(
            tape,
            cap=150,
            limit=30,
            width=40,
            names={o["class_name"] for o in ops},
            final=result["objective"],
            layout=result["layout"],
        )
        details.update(path, **verify_trials(tape, item["arm"], instance, counts, path["updates"]))
    for stage in ("subject", "checker"):
        cost = usage[stage]
        require(
            cost["limits"]["wall_seconds"] == 3
            and cost["limits"]["cpu_seconds"] == 2
            and cost["reason_code"] == "COMPLETED"
            and cost["returncode"] == 0,
            f"{stage} did not finish",
        )
        details[stage + "_wall"] = cost["wall_seconds"]
        details[stage + "_cpu"] = cost["cpu_seconds"]
    return dict(**details, checker="pass", record_wall=usage["total_wall_seconds"])


def summarize(rows):
    pairs = []
    for start in range(0, len(rows), 4):
        sample = rows[start : start + 4]
        require(
            len(sample) == 4 and all(r["status"] == "valid" for r in sample),
            "missing runs",
        )
        control, trial = sorted(sample[:2], key=lambda r: r["arm"])
        counted = next(r for r in sample[2:] if r["arm"] == "T")
        before, after = control["objective"], trial["objective"]
        pairs.append(
            {
                "case": control["case"],
                "seed": control["seed"],
                "R": before,
                "T": after,
                "outcome": "win" if after < before else "loss" if after > before else "tie",
                "retained": counted["retained"],
                "in_time": all(r["subject_wall"] <= 2 for r in sample[:2]),
                "observed_in_time": all(r["observe_wall"] <= 2 for r in sample[:2]),
            }
        )
    first = pairs[0]
    primary = (
        first["outcome"] == "win"
        and first["T"] == TARGET
        and first["retained"]
        and first["in_time"]
    )
    stable = primary and all(
        p["in_time"] and (p["T"] == TARGET if p["case"] == "current" else p["outcome"] != "loss")
        for p in pairs
    )
    return {"primary": primary, "stable": stable, "pairs": pairs}


def execute(service, row):
    root = OUT / "trees" / tree_name(row)
    service.problem_root = root
    binding = SourceBinding(root, "current", root.name, REGISTRY)
    raw = (root / FIXTURE).read_bytes()
    start = time.monotonic()
    try:
        response = service.observe(
            binding=binding,
            raw_input=raw,
            public_args=ARGS,
            seed=row["seed"],
            limits=service.budget.per_action,
        )
    finally:
        row["observe_wall"] = time.monotonic() - start
        save(OUT / f"wall-{row['number']:02}.json", row["observe_wall"])
    require(response["reason_code"] == "COMPLETED", response["reason_code"])


def process(check):
    records = OUT / "records"
    limits = budget()
    service = None
    rows = [dict(number=i, status="not_run", **item) for i, item in enumerate(matrix(), 1)]
    if not check:
        require(
            not any((OUT / p).exists() for p in ("failure.json", "results.json")),
            "batch already closed",
        )
        records.mkdir(exist_ok=False)
    try:
        inputs, sources = freeze(prepare=False)
        if not check:
            service = ObservationService(
                provider=PROVIDER,
                problem_root=SOURCE,
                framework_root=FRAMEWORK,
                output_root=records,
                forbidden_files=(),
                budget=limits,
            )
        main = {}
        for row in rows:
            row["status"] = "attempted"
            key = row["case"], row["seed"], row["arm"]
            if check:
                row["observe_wall"] = load(OUT / f"wall-{row['number']:02}.json")
            else:
                execute(service, row)
            folder = records / f"observation-{row['number']:06}"
            result = inspect(
                folder, sources[tree_name(row)], row, inputs[row["case"]], main.get(key)
            )
            row.update(status="valid", **result)
            if not row["trace"]:
                main[key] = row
        usage = load(OUT / "usage.json") if check else service.usage
        require(
            usage["started_subjects"] == usage["started_checkers"] == len(rows) == 32
            and usage["started_analyses"] == 0
            and usage["wall_seconds"] <= 256
            and usage["cpu_seconds"] <= 128
            and len(list(records.glob("observation-*"))) == len(rows),
            "budget mismatch",
        )
        result = {"records": rows, **summarize(rows)}
        if check:
            require(result == load(OUT / "results.json"), "result drift")
        else:
            save(OUT / "usage.json", usage)
            save(OUT / "results.json", result)
        print(usage, result["primary"], result["stable"], result["pairs"])
    except BaseException as error:
        if not check:
            for row in rows:
                if row["status"] == "attempted":
                    row.update(status="failed", reason=str(error))
                elif row["status"] == "not_run":
                    row.update(reason="batch stopped")
            save(
                OUT / "failure.json",
                {
                    "records": rows,
                    "failure": repr(error),
                    "usage": service.usage if service else None,
                },
            )
        raise


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "run", "check"])
    mode = parser.parse_args().mode
    if mode == "prepare":
        OUT.mkdir(exist_ok=True, parents=True)
        design = OUT / "design.md"
        if not design.exists():
            design.write_bytes((HERE / "wh.md").read_bytes())
        require(design.read_bytes() == (HERE / "wh.md").read_bytes(), "design drift")
        freeze(prepare=True)
    else:
        process(mode == "check")
