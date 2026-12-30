"""Phase-scoped ordinary research files and immutable provider projections."""
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import base64
import json
from pathlib import Path
import tempfile

from scion.observation import input_comparison, matched_observations, research_set
from scion.observation.config import PublicResearchStop, TERMINAL_REASONS
from scion.observation.material_prompt import render_public_data
from scion.observation.sandbox import RunLimits
from scion.observation.service import AnalysisInputTooLarge, ReservationUnavailable
from scion.observation.source import ObservationError, SourceCopier
from scion.proposal.context_snapshot import _freeze_and_validate, validate_public_research_projection

ACTIONS = frozenset({"observe", "write_research", "read_research", "search_research"})
_NO_GROUPS = object()

COUNTEREVIDENCE_GUIDE = (
    "You can explore first. What result would make you narrow or give up an explanation? "
    "If another explanation predicts something different, you can design a public test "
    "that separates them. For example, write_research with kind=input can save your own "
    "JSON variant for subject_run via input_ref. Hold unrelated conditions and budgets "
    "fixed for comparisons. An ordinary note can record your expectation before testing. "
    "After reading the checker results, consider what they support, what conflicts and "
    "what remains uncertain when choosing your next action. No test, note or change "
    "of view is required. "
)


@dataclass(frozen=True)
class ResearchHandoff:
    hypothesis: object
    source_root: str
    initial_source: bool
    entries_json: str
    measurements: tuple[matched_observations.Measurement, ...] = ()


def is_public_action(session, action):
    """Leave unsupported actions on the original proposal validation path."""
    return type(action) is str and (
        action in ACTIONS or (action == "compare_inputs" and session.controller.compare_inputs)
    )


def _keys(raw, required, optional=()):
    if type(raw) is not dict or not set(required) <= set(raw) or set(raw) - set(required) - set(optional):
        raise ObservationError("REQUEST_INVALID")


def _json(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


class PublicResearchSession:
    def __init__(self, controller, *, phase, source_root, initial_source, approved_hypothesis, handoff, branch="campaign"):
        self.controller, self.service = controller, controller.service
        self.phase, self.ordinal = phase, controller.session_count
        self.source_root, self.initial_source = source_root, initial_source
        self.approved_hypothesis = approved_hypothesis
        self.branch = branch
        self.source_condition = None
        self.entries = deepcopy(getattr(controller, "fixtures", []))
        self.handoff_entries = [] if handoff is None else json.loads(handoff.entries_json)
        self.entries.extend(deepcopy(self.handoff_entries))
        self.measurements = {} if handoff is None else {m.refs[0]: m for m in handoff.measurements}
        self.own_refs = set()
        self.results = []
        self.closed = False
        self.handoff = None
        self.pending_input = None
        self.followup = None
        self.conclusion = None
        self.research_context = None
        self.check_research_stop = None
        from scion.observation.development_materials import DevelopmentTestMaterials
        self.development_tests = DevelopmentTestMaterials(self)

    def begin_development_test(self, **kwargs):
        return self.development_tests.begin(**kwargs)

    def finish_development_test(self, **kwargs):
        return self.development_tests.finish(**kwargs)

    def capture_development_source(self, **kwargs):
        return self.development_tests.capture_source(**kwargs)

    @property
    def investigation(self):
        return self.research_context is not None and self.research_context()["run_intent"] == "investigation"

    @property
    def formal_submission_allowed(self):
        return self.research_context is None or self.research_context()["formal_submission_allowed"]

    def conclude_research(self, raw):
        from scion.observation.conclusion import conclude_research
        return conclude_research(self, raw)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.controller.continuity is not None:
            try:
                with self.service.account_host_work():
                    self.controller.continuity.publish_session(self)
                if self.service.stopped:
                    raise ObservationError("GLOBAL_RESEARCH_LIMIT")
            except (Exception, KeyboardInterrupt) as error:
                self.controller.record_material_failure(error)


    @property
    def visible(self):
        return tuple(entry["ref"] for entry in self.entries if entry.get("availability") != "unavailable")

    def _entry(self, ref, kind=None):
        if type(ref) is not str:
            raise ObservationError("REF_NOT_VISIBLE")
        entry = next((entry for entry in self.entries if entry["ref"] == ref), None)
        if entry is None or (kind is not None and entry["kind"] != kind):
            raise ObservationError("REF_NOT_VISIBLE")
        if entry.get("availability") == "unavailable":
            raise ObservationError("MATERIAL_UNAVAILABLE")
        return entry

    def _bytes(self, ref, kind=None):
        self._entry(ref, kind)
        path = self.service.materials._file(ref, self.visible)
        if path.stat().st_size > self.service.budget.max_input_bytes:
            raise ObservationError("INPUT_INVALID")
        return path.read_bytes()

    def _analysis_inputs(self, refs):
        budget = self.service.budget
        if type(refs) is not list or len(refs) > budget.max_collection_items:
            raise ObservationError("REQUEST_INVALID")
        # Resolve the entire selection before reporting a size, even if the first
        # item alone would overflow. Do not read oversized files to measure them.
        visible = self.visible
        sizes = {}
        for ref in refs:
            if type(ref) is not str or ref not in sizes:
                self._entry(ref)
                sizes[ref] = self.service.materials._file(ref, visible).stat().st_size
        # Repeated refs count each time in the raw budget but share one JSON key.
        total = sum(sizes[ref] for ref in refs)
        if total > budget.max_input_bytes:
            raise AnalysisInputTooLarge("raw_input_bytes", total, budget.max_input_bytes)
        inputs = {}
        for ref, size in sizes.items():
            with self.service.materials._file(ref, visible).open("rb") as stream:
                value = stream.read(size + 1)
            if len(value) != size:
                raise ObservationError("INPUT_INVALID")
            inputs[ref] = {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}
        return inputs

    @property
    def _linked_notes(self):
        return (self.phase == "hypothesis" and self.controller.continuity is not None
                and self.controller.link_research_notes)

    @property
    def _read_research_set(self):
        return (self.phase == "hypothesis" and self.controller.continuity is not None
                and self.controller.read_research_set)

    def _note_dependencies(self, content, refs):
        # A citation is not a read. Check visibility without opening the targets.
        budget = self.service.budget
        if (type(content) is not str or type(refs) is not list
                or len(refs) > budget.max_collection_items
                or any(type(ref) is not str for ref in refs) or len(set(refs)) != len(refs)):
            raise ObservationError("REQUEST_INVALID")
        try:
            size = len(content.encode()) + sum(len(ref.encode()) for ref in refs)
        except UnicodeError:
            raise ObservationError("REQUEST_INVALID") from None
        if size > budget.max_input_bytes:
            raise ObservationError("INPUT_INVALID")
        available = {entry["ref"]: entry.get("availability", "available") for entry in self.entries}
        for ref in refs:
            if ref not in available:
                raise ObservationError("REF_NOT_VISIBLE")
            if available[ref] == "unavailable":
                raise ObservationError("MATERIAL_UNAVAILABLE")
        return list(refs)

    def _add(self, ref, kind, *, source=None, supersedes=None, dependencies=None):
        path = self.service.materials._file(ref, (ref,))
        entry = {"ref": ref, "kind": kind, "bytes": path.stat().st_size,
                 "phase": self.phase, "source_condition": deepcopy(source if source is not None else self.source_condition)}
        if supersedes is not None:
            entry["supersedes_ref"] = supersedes
        if dependencies is not None:
            entry["dependencies"] = dependencies
        self.entries.append(entry)
        self.own_refs.add(ref)
        return deepcopy(entry)

    def execute(self, raw, *, draft=None, draft_revision=0):
        if self.closed:
            raise PublicResearchStop("INTERNAL_ERROR", phase=self.phase)
        try:
            pair = raw.get("action") == "observe" and raw.get("mode") == "compare_sources"
            with self.service.action_scope():
                if pair:
                    raw = matched_observations.first_request(self, raw, draft, draft_revision)
                result = self._execute(raw, draft=draft, draft_revision=draft_revision)
                self.persist_index()
            reason = result.get("reason_code")
            if reason in TERMINAL_REASONS:
                raise PublicResearchStop(reason, phase=self.phase)
            expected = result.pop("_checker_bytes", None)
            if expected is not None or raw.get("read_script") or raw.get("read_note"):
                result["readback"] = self._readback(raw, result, expected, draft_revision)
                # Shared exhaustion can first become visible when the read scope closes.
                if self.service.stopped:
                    raise PublicResearchStop("GLOBAL_RESEARCH_LIMIT", phase=self.phase)
            if pair:
                return matched_observations.finish_pair(self, result, draft, draft_revision)
            return result
        except (ReservationUnavailable, AnalysisInputTooLarge) as error:
            return {"action": "observe", "ok": False, "mode": error.mode, "execution": "not_started",
                    "reason_code": error.reason_code, "limit_violations": error.violations}
        except ObservationError as error:
            if error.reason_code in TERMINAL_REASONS:
                raise PublicResearchStop(error.reason_code, phase=self.phase) from None
            return {"action": raw.get("action"), "ok": False, "reason_code": error.reason_code}
        except OSError:
            raise PublicResearchStop("PERSISTENCE_ERROR", phase=self.phase) from None
        except KeyboardInterrupt:
            raise PublicResearchStop("USER_INTERRUPTED", phase=self.phase) from None
        except PublicResearchStop:
            raise
        except Exception:
            raise PublicResearchStop("INTERNAL_ERROR", phase=self.phase) from None

    def _readback(self, raw, result, expected, draft_revision):
        """Charge a normal material read after persistence, without another turn."""
        via = "read_checker" if expected is not None else "read_" + raw["kind"]
        try:
            with self.service.action_scope():
                if via in ("read_script", "read_note"):
                    return self._read_own_page(result["ref"], raw["kind"], self.source_condition,
                                               raw["content"].encode("utf-8"), via)
                role = raw["source_role"]
                condition = {"role": role, "source_ref": f"session-{self.ordinal:06d}/{role}"}
                if role == "draft":
                    if type(draft_revision) is not int or draft_revision <= 0:
                        raise ObservationError("REF_NOT_VISIBLE")
                    condition["draft_revision"] = draft_revision
                ref = result["ref"].removesuffix("public.json") + "checker.result"
                if (result["source_condition"] != condition or ref not in result["output_refs"]
                        or result["usage"]["started_checkers"] != 1):
                    raise ObservationError("REF_NOT_VISIBLE")
                return self._read_own_page(ref, "output", condition, expected, via)
        except ObservationError as error:
            if error.reason_code in TERMINAL_REASONS:
                raise
            return {"action": "read_research", "ok": False, "via": via, "reason_code": error.reason_code}

    def _read_own_page(self, ref, kind, condition, expected, via):
        entry = self._entry(ref, kind)
        if (ref not in self.own_refs or entry["phase"] != self.phase or "origin_scope" in entry
                or entry["source_condition"] != condition):
            raise ObservationError("REF_NOT_VISIBLE")
        length = min(4096, self.service.budget.max_read_bytes)
        page = self.service.read_material(ref, visible=self.visible, offset=0, length=length)
        body = base64.b64decode(page["data"], validate=True)
        if (entry["bytes"] != len(expected) or page["total_bytes"] != len(expected)
                or body != expected[:length]):
            raise ObservationError("MATERIAL_UNAVAILABLE")
        if via in ("read_checker", "read_note") and page["complete"]:
            page["text"] = body.decode("utf-8")
        return {"action": "read_research", "ok": True, "via": via, **page}

    def persist_index(self):
        self.service._json(self.service.materials.root / f"session-{self.ordinal:06d}-index.json",
            {"phase": self.phase, "entries": self.entries, "usage": deepcopy(self.service.usage)})

    def _execute(self, raw, *, draft, draft_revision):
        action = raw.get("action")
        svc = self.service
        if action == "compare_inputs" and self.controller.compare_inputs:
            _keys(raw, {"action", "refs"})
            return input_comparison.compare(self, raw["refs"])
        if action == "write_research":
            optional = {"supersedes_ref"}
            if self._linked_notes and raw.get("kind") == "note":
                optional.add("evidence_refs")
            if self.controller.note_readback and raw.get("kind") == "note":
                optional.add("read_note")
            if self.controller.script_readback and raw.get("kind") == "script":
                optional.add("read_script")
            _keys(raw, {"action", "kind", "content"}, optional)
            if type(raw.get("read_script", False)) is not bool or type(raw.get("read_note", False)) is not bool:
                raise ObservationError("REQUEST_INVALID")
            if type(raw["kind"]) is not str or raw["kind"] not in {"note", "script", "input"}:
                raise ObservationError("REQUEST_INVALID")
            if "supersedes_ref" in raw:
                self._entry(raw["supersedes_ref"])
            links = None
            if "evidence_refs" in raw:
                links = self._note_dependencies(raw["content"], raw["evidence_refs"])
            ref = svc.write_material(raw["kind"], raw["content"])
            return {"action": action, "ok": True, **self._add(
                ref, raw["kind"], supersedes=raw.get("supersedes_ref"), dependencies=links)}
        if action == "read_research":
            if "handoff_observation" in raw:
                _keys(raw, {"action", "handoff_observation"})
                pages = matched_observations.read_handoff(self, raw["handoff_observation"])
                return {"action": action, "ok": True, "pages": pages}
            if self._read_research_set and "pages" in raw:
                _keys(raw, {"action", "pages"})
                return {"action": action, "ok": True, "pages": research_set.read_pages(self, raw["pages"])}
            _keys(raw, {"action", "ref", "offset", "length"})
            self._entry(raw["ref"])
            return {"action": action, "ok": True, **svc.read_material(raw["ref"], visible=self.visible,
                offset=raw["offset"], length=raw["length"])}
        if action == "search_research":
            _keys(raw, {"action", "query", "max_matches"}, {"cursor"})
            return {"action": action, "ok": True, **svc.search_materials(raw["query"], visible=self.visible,
                max_matches=raw["max_matches"], cursor=raw.get("cursor"))}
        if action != "observe" or not self.controller.observation_enabled:
            raise ObservationError("REQUEST_INVALID")
        if raw.get("mode") == "subject_run":
            optional = {"read_checker"} if self.controller.checker_readback else set()
            match = self.controller.matched_observations and "match_ref" in raw
            fields = {"match_ref"} if match else {"input_ref", "seed", "public_args", "limits"}
            _keys(raw, {"action", "mode", "source_role", *fields}, optional)
            if type(raw.get("read_checker", False)) is not bool:
                raise ObservationError("REQUEST_INVALID")
            roles = {"current"} if self.phase == "hypothesis" else {"base", "draft"}
            if type(raw["source_role"]) is not str or raw["source_role"] not in roles:
                raise ObservationError("REQUEST_INVALID")
            role = raw["source_role"]
            if match:
                raw, inputs = matched_observations.expand_request(self, raw)
            else:
                inputs = self._bytes(raw["input_ref"], "input")
        elif raw.get("mode") == "analysis":
            _keys(raw, {"action", "mode", "script_ref", "input_refs", "limits"})
            role = "current" if self.phase == "hypothesis" else "base"
            try:
                script = self._bytes(raw["script_ref"], "script").decode("utf-8")
            except UnicodeError:
                raise ObservationError("INPUT_INVALID") from None
            inputs = self._analysis_inputs(raw["input_refs"])
        else:
            raise ObservationError("REQUEST_INVALID")
        _keys(raw["limits"], {"wall_seconds", "cpu_seconds", "memory_bytes", "output_bytes"})
        try:
            limits = RunLimits(**raw["limits"], scratch_bytes=svc.budget.per_action.scratch_bytes)
        except (TypeError, ValueError):
            raise ObservationError("REQUEST_INVALID") from None
        svc._reserve(raw["mode"], limits)
        with self.controller.selected_source(self, role, patch=draft) as binding:
            if raw["mode"] == "subject_run":
                result = svc.observe(binding=binding, raw_input=inputs, public_args=raw["public_args"],
                                     seed=raw["seed"], limits=limits,
                                     include_checker_bytes=self.controller.matched_observations or raw.get("read_checker", False))
            else:
                result = svc.analyze(binding=binding, script=script, inputs=inputs, limits=limits)
        condition = deepcopy(result["source_condition"])
        if role == "draft":
            condition["draft_revision"] = draft_revision
        # Build from allowed host fields; never merge candidate payload/check dicts.
        view = {key: result[key] for key in ("schema_version", "mode", "execution", "capture", "data", "reason_code")}
        view["source_condition"] = condition
        view["output_refs"] = list(result["output_refs"])
        stages = [value for key, value in result["usage"].items() if key in {"subject", "analysis", "checker"}]
        view["usage"] = {
            "started_subjects": int(result["usage"].get("subject", {}).get("started", False)),
            "started_analyses": int(result["usage"].get("analysis", {}).get("started", False)),
            "started_checkers": int(result["usage"].get("checker", {}).get("started", False)),
            "wall_seconds": result["usage"]["total_wall_seconds"],
            "cpu_seconds": sum(s["cpu_seconds"] for s in stages) if all(s["cpu_seconds"] is not None for s in stages) else None,
            "peak_memory_bytes": max((s["peak_memory_bytes"] for s in stages if s["peak_memory_bytes"] is not None), default=None),
            "captured_bytes": sum((svc.materials.root / ref).stat().st_size for ref in view["output_refs"]),
            "stored_bytes": svc.materials.used_bytes(),
        }
        directory = (svc.materials.root / result["ref"]).parent
        public_ref = str((directory / "public.json").relative_to(svc.materials.root))
        request_ref = str((directory / "public_request.json").relative_to(svc.materials.root))
        view["ref"] = public_ref
        view["request_ref"] = request_ref
        if "match_ref" in raw:
            view["match_ref"] = raw["match_ref"]
        view_bytes = svc._json(svc.materials.root / public_ref, view)
        request_bytes = svc._json(svc.materials.root / request_ref, raw)
        for ref in view["output_refs"]:
            self._add(ref, "output", source=condition)
        self._add(request_ref, "request", source=condition)
        observation_entry = self._add(public_ref, "observation", source=condition)
        if self.controller.continuity is not None:
            # The actual executed public tree is already frozen in this observation.
            paths = []
            for path in sorted((directory / "subject").rglob("*")):
                if path.is_file():
                    ref = str(path.relative_to(svc.materials.root))
                    self._add(ref, "source", source=condition)
                    paths.append(ref)
            dependencies = ([raw["input_ref"]] if raw["mode"] == "subject_run" else
                            [raw["script_ref"], *raw["input_refs"]])
            if "match_ref" in raw:
                dependencies.append(raw["match_ref"])
            next(e for e in self.entries if e["ref"] == observation_entry["ref"])["dependencies"] = [request_ref, *view["output_refs"], *dependencies, *paths]
        output = {"action": action, "ok": True, **view}
        if (view["mode"] == "subject_run" and view["execution"] == "completed" and view["capture"] == "complete"
                and view["data"] == "valid" and view["reason_code"] == "COMPLETED"):
            if self.controller.matched_observations:
                matched_observations.remember(self, view, raw["input_ref"], view_bytes,
                                              request_bytes, result["checker_bytes"], inputs)
            if raw.get("read_checker"):
                output["_checker_bytes"] = result["checker_bytes"]
        return output

    def record_result(self, budget, result):
        if "readback" in result:
            result = dict(result)
            page = result.pop("readback")
            self.record_result(budget, result)
            self.record_result(budget, page)
            return
        budget.record_result(result)
        self.results.append(deepcopy(result))
        # Existing state renderer is system text. New tool data belongs only in
        # the separately delimited user data block, without relaxing old guards.
        budget.results[-1] = {"action": result["action"], "ok": result["ok"],
                              "result_available_in": "public_observation"}

    def freeze_handoff(self, hypothesis, refs, *, observations=_NO_GROUPS):
        if self.closed:
            raise PublicResearchStop("INTERNAL_ERROR", phase=self.phase)
        if type(refs) is not list or any(type(ref) is not str or ref not in self.own_refs or self._entry(ref)["kind"] == "source" for ref in refs) or len(set(refs)) != len(refs):
            raise ObservationError("REF_NOT_VISIBLE")
        svc = self.service
        if svc.stopped:
            raise PublicResearchStop("GLOBAL_RESEARCH_LIMIT", phase=self.phase)
        preparing = True
        try:
            with svc.account_host_work():
                if observations is not _NO_GROUPS:
                    refs = matched_observations.expand_selection(self, refs, observations)
                preparing = False
                self.controller.handoff_count += 1
                name = f"handoff-{self.controller.handoff_count:06d}"
                temporary = Path(tempfile.mkdtemp(prefix=".handoff-", dir=svc.materials.root))
                entries = []
                for index, ref in enumerate(refs):
                    original = self._entry(ref)
                    path = svc.materials._file(ref, self.visible)
                    target = temporary / f"{index:06d}.bin"
                    # Bound before reading; file remains a regular non-alias source.
                    copier = SourceCopier(forbidden_files=(), max_files=1,
                        max_bytes=max(0, svc.budget.max_storage_bytes - svc.materials.used_bytes()))
                    copier.copy(path.parent, path.name, temporary / f"copy-{index}")
                    (temporary / f"copy-{index}" / path.name).rename(target)
                    (temporary / f"copy-{index}").rmdir()
                    selected = deepcopy(original)
                    if (self.controller.matched_observations or self.controller.public_abandon_note
                            or (self._linked_notes and selected["kind"] == "note")):
                        # C gets the selected bytes. Keep H's original dependency graph in P4.
                        selected.pop("dependencies", None)
                        selected.pop("supersedes_ref", None)
                    entries.append({**selected, "ref": f"{name}/{target.name}", "origin_ref": ref})
                svc._json(temporary / "index.json", entries)
                measurements = matched_observations.selected(self, entries)
                temporary.rename(svc.materials.root / name)
                self.handoff = ResearchHandoff(deepcopy(hypothesis), str(self.source_root),
                                               self.initial_source, _json(entries), measurements)
                return self.handoff
        except ObservationError as error:
            if preparing and error.reason_code not in TERMINAL_REASONS:
                raise
            reason = "GLOBAL_RESEARCH_LIMIT" if error.reason_code == "LIMIT_NOT_AVAILABLE" else error.reason_code
            raise PublicResearchStop(reason, phase=self.phase) from None
        except OSError:
            raise PublicResearchStop("PERSISTENCE_ERROR", phase=self.phase) from None
        except KeyboardInterrupt:
            raise PublicResearchStop("USER_INTERRUPTED", phase=self.phase) from None

    def _release_input(self):
        """Publish the preselected input once, separately from any author action."""
        raw = self.pending_input
        try:
            ref = self.service.materials.append("input", raw)
            entry = {"ref": ref, "kind": "input", "phase": "public",
                     "bytes": len(raw), "source_condition": None}
            self.entries.append(entry)
            self.persist_index()
        except ObservationError as exc:
            raise PublicResearchStop(exc.reason_code, phase=self.phase) from None
        except OSError:
            raise PublicResearchStop("PERSISTENCE_ERROR", phase=self.phase) from None
        self.controller.fixtures.append(deepcopy(entry))
        self.followup = {"followup_input_ref": ref, "followup_input": raw.decode("utf-8")}
        self.pending_input = None

    def augment(self, snapshot, *, actions=True, can_submit=False):
        if self.check_research_stop is not None:
            self.check_research_stop(self.phase)
        with self.service.account_host_work():
            if (actions and can_submit and self.pending_input is not None
                    and self.phase == "code" and not self.closed and not self.service.stopped
                    and self.investigation and self.formal_submission_allowed):
                self._release_input()
            result = self._augment(snapshot, actions=actions)
        if self.service.stopped:
            raise PublicResearchStop("GLOBAL_RESEARCH_LIMIT", phase=self.phase)
        return result

    def _open_code_investigation(self, public):
        run = public.get("research_run", {})
        return (
            self.phase == "code" and not self.closed
            and public["phase"] == "code"
            and run.get("run_intent") == "investigation"
            and run["formal_submission_allowed"]
        )

    def allows_code_abandon(self, public):
        # Use the context of the dispatched turn, not a fresh budget snapshot.
        return (self.controller.early_code_abandon and public["observation_enabled"]
                and self._open_code_investigation(public))

    def allows_code_judgment(self, public):
        return (self.controller.public_abandon_note and public["materials_enabled"]
                and self._open_code_investigation(public))

    def _inquiry_guidance(self, public):
        if (not self.controller.counterevidence_guidance or not public["observation_enabled"]
                or public.get("research_run", {}).get("run_intent") != "investigation"):
            return ""
        if self.phase == "code":
            return COUNTEREVIDENCE_GUIDE if self._open_code_investigation(public) else ""
        if public["materials_enabled"]:
            return (
                "Earlier notes, including code-phase notes, may explain why a proposal was "
                "set aside. You can read them with read_research and check whether their "
                "reasoning applies under the current conditions. "
                + COUNTEREVIDENCE_GUIDE
            )
        return COUNTEREVIDENCE_GUIDE

    def _code_options(self, tool, public, *, actions=True):
        text = ""
        if (actions and self.controller.code_evidence_guidance
                and public["observation_enabled"] and self._open_code_investigation(public)):
            text = (
                "A successful ready submits this revision immediately. Development checks and "
                "a valid observation status alone do not show improvement. You can compare the "
                "current draft with a measured base or a checkable H handoff on the same input, "
                "seed and solver budget. read_research can retrieve checker results. An optional "
                "note can explain which baseline, revision and results informed your choice, "
                "what changed your view and what remains uncertain. "
            )
        if actions and self.allows_code_abandon(public):
            from scion.proposal.code_research_session import code_abandon_schema

            tool["input_schema"]["oneOf"].append(code_abandon_schema("action"))
            text += (
                "You may abandon with a reason now. This ends only this attempt without a "
                "code submission. The abandon reason is for audit only. "
            )
            if self.controller.continuity is not None and not self.allows_code_judgment(public):
                text += (
                    "Before ending, you can optionally use write_research to leave a "
                    "separate public note for a later H session. "
                )
        if self.allows_code_judgment(public):
            from scion.observation.code_judgment import GUIDE, judgment_schema

            # Extend only an offered abandon choice, including the M-only final turn.
            field = "action" if actions else "outcome"
            for option in tool["input_schema"].get("oneOf", ()):
                properties = option["properties"]
                if properties.get(field, {}).get("enum") == ["abandon"]:
                    properties["public_judgment"] = judgment_schema(self.service.budget)
                    if not actions:
                        text += "The abandon reason is for audit only. "
                    text += GUIDE
                    break
        return text

    def _augment(self, snapshot, *, actions=True):
        if self.closed:
            raise PublicResearchStop("INTERNAL_ERROR", phase=self.phase)
        if self.service.stopped:
            raise PublicResearchStop("GLOBAL_RESEARCH_LIMIT", phase=self.phase)
        svc = self.service
        extra = {
            "public_observation": {"schema_version": 1, "phase": self.phase,
                "input_description": svc.spec.input_description, "args_description": svc.spec.args_description,
                "limits": asdict(svc.budget), "usage": {**deepcopy(svc.usage), "stored_bytes": svc.materials.used_bytes()},
                "remaining_actions": max(0, svc.budget.max_actions_per_session - svc.session_actions),
                "tool_results": deepcopy(self.results),
                "observation_enabled": self.controller.observation_enabled,
                "materials_enabled": self.controller.continuity is not None},
            "research_material_index": deepcopy(self.entries),
        }
        if self.phase == "code":
            extra["research_handoff"] = [entry["ref"] for entry in self.handoff_entries]
        if self.controller.observation_enabled:
            extra["public_observation"]["reservation_bounds"] = {
                mode: svc.reservation_bounds(mode) for mode in ("subject_run", "analysis")}
        if self.research_context is not None:
            extra["public_observation"]["research_run"] = self.research_context()
        if actions and self.followup is not None:
            extra["public_observation"].update(self.followup)
        validate_public_research_projection(extra, phase=self.phase)
        extra = _freeze_and_validate(extra, path="$", active_ids=set()).to_primitive()
        context = snapshot.structured_context
        context.update(extra)
        tool = deepcopy(snapshot.provider_tool)
        set_guide = ""
        if actions and self._read_research_set:
            set_guide = research_set.GUIDE
            # Navigation is user data derived from this validated H snapshot only.
            extra = dict(extra, research_material_navigation=research_set.navigation(
                extra["research_material_index"]))
            tool["input_schema"]["oneOf"].append(research_set.read_schema(svc.budget))
        if actions:
            if self.controller.compare_inputs:
                tool["input_schema"]["oneOf"].append(deepcopy(input_comparison.SCHEMA))
                set_guide += input_comparison.GUIDE
            if self.followup is not None:
                set_guide += (
                    "An additional public input is available as followup_input and "
                    "followup_input_ref. It is ordinary input data. Its use is optional. "
                )
            max_links = svc.budget.max_collection_items if self._linked_notes else None
            offer_pair = (matched_observations.pair_enabled(self)
                          and "latest_draft_patch" in context.get("code_research", {}))
            schemas = action_schemas(self.phase, max_links=max_links, allow_match=self.controller.matched_observations,
                allow_pair=offer_pair,
                checker_readback=self.controller.checker_readback, script_readback=self.controller.script_readback,
                note_readback=self.controller.note_readback)
            tool["input_schema"]["oneOf"].extend(s for s in schemas
                if self.controller.observation_enabled or s["properties"]["action"]["enum"] != ["observe"])
            if self.phase == "hypothesis":
                if not self.formal_submission_allowed:
                    tool["input_schema"]["oneOf"] = [s for s in tool["input_schema"]["oneOf"]
                        if s["properties"]["action"]["enum"][0] not in {
                            "finalize_hypothesis", "stage_hypothesis_candidate", "select_hypothesis_candidate"}]
                if self.investigation:
                    tool["input_schema"]["oneOf"].append({"type": "object", "additionalProperties": False,
                        "required": ["action", "reason"], "properties": {
                            "action": {"type": "string", "enum": ["conclude_research"]},
                            "reason": {"type": "string", "minLength": 1, "maxLength": 2000},
                            "note_refs": {"type": "array", "maxItems": svc.budget.max_collection_items,
                                          "uniqueItems": True, "items": {"type": "string"}}}})
                for schema in tool["input_schema"]["oneOf"]:
                    if schema["properties"]["action"].get("enum", [None])[0] in {"finalize_hypothesis", "select_hypothesis_candidate"}:
                        if self.controller.matched_observations:
                            schema["properties"]["handoff_observations"] = {
                                "type": "array", "items": {"type": "string", "minLength": 1},
                                "uniqueItems": True, "maxItems": svc.budget.max_collection_items,
                                "description": matched_observations.HANDOFF_GUIDE,
                            }
                        schema["properties"]["handoff_refs"] = {
                            "type": "array", "items": {"type": "string"}, "uniqueItems": True,
                            "description": (
                                "Optional. Select distinct non-source refs created in this H session. "
                                "C already sees shared inputs (phase public without origin_scope). "
                                "Exclude shared inputs and prior sessions' refs. One ineligible ref rejects the whole selection."
                            ),
                        }
        match_guide = ""
        if actions and self.controller.matched_observations:
            match_guide = matched_observations.GUIDE
            if self.phase == "code":
                match_guide += matched_observations.CODE_GUIDE
                if offer_pair:
                    match_guide += matched_observations.PAIR_GUIDE
                if matched_observations.offers_handoff_read(self):
                    match_guide += matched_observations.READ_GUIDE
                    tool["input_schema"]["oneOf"].append({
                        "type": "object", "additionalProperties": False,
                        "required": ["action", "handoff_observation"],
                        "properties": {
                            "action": {"type": "string", "enum": ["read_research"]},
                            "handoff_observation": {"type": "string", "minLength": 1},
                        },
                    })
            elif self.formal_submission_allowed:
                match_guide += matched_observations.HANDOFF_GUIDE
        code_options = self._code_options(tool, extra["public_observation"], actions=actions)
        return replace(snapshot, provider_tool=tool, structured_context_json=_json(context),
            user_prompt=snapshot.user_prompt + "\nInvestigate the continuing algorithm question; use ordinary notes for explanations, predictions, source/input conditions and uncertainties. "
            + ("Export H when you choose a candidate for formal testing. No observation or note is required for H export. "
               if self.phase == "hypothesis" else "Implement only the approved H; investigation does not change its binding. ")
            + ("You may continue an unresolved question from a previous note, reassess it or set it aside. "
               "A note can preserve the scope of a claim and what remains uncertain. Optional evidence_refs on "
               "write_research (note only) link visible files in dependencies. Use full refs from this index. "
               "Local names inside older files belong to their original scope. Check the associated input, "
               "request and actual outputs before treating results as comparable. Links do not establish "
               "that results were read or correct. A handoff of a note does not include its links. "
               if actions and self._linked_notes else "")
            + set_guide
            + match_guide
            + (self._inquiry_guidance(extra["public_observation"]) if actions else "")
            + ("In investigation mode an open H may conclude_research without a candidate, source read or history-frontier review. "
               "This ends the campaign, not a scientific judgment. Zero formal capacity forbids hypothesis export/staging/selection. "
               if self.investigation and self.phase == "hypothesis" else "")
            + "Public research tools are optional. Observe does not establish readiness or clear a failed falsifier. "
            + ("Observe limits cover the whole action. reservation_bounds lists each mode's resource bounds. "
               "Reservation rejections return limit_violations with requested values and applicable bounds. "
               "For analysis, max_input_bytes applies separately to raw_input_bytes (sum over input_refs, "
               "including repeats) and encoded_input_bytes (JSON map with full refs and Base64, one key per ref). "
               "Size rejections report the exceeded measure in limit_violations with requested and maximum bytes. "
               if self.controller.observation_enabled else "")
            + ("Large diagnostics in subject.result may use diagnostics.transport with zlib+base64 "
               "for all JSON bytes or base64 with an explicit missing_range for an incomplete prefix. "
               if actions and svc.bounded_subject_diagnostics else "")
            + ("On subject_run, optional read_checker=true reads the first page of this run's valid "
               "checker.result for one more public action (up to 4096 bytes and max_read_bytes). "
               "A complete page also shows the original text. "
               if actions and self.controller.checker_readback else "")
            + ("On write_research for a script, optional read_script=true reads its first page "
               "for one more public action (up to 4096 bytes and max_read_bytes). "
               "You still select every analysis input explicitly. "
               if actions and self.controller.script_readback else "")
            + ("On write_research for a note, optional read_note=true costs one extra public action. "
               "Its first page (up to 4096 bytes and max_read_bytes) stays in this session's tool "
               "results, using context each turn. Only a complete page includes the original text. "
               "You can record a tentative view or an open question and later use supersedes_ref "
               "to revise it. Earlier notes keep their original scope. "
               if actions and self.controller.note_readback else "")
            + "handoff_refs selects only this H's files at finalization; C cannot browse history. "
            "Analysis scripts can import read_request and emit from scion.observation.wire; "
            "read_request()['instance'] maps each selected ref to {encoding: base64, data: ...}. "
            "Print text or emit a JSON value; subject observations never load the analysis script. "
            + ("test_patch requests, original falsifier scripts, requested draft files and bounded feedback "
               "are saved as readable research materials. Read them with read_research; request_only "
               "does not mean the actual tested source tree was retained. Material readback cannot clear a falsifier veto. "
               "public_test_source links pre-execution source projections, not the complete algorithm workspace "
               "or all runtime dependencies; captured_before_execution does not prove a process started. "
               if self.phase == "code" else "") +
            code_options + render_public_data(extra, group_source_rows=self.controller.group_source_rows))


def action_schemas(phase, *, max_links=None, checker_readback=False, script_readback=False,
                   note_readback=False, allow_match=False, allow_pair=False):
    text = {"type": "string", "minLength": 1}
    integer = {"type": "integer", "minimum": 1}
    def action(name, required, optional=None):
        return {"type": "object", "additionalProperties": False,
            "required": ["action", *required],
            "properties": {"action": {"type": "string", "enum": [name]}, **required, **(optional or {})}}
    limits = {"type": "object", "additionalProperties": False,
        "required": ["wall_seconds", "cpu_seconds", "memory_bytes", "output_bytes"],
        "properties": {"wall_seconds": {"type": "number", "exclusiveMinimum": 0},
                       "cpu_seconds": integer, "memory_bytes": integer, "output_bytes": integer}}
    writes = []
    kinds = ["note", "script", "input"]
    if note_readback or (phase == "hypothesis" and max_links is not None):
        kinds.remove("note")
        note_options = {"supersedes_ref": text}
        if phase == "hypothesis" and max_links is not None:
            note_options["evidence_refs"] = {"type": "array", "items": text,
                "uniqueItems": True, "maxItems": max_links}
        if note_readback:
            note_options["read_note"] = {"type": "boolean"}
        writes.append(action("write_research", {"kind": {"enum": ["note"]}, "content": {"type": "string"}},
            note_options))
    if script_readback:
        kinds.remove("script")
        writes.append(action("write_research", {"kind": {"enum": ["script"]}, "content": {"type": "string"}},
            {"supersedes_ref": text, "read_script": {"type": "boolean"}}))
    subject = {"mode": {"enum": ["subject_run"]},
               "source_role": {"enum": ["current"] if phase == "hypothesis" else ["base", "draft"]}}
    options = {"read_checker": {"type": "boolean"}} if checker_readback else None
    conditions = {"input_ref": text, "seed": {"type": "integer", "minimum": 0, "maximum": 2**63-1},
                  "public_args": {"type": "object"}, "limits": limits}
    subjects = [action("observe", {**subject, **conditions}, options)]
    if allow_pair and phase == "code":
        subjects.append(action("observe", {"mode": {"enum": ["compare_sources"]},
            "first_role": {"enum": ["base", "draft"]}, **conditions}))
    if allow_match:
        subjects.append(action("observe", {**subject, "match_ref": text}, options))
    return [
        *writes,
        action("write_research", {"kind": {"enum": kinds}, "content": {"type": "string"}}, {"supersedes_ref": text}),
        action("read_research", {"ref": text, "offset": {"type": "integer", "minimum": 0}, "length": integer}),
        action("search_research", {"query": text, "max_matches": integer}, {"cursor": {"type": "object", "additionalProperties": False,
            "required": ["ref", "byte_offset"], "properties": {"ref": text, "byte_offset": {"type": "integer", "minimum": 0}}}}),
        *subjects,
        action("observe", {"mode": {"enum": ["analysis"]}, "script_ref": text,
            "input_refs": {"type": "array", "items": text}, "limits": limits}),
    ]
