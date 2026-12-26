"""Synthetic native-shaped evidence. No provider, solver, or historical files."""

import base64
import json
from copy import deepcopy

import pytest
from scion.observation.material_prompt import render_public_data
from scion.observation.research_set import navigation
from tools.p6_loop_evidence import measure, read, timeline
from tools.p6_research_loop import ITEMS, audit, compare, verify


def save(root, name, value):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())


def page(public, ref, offset=0, length=65536):
    raw = (public / ref).read_bytes()
    data = raw[offset : offset + length]
    end = offset + len(data)
    return {
        "ref": ref,
        "offset": offset,
        "next_offset": end,
        "total_bytes": len(raw),
        "complete": end == len(raw),
        "encoding": "base64",
        "data": base64.b64encode(data).decode(),
    }


OLD = "continuity/files/set-000001/000000.bin"
LIMITS = {"wall_seconds": 10, "cpu_seconds": 5, "memory_bytes": 268435456, "output_bytes": 131072}
REQUEST = dict(LIMITS, scratch_bytes=16777216)
CHECKER = dict(REQUEST, wall_seconds=3, cpu_seconds=2, output_bytes=65536, scratch_bytes=1048576)
ACTIVE = dict(REQUEST, wall_seconds=5, cpu_seconds=3, output_bytes=65536)
ORDER = "materials/000001.input"


class Example:
    def __init__(self, root, problem):
        self.root = root
        self.problem = problem
        self.public = root / "run/public_research"
        self.question = "Does the previous explanation survive " + problem + "?"
        self.n = 0
        self.condition = {
            "instance": {"order": "new"},
            "seed": 7,
            "limits": LIMITS,
            "public_args": {"max_iterations": 30},
            "source_config": {} if problem == "cvrp" else {"operator_selection": "registry"},
        }
        save(self.public, ORDER, self.condition["instance"])

    def session(self, phase):
        self.s = getattr(self, "s", 0) + 1
        self.phase = phase
        self.index = []
        self.i = 0
        self.results = []
        self.state = {"tool_results": [], "latest_draft_patch": None, "draft_revision": 0}
        self.add(ORDER, "input", None)

    def add(self, ref, kind, source):
        item = {
            "ref": ref,
            "kind": kind,
            "phase": self.phase,
            "bytes": (self.public / ref).stat().st_size,
            "source_condition": source,
        }
        self.index.append(item)
        return item

    def send(self, response, ok=True):
        self.n += 1
        self.state["turn_index"] = self.i
        self.i += 1
        limits = {
            "per_action": REQUEST,
            "checker": CHECKER,
            "preparation_wall_seconds": 2,
            "max_read_bytes": 65536,
            "max_collection_items": 100,
            "max_files_per_action": 80,
        }
        obs = {
            "phase": self.phase,
            "limits": limits,
            "research_run": {"current_question": self.question},
            "materials_enabled": True,
            "tool_results": self.results,
        }
        extra = {"public_observation": obs, "research_material_index": self.index}
        if self.phase == "code":
            extra["research_handoff"] = []
        ctx = dict(extra, **{self.phase + "_research": self.state})
        props = {"read_checker": {}}
        if self.phase == "hypothesis":
            props["pages"] = {}
            extra["research_material_navigation"] = navigation(self.index)
        else:
            ctx["editable_source_context"] = {
                "approved_target": "solver.py",
                "target_api_guidance": "",
                "public_tests": [],
                "sources": [{"path": "solver.py", "content": "x=1", "roles": ["target"], "visible": True}],
            }
            ctx["approved_hypothesis"] = {"hypothesis_text": "test"}
        t = {
            "structured_context": ctx,
            "request_kind": self.phase + "_research_turn",
            "tool_schema": {"oneOf": [{"properties": props}]},
            "ok": ok,
            "response": response,
            "user_prompt": render_public_data(extra, group_source_rows=False),
        }
        save(self.root, f"run/llm_traces/{self.n:03}.json", t)
        return self.n

    def note(self, text):
        n = self.send({"action": "write_research", "kind": "note", "content": text})
        ref = f"materials/{n + 1:06}.note"
        save(self.public, ref, text.encode())
        self.results.append(dict(self.add(ref, "note", None), action="write_research", ok=True))
        return {"turn": n, "field": "content", "quote": text}

    def history(self, imported=False):
        self.session("code")
        self.note("Old result was stable on the original input.")
        old = self.index[-1]
        self.send({"action": "abandon", "reason": "prior limit"})
        save(self.public, "session-000001-index.json", {"entries": self.index})
        scope = "session-000001"
        row = dict(
            old,
            ref=OLD.removeprefix("continuity/"),
            availability="available",
            dependencies=[],
            missing_dependencies=[],
            session=1,
            branch="previous",
            origin_scope=scope,
            origin_ref=old["ref"],
            reference_origins=[{"scope": scope, "ref": old["ref"]}],
        )
        raw = (self.public / old["ref"]).read_bytes()
        if imported:
            save(self.root, "library/index.json", {"entries": [row]})
            save(self.root, "library/" + row["ref"], raw)
            row["origin_scope"] = "import-000001/" + scope
            row["reference_origins"].append({"scope": "import-000001", "ref": row["ref"]})
        save(self.public, OLD, raw)
        save(self.public, "continuity/index.json", {"entries": [row]})
        self.session("hypothesis")
        self.index.append(dict(row, ref=OLD))

    def pages(self, ref, ranges):
        self.send(
            {"action": "read_research", "pages": [{"ref": ref, "offset": i, "length": n} for i, n in ranges]}
        )
        self.results.append(
            {
                "action": "read_research",
                "ok": True,
                "pages": [page(self.public, ref, i, n) for i, n in ranges],
            }
        )

    def measure(self, role, deliver=True, input_ref=ORDER):
        action = dict(
            action="observe",
            mode="subject_run",
            source_role=role,
            input_ref=input_ref,
            read_checker=deliver,
            **{k: self.condition[k] for k in ("seed", "limits", "public_args")},
        )
        n = self.send(action)
        folder = f"observation-{n:06}"
        root = self.public / folder
        checker = folder + "/checker.result"
        source = {"role": role, "source_ref": f"session-{self.s:06}/{role}"}
        status = {
            "execution": "completed",
            "capture": "complete",
            "data": "valid",
            "reason_code": "COMPLETED",
            "mode": "subject_run",
        }
        usage = {"started": True, "returncode": 0, "reason_code": "COMPLETED", "limits": LIMITS}
        save(
            root,
            "record.json",
            dict(
                status,
                requested_limits=REQUEST,
                source_condition=source,
                usage={"subject": dict(usage, limits=ACTIVE), "checker": dict(usage, limits=CHECKER)},
            ),
        )
        if role == "draft":
            source["draft_revision"] = self.state["draft_revision"]
        view = dict(
            status,
            ref=folder + "/public.json",
            request_ref=folder + "/public_request.json",
            output_refs=[checker],
            source_condition=source,
        )
        save(root, "public.json", view)
        save(root, "public_request.json", action)
        save(root, "input/instance.json", self.condition["instance"])
        save(root, "input/request.json", {k: v for k, v in self.condition.items() if k != "limits"})
        save(root, "subject.result", {"outcome": "returned", "solution": [1]})
        save(root, "checker_input/request.json", {"instance": self.condition["instance"], "solution": [1]})
        save(
            root,
            "checker.result",
            {"consistency": "pass", "feasibility": "pass", "recomputed_objective": {"cost": 11}},
        )
        save(root, "source_files.json", ["solver.py"])
        save(root, "subject/solver.py", b"x=2" if role == "draft" else b"x=1")
        for part in ("runner", "checker"):
            save(root, part + "/main.py", b"pass")
        self.add(checker, "output", source)
        self.results.append(dict(view, action="observe", ok=True))
        if deliver:
            self.results.append(
                dict(
                    page(self.public, checker),
                    via="read_checker",
                    action="read_research",
                    ok=True,
                    text=(root / "checker.result").read_text(),
                )
            )
        return n

    def edit(self, x):
        patch = {
            "file_path": "solver.py",
            "action": "modify",
            "edit_intent": "exact_replace",
            "old_string": "x=1",
            "replace_all": False,
            "new_string": "x=" + str(x),
            "test_hint": "Expect lower cost.",
        }
        n = self.send({"action": "revise", "patch": patch})
        self.state.update(latest_draft_patch=patch, draft_revision=x - 1)
        self.state["tool_results"].append({"action": "revise", "ok": True, "draft_revision": x - 1})
        return n

    def code(self, deliver=True):
        self.session("code")
        prior = {"turn": self.edit(2), "field": "patch.test_hint", "quote": "lower cost"}
        numbers = [self.measure("base"), self.measure("draft", deliver)]
        update = self.note("Both cost 11. This change cannot beat the lower bound.")
        action = self.edit(3)
        self.send({"action": "ready"})
        return {"prior": prior, "measurements": numbers, "update": update, "action": action}

    def assignment(self):
        return {
            "problem": self.problem,
            "question": self.question,
            "conditions": [self.condition],
            "status": "executed",
            "campaign": "run",
        }


def bundle(root, problem="cvrp", imported=False):
    e = Example(root, problem)
    e.history(imported)
    e.pages(OLD, [(3, 300), (0, 3)])
    prior = e.note("Old result was stable. I expect 10 again on " + problem + ".")
    measurement = e.measure("current")
    update = e.note("11 exceeds 10. The old bound does not transfer to " + problem + ".")
    action = e.send({"action": "finalize_hypothesis", "hypothesis": {"hypothesis_text": "test"}})
    e.session("code")
    e.send({"action": "read_source"})
    revision = {"prior": prior, "measurements": [measurement], "update": update, "action": action}
    inheritance = {"ref": OLD, "application": prior, "action": measurement}
    witnesses = {
        "inheritance": inheritance,
        "revision": revision,
        "joint": {"revision": revision, "ref": OLD},
    }
    slot = e.assignment()
    if imported:
        slot["imports"] = {"import-000001": "library"}
    save(root, "assignment.json", {"a": slot, "b": dict(slot, status="not_run", campaign=None)})
    for name in ("first", "second"):
        review = {
            k: {"judgment": "yes", "reason": "Synthetic " + k + " example", "witness": v}
            for k, v in witnesses.items()
        }
        save(root, name + ".json", {"a": dict(review, reviewer=name), "b": None})
    save(
        root,
        "reconciliation.json",
        {"a": {k: {"judgment": "same", "reason": "Synthetic agreement"} for k in ITEMS}, "b": None},
    )
    return e


@pytest.mark.parametrize("problem", ["cvrp", "warehouse"])
@pytest.mark.parametrize("imported", [False, True])
def test_l01_l06_joint_witness(tmp_path, problem, imported):
    bundle(tmp_path, problem, imported)
    report = audit(tmp_path)
    assert report["assigned"] == 2
    assert all(v == {"supported": 1, "not_run": 1} for v in report["counts"].values())
    facts = report["slots"]["a"]["checks"][0]["inheritance"]["facts"]
    assert facts == {
        "received": 4,
        "action": "observe",
        "origin": "fresh_import" if imported else "previous_session",
    }


@pytest.mark.parametrize(
    "bad", ["order", "same", "cross", "ready", "prior", "failed", "no_receipt", "prompt", "ref", "text"]
)
def test_l02_l03_l04_no_retroactive_evidence(tmp_path, bad):
    e = bundle(tmp_path)
    if bad in ("failed", "prompt", "ref", "text", "no_receipt"):
        for n in (6, 7):
            name = f"run/llm_traces/{n:03}.json"
            t = read(tmp_path, name)
            if bad == "failed":
                t["ok"] = False
            elif bad == "prompt":
                t["user_prompt"] = "no actual result"
            else:
                ctx = t["structured_context"]
                obs = ctx["public_observation"]
                if bad == "no_receipt":
                    obs["tool_results"].pop()
                else:
                    obs["tool_results"][-1][bad] = "other"
                extra = {
                    "public_observation": obs,
                    "research_material_index": ctx["research_material_index"],
                    "research_material_navigation": navigation(ctx["research_material_index"]),
                }
                t["user_prompt"] = render_public_data(extra, group_source_rows=False)
            save(tmp_path, name, t)
        assert audit(tmp_path)["counts"]["revision"].get("supported", 0) == 0
        return
    w = read(tmp_path, "first.json")["a"]["revision"]["witness"]
    if bad == "order":
        w["prior"] = w["update"]
    if bad == "same":
        w["action"] = w["update"]["turn"]
    if bad == "cross":
        w["action"] = 8
    if bad == "prior":
        w["prior"]["quote"] = "only in prompt"
    log = timeline(tmp_path / "run")
    if bad == "ready":
        log.at(7).response = {"action": "ready"}
    with pytest.raises(ValueError):
        verify(log, e.assignment(), "revision", w)


def test_l04_missing_first_page_and_repeated_history(tmp_path):
    e = Example(tmp_path, "warehouse")
    e.history()
    e.pages(OLD, [(2, 300)])
    e.pages(OLD, [(2, 300)])
    e.pages(OLD, [(0, 2)])
    e.note("copied")
    e.send({"action": "ready"})
    log = timeline(tmp_path / "run")
    assert log.receipt(log.at(6), OLD) == 6
    assert log.receipt(log.at(1), OLD) is None


@pytest.mark.parametrize(
    "bad",
    [
        "seed",
        "limits",
        "instance",
        "public_args",
        "source_config",
        "same_tree",
        "wrong_tree",
        "wrong_base",
        "effective_limits",
        "old_revision",
        "capture",
        "checker",
        "absent",
        "status_only",
        "equal",
    ],
)
def test_l03_l05_real_pair_required(tmp_path, bad):
    e = Example(tmp_path, "warehouse")
    w = e.code(deliver=bad != "status_only")
    folder = e.public / "observation-000003"
    assignment = deepcopy(e.assignment())
    if bad in e.condition:
        assignment["conditions"][0][bad] = None
    elif bad == "same_tree":
        save(folder, "subject/solver.py", b"x=1")
    elif bad == "wrong_base":
        save(e.public / "observation-000002", "subject/solver.py", b"x=89")
    elif bad == "wrong_tree":
        save(folder, "subject/solver.py", b"x=99")
    elif bad == "effective_limits":
        for f in (e.public / "observation-000002", folder):
            record = read(f, "record.json")
            record["usage"]["subject"]["limits"]["wall_seconds"] = 999
            save(f, "record.json", record)
    elif bad == "old_revision":
        t = read(tmp_path, "run/llm_traces/003.json")
        t["structured_context"]["code_research"]["draft_revision"] = 2
        save(tmp_path, "run/llm_traces/003.json", t)
    elif bad == "capture":
        save(folder, "record.json", dict(read(folder, "record.json"), capture="partial"))
    elif bad == "checker":
        save(folder, "checker.result", dict(read(folder, "checker.result"), consistency="fail"))
    elif bad == "absent":
        (folder / "checker.result").unlink()
    if bad == "equal":
        log = timeline(tmp_path / "run")
        assert verify(log, assignment, "revision", w)["objectives"] == [{"cost": 11}] * 2
        sides = [measure(log, n) for n in (2, 3)]
        sides[1].budgets["subject"]["wall_seconds"] += 1
        with pytest.raises(ValueError):
            compare(sides, assignment["conditions"])
    else:
        with pytest.raises(ValueError):
            verify(timeline(tmp_path / "run"), assignment, "revision", w)


@pytest.mark.parametrize("bad", ["missing", "wrong_scope", "source_only", "dependency", "late", "no_import"])
def test_l06_historical_original_required(tmp_path, bad):
    e = bundle(tmp_path, imported=bad == "no_import")
    log = timeline(tmp_path / "run")
    w = read(tmp_path, "first.json")["a"]["inheritance"]["witness"]
    if bad == "missing":
        save(e.public, "materials/000002.note", b"another order")
    elif bad == "wrong_scope":
        log.at(4).index[OLD]["origin_scope"] = "session-000099"
    elif bad == "source_only":
        log.at(4).index[OLD]["kind"] = "source"
    elif bad == "dependency":
        log.at(4).index[OLD]["missing_dependencies"] = ["lost"]
    elif bad == "late":
        log.delivered[2, OLD] = 5
    with pytest.raises((ValueError, KeyError)):
        verify(log, e.assignment(), "inheritance", w)


@pytest.mark.parametrize(
    "bad",
    ["split", "different", "one_no", "disagree", "missing", "incomplete", "duplicate", "no", "wrong_slot"],
)
def test_l07_l08_reviews(tmp_path, bad):
    bundle(tmp_path)
    second = read(tmp_path, "second.json")
    if bad == "disagree":
        r = read(tmp_path, "reconciliation.json")
        r["a"]["revision"]["judgment"] = "different"
        save(tmp_path, "reconciliation.json", r)
    elif bad == "different":
        second["a"]["revision"]["witness"]["update"]["quote"] = "11 exceeds 10"
    elif bad == "split":
        for name in ("first.json", "second.json"):
            r = read(tmp_path, name)
            r["a"]["inheritance"]["witness"]["application"]["quote"] = "Old result"
            save(tmp_path, name, r)
        assert audit(tmp_path)["slots"]["a"]["result"] == {
            "inheritance": "supported",
            "revision": "supported",
            "joint": "disputed",
        }
        return
    elif bad == "missing":
        del second["a"]["revision"]["witness"]
    elif bad == "no":
        second["a"]["revision"] = {"judgment": "no", "reason": "only confirmed the prior"}
        save(tmp_path, "first.json", dict(second, a=dict(second["a"], reviewer="first")))
    elif bad == "incomplete":
        del second["b"]
    elif bad == "duplicate":
        save(tmp_path, "second.json", b'{"a":{},"a":{}}')
    elif bad == "wrong_slot":
        assignment = read(tmp_path, "assignment.json")
        assignment["a"]["question"] = "wrong question"
        save(tmp_path, "assignment.json", assignment)
    else:
        second["a"]["revision"]["judgment"] = "no"
    if bad != "duplicate":
        save(tmp_path, "second.json", second)
    if bad in ("duplicate", "incomplete", "wrong_slot"):
        with pytest.raises(ValueError):
            audit(tmp_path)
    else:
        assert audit(tmp_path)["slots"]["a"]["result"]["revision"] == ("no" if bad == "no" else "disputed")
        assert audit(tmp_path)["slots"]["a"]["result"]["joint"] == "disputed"


def test_l04_changed_origin_between_reads(tmp_path):
    e = Example(tmp_path, "warehouse")
    e.history()
    e.pages(OLD, [(0, 2)])
    e.note("inspect another file")
    e.index[-2]["origin_scope"] = "session-000300"
    e.pages(OLD, [(2, 200)])
    e.send({"action": "conclude_research"})
    with pytest.raises(ValueError, match="changed origin"):
        timeline(tmp_path / "run")


def test_l06_original_dependency_bytes_not_only_sizes(tmp_path):
    from tools.p6_research_loop import _origin

    e = bundle(tmp_path)
    log = timeline(tmp_path / "run")
    turn = log.at(4)
    previous = read(e.public, "session-000001-index.json")
    published = read(e.public, "continuity/index.json")
    (parent,) = published["entries"]
    parent["dependencies"] = ["files/set-000001/000001.bin"]
    turn.index[OLD]["dependencies"] = ["continuity/" + parent["dependencies"][0]]
    previous["entries"][-1]["dependencies"] = ["observation-000001/public.json"]
    for i, (kind, old, data) in enumerate(
        [
            ("observation", "observation-000001/public.json", b"{}"),
            ("input", "materials/000009.input", b"abc"),
        ],
        1,
    ):
        scope = "session-000001"
        ref = f"files/set-000001/{i:06}.bin"
        row = {
            "ref": old,
            "bytes": len(data),
            "source_condition": None,
            "kind": kind,
            "phase": "code",
            "dependencies": ["materials/000009.input"] if i == 1 else [],
        }
        previous["entries"].append(row)
        full = dict(
            row,
            ref=ref,
            origin_scope=scope,
            origin_ref=old,
            reference_origins=[{"scope": scope, "ref": old}],
            session=1,
            availability="available",
            missing_dependencies=[],
            dependencies=["files/set-000001/000002.bin"] if i == 1 else [],
        )
        published["entries"].append(full)
        turn.index["continuity/" + ref] = dict(
            full, ref="continuity/" + ref, dependencies=["continuity/" + r for r in full["dependencies"]]
        )
        save(e.public, old, data)
        save(e.public, "continuity/" + ref, data)
    save(e.public, "session-000001-index.json", previous)
    save(e.public, "continuity/index.json", published)
    assert _origin(log, turn, OLD, {}) == "previous_session"
    save(e.public, "materials/000009.input", b"xyz")
    with pytest.raises(ValueError, match="wrong original"):
        _origin(log, turn, OLD, {})


def test_l07_cli_preserves_denominator_and_files(tmp_path):
    import subprocess
    import sys

    bundle(tmp_path)

    def snapshot():
        return {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    before = snapshot()
    result = subprocess.run(
        [sys.executable, "-B", "-m", "tools.p6_research_loop", str(tmp_path)], capture_output=True, check=True
    )
    output = json.loads(result.stdout)
    assert output == audit(tmp_path) and snapshot() == before
    assert output["slots"]["a"]["prior_sessions_received"] == 1
    assert output["slots"]["a"]["measurements"][0]["received"] == 6


@pytest.mark.parametrize("bad", ["wrong_ref", "wrong_quote", "no_delivery", "valid"])
def test_l11_explanation_during_handoff_is_separate(tmp_path, bad):
    from tools.p6_research_loop import handoff_evidence

    e = Example(tmp_path, "warehouse")
    e.history()
    if bad != "no_delivery":
        e.pages(OLD, [(0, 300)])
    n = e.send(
        {
            "action": "finalize_hypothesis",
            "hypothesis": {"hypothesis_text": "test"},
            "research_basis": {"material_delta": "Previous test covered only fixed order."},
        }
    )
    e.session("code")
    e.send({"action": "read_source"})
    log = timeline(tmp_path / "run")
    if bad == "valid":
        assert handoff_evidence(log, n, OLD, "only fixed order")["received"] == n
    else:
        with pytest.raises(ValueError):
            handoff_evidence(
                log,
                n,
                ORDER if bad == "wrong_ref" else OLD,
                "unrelated words" if bad == "wrong_quote" else "only fixed order",
            )


@pytest.mark.parametrize("bad", ["repeat", "not_received", "valid"])
def test_l11_new_comparison_requires_another_received_result(tmp_path, bad):
    from tools.p6_research_loop import followup_evidence

    e = Example(tmp_path, "cvrp")
    e.session("hypothesis")
    assignment = deepcopy(e.assignment())
    prior = e.note("Compare seed sensitivity on the same instance.")
    first = e.measure("current")
    update = e.note("On the tie, investigate order sensitivity instead.")
    if bad != "repeat":
        e.condition["instance"] = {"order": "variant"}
        save(e.public, "materials/000099.input", e.condition["instance"])
        e.add("materials/000099.input", "input", None)
    n = e.measure(
        "current",
        deliver=bad != "not_received",
        input_ref=ORDER if bad == "repeat" else "materials/000099.input",
    )
    e.send({"action": "read_source"})
    w = {"prior": prior, "measurements": [first], "update": update, "action": n}
    log = timeline(tmp_path / "run")
    if bad == "valid":
        assert followup_evidence(log, assignment, w, e.condition)["received_followup"] == n + 1
    else:
        with pytest.raises(ValueError):
            followup_evidence(log, assignment, w, e.condition)
