"""P6 handoff and native P7 nomination with at most one source volume in memory."""

import hashlib
import os
import stat
import subprocess
import tarfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path, PosixPath

from audit import RESERVED
from postrun import (
    HERE,
    LOG,
    OUT,
    ROOT,
    SEGMENT,
    driver,
    module,
    p6,
    p7,
    read,
    require,
    write,
)

cold = module(HERE.parent / "p6_renewal/cold.py")


@contextmanager
def archive(volume):
    with subprocess.Popen([cold.ZSTD, "-qdc", str(volume)], stdout=subprocess.PIPE) as proc:
        with (
            proc.stdout,
            tarfile.open(mode="r|", fileobj=proc.stdout, bufsize=1 << 20, ignore_zeros=True) as stream,
        ):
            yield stream
        require(proc.wait() == 0, "volume decompression failed")


def source_view(root, manifest, stream):
    """Supply the same absolute path and actual uncompressed bytes to the frozen reader.

    Only missing source roots from this one slot use the overlay. Metrics,
    summaries, path canonicalization and the frozen baseline remain on disk.
    Public review roots stay online and are never materialized here.
    """
    roots = set(manifest["roots"]) - set(manifest["review_roots"])
    children = {root / name: [] for name in roots}
    require(all(not p.exists() and p.resolve() == p for p in children), "ambiguous archived root")
    contents = {}
    for m, (name, mode, _, size, digest) in zip(stream, manifest["entries"], strict=True):
        require(
            m.name == name
            and m.mode == mode
            and (m.uid, m.gid) == (os.getuid(), os.getgid())
            and m.type == (tarfile.DIRTYPE if size is None else tarfile.REGTYPE)
            and m.size == (size or 0),
            "volume entry mismatch",
        )
        owner = next((d for d in roots if name == d or name.startswith(d + "/")), None)
        if owner is None:
            continue
        path = root / name
        data = None
        if size is not None:
            with stream.extractfile(m) as f:
                data = f.read()
            require(
                len(data) == size and hashlib.sha256(data).hexdigest() == digest, "archived bytes differ"
            )
        contents[path] = data
        if name != owner:
            children[root / owner].append(path)

    class SourcePath(PosixPath):
        def stat(self, **kwargs):
            if self not in contents:
                return super().stat(**kwargs)
            data = contents[self]
            kind = stat.S_IFDIR if data is None else stat.S_IFREG
            return os.stat_result((kind, 0, 0, 1, 0, 0, len(data or b""), 0, 0, 0))

        def rglob(self, pattern, **kwargs):
            if self not in children:
                return super().rglob(pattern, **kwargs)
            require(pattern == "*" and not kwargs, "unexpected archive lookup")
            return (type(self)(p) for p in children[self])

        def read_bytes(self):
            return contents[self] if self in contents else super().read_bytes()

    return SourcePath


def view(seq, root, program):
    i = program["sequence"]
    if seq >= 298:
        require(root == SEGMENT and not (root / LOG / "133.archives.json").exists(), "last block")
        return Path, None
    item = read(root / LOG / f"{1 + 3 * ((i - 1) // 3):02}.archives.json")[(i - 1) % 3]
    require(item["run_ref"] == program["run_ref"] and item["sequence"] == i, "wrong slot")
    if seq in RESERVED:
        require(item["status"] == "reserved", "reserved tree unavailable")
        return Path, None
    path = root / cold.STORE / program["block_ref"].split("/")[-1] / f"{i:03}.json"
    require(item["status"] == "archived" and item["manifest"] == str(path), "volume not indexed")
    manifest = cold.read(path)
    cold.check_manifest(root, program, manifest)
    volume = path.with_suffix(".tar.zst")
    require(
        item["manifest_bytes"] == path.stat().st_size
        and item["archive_bytes"] == volume.stat().st_size
        and cold.digest(cold.ordinary(volume)) == manifest["volume_sha256"],
        "volume changed",
    )
    with archive(volume) as stream:
        return source_view(root, manifest, stream), str(path)


def evidence(seq, root, program, state):
    i = program["sequence"]
    cost = root / LOG / f"{i:02}.json"
    campaign = Path(program["campaign_dir"])
    summary = read(campaign / "campaign_summary.json")
    capture_ref = Path(program["operator_source_retention_root"]) / "capture.json"
    require(
        read(root / LOG / f"{i:02}.source.json")
        == {"retention_status": "recorded", "source_capture_ref": str(capture_ref)},
        "retention",
    )
    capture = read(capture_ref)
    copies = {x["role"]: x for x in capture["copied"]}
    require(len(copies) == len(capture["copied"]), "duplicate retained copy")
    for key, value in copies.items():
        original = {
            "initial_champion": campaign / "champions/champion_v1",
            "terminal_champion": campaign / summary["champion_source_tree"],
        }.get(key, campaign / "candidate_workspaces" / key)
        require(
            value["original_ref"] == str(original)
            and value["retained_ref"] == str(capture_ref.parent / key),
            "unbound source",
        )
    minimum = 4 if program["stratum"].startswith("cvrp/") else 3
    actual = {
        "run_ref": program["run_ref"],
        "initial_tree_ref": copies["initial_champion"]["retained_ref"],
        "terminal_champion_tree_ref": copies["terminal_champion"]["retained_ref"],
        "configuration_ref": program["configuration_ref"],
        "exposure_record_ref": str(OUT / f"rows/{seq:03}.json"),
        "cost_ref": str(cost),
        "completed_stages": state["costs"]["formal_evaluated_rounds"],
        "promotion_step_ref": None,
        "verification_ref": None,
        "protocol_refs": [],
    }
    paths, metrics, stages = [], [], []
    for j, step in enumerate(summary["steps"]):
        protocol = step.get("protocol_result")
        if not protocol:
            continue
        ref = f"{campaign}/campaign_summary.json#/steps/{j}"
        stage = protocol["stage"]
        metric = p7.bounded_path(protocol["raw_metrics_ref"], (campaign,))
        if step["verification_passed"] is True:
            paths.append(
                {
                    "branch": step["branch_id"],
                    "verification_ref": ref,
                    "stages": [],
                    "remaining_stages": program["budget"]["formal_evaluated_rounds"] - len(metrics),
                    "min_stages": minimum,
                }
            )
        path = next(p for p in reversed(paths) if p["branch"] == step["branch_id"])
        path["stages"].append(
            {"stage": stage, "decision": step["decision"], "step_ref": ref, "metric_ref": str(metric)}
        )
        if step["decision"] == "promote":
            actual.update(
                promotion_step_ref=ref,
                verification_ref=path["verification_ref"],
                protocol_refs=[s["metric_ref"] for s in path["stages"]],
            )
        metrics.append(str(metric))
        stages.append(stage)
    require(
        len(metrics)
        == len(set(metrics))
        == actual["completed_stages"]
        == summary["run_result"]["evaluated_rounds"]
        and sorted(metrics) == sorted(read(cost)["evidence"]["metric_refs"])
        and bool(actual["promotion_step_ref"]) == (summary["champion_version"] > 1),
        "metric chain",
    )
    opportunity = {
        "formal_candidate_paths": paths,
        "min_stages_from_start": minimum,
        "furthest_stage": max(stages, default=None, key=("screening", "validation", "frozen").index),
    }
    return actual, opportunity, capture


def nominate(rows):
    info = [evidence(*slot) for slot in rows]
    evidence_rows = [x[0] for x in info]
    results = {"dispositions": [s for _, _, _, s in rows]}
    handoff = p6.handoff(
        read(ROOT / "declaration.json"), read(ROOT / "assignment.json"), results, evidence_rows
    )
    write("handoff-evidence.json", evidence_rows)
    write("handoff.json", handoff)
    admissions, sources, records = [], [], []
    reader = module(Path(p7.__file__))
    for (n, root, run, state), (_, opportunity, capture), row in zip(
        rows, info, handoff["research_rows"], strict=True
    ):
        require(
            row["campaign_ref"] == run["run_ref"]
            and run["configuration_ref"] == row["frozen_configuration_ref"]
            and Path(row["exposure_record_ref"]).is_file(),
            "handoff mismatch",
        )
        path_type, index = view(n, root, run)
        for copy in capture["copied"]:
            require(
                driver.sources_equal(path_type(copy["original_ref"]), path_type(copy["retained_ref"])),
                "retained source copy differs",
            )
        sources.append(
            {
                "sequence": n,
                "manifest": index,
                "checked_copies": len(capture["copied"]),
                "missing": capture["missing"],
            }
        )
        # Isolated import, swapping only the filesystem reader for archived slots.
        reader.Path = path_type
        native = reader.nomination({**row, **opportunity}, path_type(run["campaign_dir"]), (root, ROOT))
        if not index:
            require(
                native == p7.nomination({**row, **opportunity}, Path(run["campaign_dir"]), (root, ROOT)),
                "online reader mismatch",
            )
        admissions.append(
            {
                "campaign_ref": row["campaign_ref"],
                "campaign_dir_ref": run["campaign_dir"],
                "sequence": n,
                "segment_sequence": run["sequence"],
                "segment_root": str(root),
                "original_disposition": state["disposition"] if root == ROOT else "not_run",
            }
        )
        records.append(
            dict(
                sequence=n,
                arm=run["arm"],
                stratum=run["stratum"],
                reserved=n in RESERVED,
                disposition=state["disposition"],
                **native,
            )
        )
        if n % 50 == 0:
            print("verified", n, flush=True)
    write("campaign-allocations.json", admissions)
    write("source-closure.json", sources)
    write("nominations.json", records)
    summary = {
        "rows": len(records),
        "stages": sum(x["completed_stages"] for x in evidence_rows),
        "archived": sum(bool(x["manifest"]) for x in sources),
        "copies": sum(x["checked_copies"] for x in sources),
        "missing": sum(len(x["missing"]) for x in sources),
        "promoted": sum(bool(x["promotion_step_ref"]) for x in evidence_rows),
        "entered_reachable": sum(
            any(
                p["reachability"] == "reachable"
                for p in r["promotion_opportunity"]["formal_candidate_paths"]
            )
            for r in records
        ),
        "planned_reachable": sum(
            r["promotion_opportunity"]["planned_reachability"] == "planned_reachable" for r in records
        ),
        "counts": Counter(r["disposition"] + "/" + r["nomination_status"] for r in records),
        "issues": Counter(x for row in records for x in row["nomination_evidence"]["issues"]),
        "reserved_nominations": [
            r["sequence"] for r in records if r["reserved"] and r["nomination_status"] == "nominated"
        ],
    }
    write("nomination-summary.json", summary)
    print(summary)
