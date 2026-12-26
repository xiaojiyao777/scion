"""Read native public traces offline. No execution of campaign code or material."""

import base64
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from scion.observation.material_prompt import render_public_data
from scion.observation.research_set import navigation


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(a, b):
    def encode(value):
        return json.dumps(value, allow_nan=False, sort_keys=True)

    return encode(a) == encode(b)


def path(root, name):
    parts = str(name).split("/")
    require(not root.is_symlink(), "linked root")
    for part in parts:
        require(part not in ("", ".", ".."), "unsafe path")
        root /= part
        require(not root.is_symlink(), "linked path")
    return root


def binary(root, name):
    file = path(root, name)
    require(file.is_file() and file.stat().st_nlink == 1, "missing or linked file")
    return file.read_bytes()


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate JSON key")
    return data


def read(root, name):
    value = json.loads(binary(root, name), object_pairs_hook=unique)
    json.dumps(value, allow_nan=False)
    return value


def tree(root, name):
    folder = path(root, name)
    files = {}
    for item in folder.rglob("*"):
        require(not item.is_symlink(), "linked tree")
        if not item.is_dir():
            key = item.relative_to(folder).as_posix()
            files[key] = binary(folder, key)
    require(files, "empty snapshot")
    return files


@dataclass
class Turn:
    number: int
    session: int
    phase: str
    question: str
    response: dict
    state: dict
    limits: dict
    editable: dict | None
    index: dict
    approved: dict | None
    public_delta: list
    state_delta: list
    ok: bool


@dataclass
class Timeline:
    root: Path
    public: Path
    turns: dict = field(default_factory=dict)
    delivered: dict = field(default_factory=dict)

    def at(self, number):
        require(type(number) is int and number in self.turns, "missing turn")
        turn = self.turns[number]
        require(turn.ok, "failed request")
        return turn

    def after(self, turn):
        nxt = self.at(turn.number + 1)
        require(nxt.session == turn.session, "session ended before feedback")
        return nxt

    def receipt(self, turn, ref):
        return self.delivered.get((turn.session, ref))


def _pages(turn, prev, limits, options):
    limit = limits["max_read_bytes"]
    for i, result in enumerate(turn.public_delta):
        if result.get("action") != "read_research" or result.get("ok") is not True:
            continue
        require(prev and prev.ok, "missing read request")
        request = prev.response
        via = result.get("via")
        if via:
            require(
                i == 1
                and len(turn.public_delta) == 2
                and via in ("read_checker", "read_script")
                and request.get(via) is True
                and via in options,
                "unrequested readback",
            )
            first = turn.public_delta[0]
            require(first["ok"] is True and first["action"] == request["action"], "failed parent")
            if via == "read_checker":
                ref = first["ref"].removesuffix("public.json") + "checker.result"
                require(
                    request["action"] == "observe"
                    and request["mode"] == "subject_run"
                    and ref in first["output_refs"],
                    "wrong checker",
                )
            else:
                require(request["action"] == "write_research" and request["kind"] == "script", "wrong script")
                ref = first["ref"]
            yield result, ref, 0, min(limit, 4096)
        else:
            require(len(turn.public_delta) == 1 and request["action"] == "read_research", "wrong read action")
            if "pages" in request:
                require(
                    "pages" in options
                    and turn.phase == "hypothesis"
                    and set(request) == {"action", "pages"}
                    and 1
                    <= len(request["pages"])
                    <= min(8, limits["max_collection_items"], limits["max_files_per_action"])
                    and all(set(p) == {"ref", "offset", "length"} for p in request["pages"]),
                    "page permissions",
                )
                pairs = list(zip(result["pages"], request["pages"], strict=True))
            else:
                pairs = [(result, request)]
            require(sum(item["length"] for _, item in pairs) <= limit, "read budget")
            for page, item in pairs:
                ref = item["ref"]
                require(
                    ref in prev.index and same(prev.index[ref], turn.index[ref]), "invisible or changed ref"
                )
                yield page, ref, item["offset"], item["length"]


def _receive(log, ranges, turn, page, ref, start, length):
    entry = turn.index[ref]
    require(
        entry.get("availability", "available") == "available"
        and (turn.phase == "hypothesis" or not ref.startswith("continuity/")),
        "invisible material",
    )
    raw = binary(log.public, ref)
    require(
        type(start) is int and type(length) is int and length > 0 and 0 <= start <= len(raw), "read bounds"
    )
    end = min(len(raw), start + length)
    expected = {
        "ref": ref,
        "offset": start,
        "next_offset": end,
        "complete": end == len(raw),
        "total_bytes": len(raw),
        "encoding": "base64",
        "data": base64.b64encode(raw[start:end]).decode(),
    }
    require(
        same(entry["bytes"], len(raw)) and same(expected, {k: page[k] for k in expected}), "page mismatch"
    )
    if "text" in page:
        require(
            page.get("via") == "read_checker" and end == len(raw) and page["text"].encode() == raw,
            "text mismatch",
        )
    if not turn.ok:
        return
    parts = ranges.setdefault(ref, [])
    parts.append((start, end))
    edge = 0
    for low, high in sorted(parts):
        if low > edge:
            break
        edge = max(edge, high)
    if edge == len(raw) and edge:
        log.delivered.setdefault((turn.session, ref), turn.number)


def timeline(campaign):
    root = Path(campaign)
    log = Timeline(root, path(root, "public_research"))
    traces = path(root, "llm_traces")
    session = 0
    prev = None
    options = set()
    for n, f in enumerate(sorted(traces.glob("*.json")), 1):
        trace = read(traces, f.name)
        ctx = trace["structured_context"]
        public = ctx["public_observation"]
        phase = public["phase"]
        require(
            phase in ("hypothesis", "code")
            and trace["request_kind"] in (phase + "_research_turn", phase + "_research_finalize"),
            "wrong role",
        )
        state = ctx[phase + "_research"]
        question = public["research_run"]["current_question"]
        require(type(state["turn_index"]) is int, "invalid turn index")
        if state["turn_index"] == 0:
            session += 1
            old_public, old_state, ranges = [], [], {}
        else:
            require(
                prev
                and phase == prev.phase
                and question == prev.question
                and state["turn_index"] == prev.state["turn_index"] + 1
                and same(ctx.get("approved_hypothesis"), prev.approved)
                and same(public["limits"], prev.limits),
                "discontinuous session",
            )
        results = public["tool_results"]
        history = state["tool_results"]
        require(
            same(results[: len(old_public)], old_public) and same(history[: len(old_state)], old_state),
            "rewritten history",
        )
        extra = {
            k: ctx[k]
            for k in ("public_observation", "research_material_index", "research_handoff")
            if k in ctx
        }
        index = {row["ref"]: row for row in extra["research_material_index"]}
        require(len(index) == len(extra["research_material_index"]), "duplicate visible ref")
        if state["turn_index"]:
            require(
                all(ref in index and same(entry, index[ref]) for ref, entry in prev.index.items()),
                "visible ref disappeared or changed origin",
            )
        schema = {k for rule in trace["tool_schema"].get("oneOf", []) for k in rule["properties"]}
        if "pages" in schema:
            require(phase == "hypothesis" and public["materials_enabled"] is True, "navigation outside H")
            extra["research_material_navigation"] = navigation(extra["research_material_index"])
        require(
            any(
                trace["user_prompt"].endswith(render_public_data(extra, group_source_rows=group))
                for group in (False, True)
            ),
            "public prompt mismatch",
        )
        turn = Turn(
            n,
            session,
            phase,
            question,
            trace.get("response") or {},
            state,
            public["limits"],
            ctx.get("editable_source_context"),
            index,
            ctx.get("approved_hypothesis"),
            results[len(old_public) :],
            history[len(old_state) :],
            trace["ok"] is True,
        )
        require(state["turn_index"] or not (results or history), "history before session")
        for page in _pages(turn, prev, public["limits"], options):
            _receive(log, ranges, turn, *page)
        log.turns[n] = prev = turn
        old_public, old_state, options = results, history, schema
    require(log.turns, "no public traces")
    return log


@dataclass
class Measurement:
    turn: Turn
    role: str
    source: str
    checker_ref: str
    receipt: int | None
    objective: dict
    condition: dict
    budgets: dict
    subject: dict
    runner: dict
    checker: dict


def measure(log, number):
    """Physical comparison is separate from the timestamp of actual delivery."""
    turn = log.at(number)
    request = turn.response
    require(request["action"] == "observe" and request["mode"] == "subject_run", "not a subject measurement")
    nxt = log.after(turn)
    result = nxt.public_delta[0]
    require(re.fullmatch(r"observation-\d{6}/public.json", result["ref"]), "observation path")
    folder = path(log.public, result["ref"].split("/")[0])
    view = read(folder, "public.json")
    require(
        same(result, dict(view, action="observe", ok=True))
        and view["request_ref"] == folder.name + "/public_request.json"
        and same(read(folder, "public_request.json"), request),
        "observation request or view",
    )
    record = read(folder, "record.json")
    status = {
        "execution": "completed",
        "capture": "complete",
        "data": "valid",
        "reason_code": "COMPLETED",
        "mode": "subject_run",
    }
    require(all(x[k] == v for x in (view, record) for k, v in status.items()), "incomplete observation")
    role = request["source_role"]
    require(role in (("current",) if turn.phase == "hypothesis" else ("base", "draft")), "wrong role")
    source = view["source_condition"]["source_ref"]
    scope, suffix = source.split("/")
    require(scope == f"session-{turn.session:06d}" and suffix == role, "source scope")
    condition = {"role": role, "source_ref": source}
    require(same(condition, record["source_condition"]), "execution source")
    if role == "draft":
        condition["draft_revision"] = turn.state["draft_revision"]
        patch = turn.state["latest_draft_patch"]
        revision = condition["draft_revision"]
        require(patch and type(revision) is int and revision > 0, "no active draft")
        # The version number alone cannot identify the provider's actual edit.
        require(
            any(
                t.ok
                and t.session == turn.session
                and t.number < number
                and t.response.get("action") == "revise"
                and same(t.response.get("patch"), patch)
                and t.state["draft_revision"] + 1 == revision
                and same(
                    log.after(t).state_delta, [{"action": "revise", "ok": True, "draft_revision": revision}]
                )
                and same(log.after(t).state["latest_draft_patch"], patch)
                for t in log.turns.values()
            ),
            "unconfirmed draft origin",
        )
    require(same(condition, view["source_condition"]), "stale source")
    checker_ref = folder.name + "/checker.result"
    entry = nxt.index[checker_ref]
    require(
        checker_ref in view["output_refs"]
        and entry["kind"] == "output"
        and entry["phase"] == turn.phase
        and same(entry["source_condition"], condition),
        "checker binding",
    )
    limits = request["limits"]
    require(
        set(limits) == {"wall_seconds", "cpu_seconds", "memory_bytes", "output_bytes"}
        and all(same(v, record["requested_limits"][k]) for k, v in limits.items()),
        "requested limits",
    )
    budgets = {"request": record["requested_limits"]}
    for part in ("subject", "checker"):
        usage = record["usage"][part]
        require(
            usage["started"] is True and same(usage["returncode"], 0) and usage["reason_code"] == "COMPLETED",
            "unfinished " + part,
        )
        budgets[part] = usage["limits"]
    cap = turn.limits["per_action"]
    checker = turn.limits["checker"]
    expect = dict(limits, scratch_bytes=cap["scratch_bytes"])
    require(
        all(type(v) in (int, float) and 0 < v <= cap[k] for k, v in limits.items())
        and same(budgets["request"], expect)
        and same(budgets["checker"], checker),
        "reserved budget",
    )
    expect["wall_seconds"] -= turn.limits["preparation_wall_seconds"] + checker["wall_seconds"]
    for key in ("cpu_seconds", "output_bytes"):
        expect[key] -= checker[key]
    require(same(budgets["subject"], expect) and min(expect.values()) > 0, "effective subject limits")
    instance = read(log.public, request["input_ref"])
    require(
        turn.index[request["input_ref"]]["kind"] == "input"
        and same(read(folder, "input/instance.json"), instance),
        "wrong input",
    )
    args = read(folder, "input/request.json")
    if "subject_output_bytes" in args:
        require(same(args["subject_output_bytes"], expect["output_bytes"]), "diagnostics budget")
    expected = {
        "instance": instance,
        "seed": request["seed"],
        "public_args": request["public_args"],
        "source_config": args["source_config"],
    }
    require(
        type(request["seed"]) is int and all(same(args[k], v) for k, v in expected.items()), "solver binding"
    )
    solution = read(folder, "subject.result")
    check = read(folder, "checker.result")
    require(
        solution["outcome"] == "returned"
        and same(
            read(folder, "checker_input/request.json"),
            {"instance": instance, "solution": solution["solution"]},
        )
        and check["consistency"] == check["feasibility"] == "pass"
        and check["recomputed_objective"],
        "checker mismatch",
    )
    subject = tree(folder, "subject")
    require(sorted(subject) == sorted(read(folder, "source_files.json")), "source inventory")
    return Measurement(
        turn,
        role,
        scope,
        checker_ref,
        log.receipt(turn, checker_ref),
        check["recomputed_objective"],
        dict(expected, limits=limits),
        budgets,
        subject,
        tree(folder, "runner"),
        tree(folder, "checker"),
    )
