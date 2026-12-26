"""Offline breakdown of public observations, paired source roles and delivered ranges.

Inputs are the amended operator projection and byte-checked process rows. Never
score a research claim or infer an agent saw an objective from checker output.
"""

import json
import sys
from collections import Counter
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def summarize(ledger, process):
    totals = Counter()
    detail = []
    non_source = []
    for n, (row, capture) in enumerate(
        zip(ledger["dispositions"], process, strict=True), 1
    ):
        if capture["sequence"] != n or not row["run_ref"].endswith(
            "/" + capture["arm"]
        ):
            raise ValueError("unexpected process order")
        root = Path(row["terminal_ref"]).parent / "public_research"
        problem = capture["stratum"].split("/")[0]
        for item in capture["reads"]:
            if item["ref"].startswith("continuity/") and item["kind"] not in (
                "input",
                "source",
            ):
                non_source.append(dict(sequence=n, **item))
        records = sorted(root.glob("observation-*/record.json"))
        if len(records) != len(capture["observations"]):
            raise ValueError("observation count differs from archived process row")
        for f in records:
            obs = read(f)
            role = obs["source_condition"]["role"]
            totals["/".join([problem, obs["mode"], role, obs["data"]])] += 1
            req = read(f.parent / "public_request.json")
            result = f.parent / "checker.result"
            checked = read(result) if result.exists() else None
            if obs["data"] == "valid" and (
                not checked
                or checked["feasibility"] != "pass"
                or checked["consistency"] != "pass"
            ):
                raise ValueError("valid status lacks corresponding checker evidence")
            reads = [
                x for x in capture["reads"] if x["ref"].startswith(f.parent.name + "/")
            ]
            info = {
                "sequence": n,
                "arm": capture["arm"],
                "stratum": capture["stratum"],
                "observation": f.parent.name,
                "request": req,
                "status": obs["reason_code"],
                "source": obs["source_condition"],
                "checker": checked,
                "reads": reads,
            }
            if obs["mode"] == "subject_run":
                info["subject_limit"] = obs["usage"]["subject"]["limits"][
                    "output_bytes"
                ]
                info["captured_result_bytes"] = (
                    (f.parent / "subject.result").stat().st_size
                )
            detail.append(info)
    return {
        "by_problem_mode_role_data": dict(totals),
        "observations": detail,
        "continuity_other_than_input_source": non_source,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            summarize(read(Path(sys.argv[1])), read(Path(sys.argv[2]))), indent=2
        )
    )
