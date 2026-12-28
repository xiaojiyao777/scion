"""One frozen CLI path with scripted H. Read a public plan row from stdin."""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from scion.cli.main import app
from scion.proposal.engine import CreativeLayer
from scion.proposal.llm.client import LLMClient
from scion.proposal.llm.errors import LLMAuthError
from typer.testing import CliRunner


def main(row):
    args = row["argv"][4:]
    snapshots = []
    public, library = row["arm"] != "A", row["arm"] == "C"
    assert Path(sys.modules["scion.cli.main"].__file__).is_relative_to(Path(row["cwd"]))

    def turn(_self, snapshot):
        ctx = snapshot.structured_context
        snapshots.append(snapshot)
        if len(snapshots) == 1 and public:
            options = {"time_limit_sec": 0.03}
            if row["problem"] == "warehouse":
                options["max_iterations"] = 2
            return {
                "action": "observe",
                "mode": "subject_run",
                "source_role": "current",
                "input_ref": next(
                    e["ref"]
                    for e in ctx["research_material_index"]
                    if e["phase"] == "public"
                ),
                "public_args": options,
                "seed": 17,
                "read_checker": True,
                "limits": {
                    "wall_seconds": 12,
                    "cpu_seconds": 8,
                    "memory_bytes": 536870912,
                    "output_bytes": 524288,
                },
            }
        raise LLMAuthError("scripted offline preflight stop")

    with tempfile.TemporaryDirectory(prefix="render-") as tmp:
        dest = Path(tmp) / "out"
        args[args.index("--campaign-dir") + 1] = str(dest)
        with (
            patch.object(CreativeLayer, "call_hypothesis_research_turn", turn),
            patch.object(
                LLMClient, "_tool_call_once", side_effect=AssertionError("offline only")
            ) as transport,
        ):
            result = CliRunner().invoke(app, args + ["--mock-llm"])
        assert result.exit_code == 20, (result.output[-1500:], result.exception)
        assert not transport.called and len(snapshots) == 1 + int(public)
        state = json.loads((dest / "status.json").read_bytes())
        assert (
            state["run_result"]["requested_rounds"] == 4
            and state["run_result"]["evaluated_rounds"] == 0
        )
        assert state["proposal_runtime"]["provider_calls"]["budget_admitted"] == 0
        envelope = json.loads((dest / "resource_envelope.json").read_bytes())
        assert envelope == {
            "provider_call_cap": row["budget"]["physical_calls"],
            "outer_hardwall_sec": row["budget"]["outer_wall_seconds"],
            "stop_on_proxy_unavailable": True,
        }, envelope
        assert state["active_slots"]["max"] == 3
        ctx = snapshots[0].structured_context
        assert ctx["research_question"]["current_question"] == row["question"]
        assert ("public_observation" in ctx) == public and (
            "research_material_index" in ctx
        ) == public
        assert (dest / "public_research/continuity").exists() == library
        fields = {
            k
            for rule in snapshots[0].provider_tool["input_schema"]["oneOf"]
            for k in rule["properties"]
        }
        for snapshot in snapshots:
            for rule in snapshot.provider_tool["input_schema"]["oneOf"]:
                props = rule["properties"]
                action = props["action"]["enum"][0]
                assert action != "conclude_research"
                if action in {"finalize_hypothesis", "select_hypothesis_candidate"}:
                    assert ("handoff_observations" in props) == public
        assert {"handoff_observation", "public_judgment"}.isdisjoint(fields)
        for name in ("match_ref", "read_note", "read_checker"):
            assert (name in fields) == public, name
        assert all(
            str(row[k]) not in snapshots[0].user_prompt
            for k in ("reference_ref", "planned_exposure_record_ref", "run_ref")
        )
        if public:
            view = ctx["public_observation"]
            assert (
                view["observation_enabled"] is True
                and view["materials_enabled"] == library
            )
            assert view["research_run"]["run_intent"] == "formal_target"
            assert all(
                e["phase"] == "public"
                or (
                    library
                    and e["kind"] == "source"
                    and e["origin_scope"] == "retained-000001"
                )
                for e in ctx["research_material_index"]
            )
            run, check = snapshots[1].structured_context["public_observation"][
                "tool_results"
            ]
            assert (
                run["ok"]
                and run["data"] == "valid"
                and check["complete"]
                and check["via"] == "read_checker"
            )
            assert (
                run["usage"]["started_subjects"]
                == run["usage"]["started_checkers"]
                == 1
            )
            assert (
                check["text"].encode()
                == (dest / "public_research" / check["ref"]).read_bytes()
            )
            assert json.loads(check["text"])["feasibility"] == "pass"
        assert not Path(row["campaign_dir"]).exists()
        return {
            "slot": row["slot"],
            "arm": row["arm"],
            "question_checked": True,
            "envelope": envelope,
            "provider_calls": 0,
            "stopped_as_scripted": True,
            "checker_delivered": public,
            "materials": library,
        }


if __name__ == "__main__":
    print(json.dumps(main(json.load(sys.stdin))))
