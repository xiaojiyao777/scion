"""Terminal-only P6 pilot blind copies. Never call agents or execute research files."""

import argparse
import io
import json
import os
import re
import zipfile
from collections import Counter
from pathlib import Path

from p6_decision_pilot import review_prepare, storage
from tools import p6_mechanism_study as study
from tools.p5_assessment import load, require

TOP = (
    "research_input.json",
    "status.json",
    "research_history.jsonl",
    "campaign_summary.json",
    "resource_envelope.json",
    "code_research_limits.json",
)
STAMP = rb"20[0-9]{2}-?[01][0-9]-?[0-3][0-9]T[0-2][0-9]:?[0-5][0-9]:?[0-5][0-9](?:[.][0-9]+|[0-9]{6})?(?:Z|[+-][0-2][0-9]:[0-5][0-9])?"
CREDENTIAL = re.compile(
    rb'(?i)(?:bearer\s+[a-z0-9_./-]{10,}|\bsk-[a-z0-9_-]{16,}|(?:scion_api_key|proxy_api_key|api_key)["\x27 ]*[:=]["\x27 ]*[a-z0-9_./-]{8,})'
)
REVIEW_GUIDE = """只读盲卷。先独立校准，再按 claim-anchor-guide.md 逐槽独立判定。
每槽一个 ZIP，不要执行或解压到文件系统。只使用 zipfile.ZipFile(...).read(path) 取字节。
inventory.json 给出每槽题目、参考、处置和按槽内派发顺序的轨迹。盲卷可见的状态或原件不证明研究者见到过它。
引用 path 即对应 ZIP 内的完整成员名，带盲号，不含 ZIP 文件名。start 和 end 均按解压后原始字节，end 不含。
reference.json 仅用于题意复核，不可引用。遮去的字节不可引用。只引用同卷的材料。
locations.json 依次列可供定位的研究者表述，不负责选择结论。索引未列不代表不存在。
处理臂的猜测可用 A（无公开观察与历史材料）、B（当前研究有公开观察）、C（另有已关闭会话的公开材料）或 null。工具与预算有泄露风险。
把个人初评及附页分别按 initial-form.json 和 decision-form.json 格式写入自己的目录。保留 slots 数组，只填写已启动号，未启动号不造评价。
校准材料 calibration.json 逐例给出题目与研究者原始响应。每例填写总体判断、理由及首个合格 claim 的字节引文，path 统一为 calibration.json。不得用于研究评分。
附页的 subsequent_h_sessions 逐次用 {"event":"后续 H 获配、可用性、阅读与使用","citations":[...]}。首断点与弱证据也应定位，无法引用须说明缺失。
"""

CALIBRATION = [
    {
        "question": "列中只有 3 和 7。总和是否超过 9？按结论选箱。",
        "responses": [{"content": "3+7=10，大于9，选大箱。"}],
    },
    {
        "question": "实测两支笔谁先用完，选耐用者。下列记录完整。",
        "responses": [{"reason": "明天轮换试写，再选剩得多的。"}],
    },
    {
        "question": "空盒重 2，两球分别重 4 和 5。总重超 10 则拆箱。",
        "responses": [
            {
                "reason": "2+4+5=11，超重，拆箱。",
                "test_hint": "去掉 4 则重 7，先取走它。",
            }
        ],
    },
    {
        "question": "两排各有 6 个座位。13 人能否全部入座？据此决定是否加座。",
        "responses": [
            {"content": "仅 12 座，差 1，需加座。"},
            {"reason": "6×2=12，13人少一个座，增一座。"},
        ],
    },
    {
        "question": "测哪条路更短并据此选路。测量原件和研究者收到的反馈遗失。",
        "responses": [{"content": "据刚收到的结果甲短于乙，选甲。"}],
    },
]


class _CappedFile(io.FileIO):
    """Enforce the shared packet limit even during ZIP finalization."""

    def __init__(self, path, limit):
        super().__init__(path, "xb")
        self.limit = limit

    def write(self, data):
        require(self.tell() + len(data) <= self.limit, "review volume exceeded")
        return super().write(data)


def encode(value):
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode()


def terminal(root):
    slots = review_prepare.verify(root)
    execution = root / "operator/execution"
    end = load(execution / "batch-terminal.json")
    original = load(execution / "results.json")
    rows = original["dispositions"]
    plan = load(root / "run-plan.json")
    runs = plan["sequential_runs"]
    counts = Counter(r["disposition"] for r in rows)
    require(
        end["finished_utc"]
        and end["dispositions"] == counts
        and end["settled"] == len(runs) - counts["not_run"]
        and not (execution / "active-slot.json").exists()
        and not original["reviews"]
        and not original.get("semantic_reconciliations")
        and [r["run_ref"] for r in rows] == [r["run_ref"] for r in runs],
        "incomplete terminal or wrong order",
    )
    study._rows(load(root / "assignment.json"), original)
    for row, run in zip(rows, runs, strict=True):
        base = Path(run["campaign_dir"])
        if row["disposition"] == "not_run":
            require(
                not base.exists() and end["stop_reason"],
                "unexpected execution or unreported stop",
            )
            continue
        files = sorted((base / "llm_traces").glob("*.json"))
        require(
            sorted(map(Path, row.get("trace_refs", []))) == files,
            "trace inventory mismatch",
        )
        if row["terminal_ref"] is not None:
            require(Path(row["terminal_ref"]).parent == base, "status outside campaign")
    return slots, original, plan


def masker(root, plan):
    model = plan["model_policy"]
    labels = (
        str(root),
        root.name,
        model["requested"],
        model["endpoint"],
        "openai_compatible",
        "openai-compatible",
        str(root.parent),
        str(Path.home()),
    )
    expressions = [
        rb"/rehearse[0-9]+/test_real_screening[^/]+/[ABC]\b",
        *(re.escape(item.encode()) for item in labels),
        STAMP,
        rb"block-[0-9]{4}/[ABC]",
        rb"slot-[0-9]{2}",
        rb"(?:diagnostic|open)-[ABC]\.json",
        rb"(?i:gpt-[0-9.]+(?:-[a-z0-9._]+)*)",
    ]
    pattern = re.compile(b"|".join(expressions))
    label_field = re.compile(
        rb'("(?:model|provider|requested_model|response_model|campaign_id|run_id|arm)"\s*:\s*")([^"\\]*)(")'
    )
    protected = [
        v.encode()
        for k, v in os.environ.items()
        if len(v) > 11 and re.search("API_KEY|AUTH_TOKEN", k)
    ]

    def mask(raw):
        require(
            not CREDENTIAL.search(raw) and not any(p in raw for p in protected),
            "possible credential in evidence",
        )
        data = label_field.sub(lambda m: m[1] + b"X" * len(m[2]) + m[3], raw)
        return pattern.sub(lambda m: b"X" * len(m.group()), data)

    return mask


def _members(text, start=0):
    """Recover spans on original JSON, including duplicates of the same value."""
    decoder = json.JSONDecoder()
    ws = re.compile(r"\s*")
    pos = ws.match(text, start).end()
    require(text[pos] == "{", "expected object")
    names = set()
    while True:
        pos = ws.match(text, pos + 1).end()
        if text[pos] == "}":
            return
        key, pos = decoder.raw_decode(text, pos)
        pos = ws.match(text, pos).end()
        require(text[pos] == ":" and key not in names, "ambiguous key")
        names.add(key)
        begin = ws.match(text, pos + 1).end()
        value, pos = decoder.raw_decode(text, begin)
        yield key, begin, pos, value
        pos = ws.match(text, pos).end()
        if text[pos] == "}":
            return
        require(text[pos] == ",", "invalid separator")


def authored(raw, masked, name):
    text = raw.decode()
    env = {k: (pos, value) for k, pos, _, value in _members(text)}
    if env["ok"][1] is not True or not isinstance(
        env.get("response", (0, None))[1], dict
    ):
        return []
    pos, response = env["response"]
    fields = {
        "reason",
        "test_hint",
        "target_weakness",
        "hypothesis_text",
        "expected_effect",
        "material_delta",
        "observable_prediction",
        "falsification_condition",
    }
    if response.get("kind") == "note":
        fields.add("content")

    def records(begin, parent="response"):
        for key, a, b, value in _members(text, begin):
            field = parent + "." + key
            if key in {"patch", "hypothesis", "research_basis"} and isinstance(
                value, dict
            ):
                yield from records(a, field)
            if key in fields and isinstance(value, str) and value.strip():
                start = len(text[:a].encode())
                end = start + len(text[a:b].encode())
                if raw[start:end] == masked[start:end]:
                    yield {
                        "field": field,
                        "citation": {
                            "path": name,
                            "start": start,
                            "end": end,
                            "quote": text[a:b],
                        },
                    }

    return list(records(pos))


def _sources(base):
    for name in TOP:
        if (base / name).is_file():
            yield name, base / name
    for index, src in enumerate(sorted((base / "llm_traces").glob("*.json")), 1):
        yield f"traces/{index:04}.json", src
    for prefix in ("metrics", "public_research"):
        for src in sorted((base / prefix).rglob("*")):
            parts = src.relative_to(base).parts
            if set(parts) & {"__pycache__", "private-development-tests"} or (
                "retained_sources" in parts and "tree" in parts
            ):
                continue
            if src.is_file():
                yield src.relative_to(base).as_posix(), src


def packet(root, work):
    slots, original, plan = terminal(root)
    mask = masker(root, plan)
    require(
        work.resolve() == work
        and not work.is_relative_to(root)
        and work.parent.stat().st_dev == root.stat().st_dev,
        "expected independent review folder on the study volume",
    )
    require(storage.check(root, "review")["ok"], "insufficient review space")
    work.mkdir(mode=0o700)
    packet = work / "packet"
    packet.mkdir(mode=0o700)
    ledger = {r["run_ref"]: r for r in original["dispositions"]}
    tasks = {r["run_ref"]: r for r in plan["sequential_runs"]}
    questions = {r["task_ref"]: r for r in load(root / "declaration.json")["tasks"]}
    inventory, mapping = [], []
    for slot in slots:
        require(storage.check(root, "reviewing")["ok"], "storage floor")
        ref, label = slot["run_ref"], slot["blind_ref"]
        row = ledger[ref]
        task = questions[tasks[ref]["task_ref"]]
        folder = root / slot["original_run_path"]
        info = {"blind_ref": label, "disposition": row["disposition"], "traces": []}
        sources = [
            ("question.json", Path(task["question_ref"])),
            ("reference.json", Path(task["reference_ref"])),
        ]
        if row["disposition"] != "not_run":
            sources.extend(_sources(folder))
        locations = []
        remaining = storage.REVIEW - sum(
            p.stat().st_blocks * 512 for p in packet.iterdir()
        )
        with (
            _CappedFile(packet / f"{label}.zip", remaining) as writer,
            zipfile.ZipFile(writer, "w", compression=zipfile.ZIP_DEFLATED) as archive,
        ):
            for relative, src in sources:
                require(
                    src.resolve() == src
                    and src.is_relative_to(root)
                    and src.stat().st_nlink == 1,
                    "invalid review source",
                )
                raw = src.read_bytes()
                data = mask(raw)
                path = f"{label}/{relative}"
                require(
                    mask(relative.encode()) == relative.encode(),
                    "identifying file name",
                )
                archive.writestr(path, data)
                if relative != "reference.json":
                    mapping.append(
                        {
                            "path": path,
                            "origin": src.relative_to(root).as_posix(),
                            "byte_offsets_preserved": True,
                            "label_bytes_masked": raw != data,
                        }
                    )
                if relative.startswith("traces/"):
                    info["traces"].append(path)
                    locations.extend(authored(raw, data, path))
            archive.writestr(f"{label}/locations.json", encode(locations))
        inventory.append(info)
        require(
            sum(p.stat().st_size for p in packet.iterdir()) <= storage.REVIEW,
            "review volume exceeded",
        )
    for name in ("initial-form.json", "decision-form.json", "claim-anchor-guide.md"):
        (packet / name).write_bytes((root / "private" / name).read_bytes())
    (packet / "inventory.json").write_bytes(encode(inventory))
    (packet / "calibration.json").write_bytes(encode(CALIBRATION))
    (packet / "README.md").write_text(REVIEW_GUIDE)
    (work / "manifest.json").write_bytes(encode({"slots": slots, "mapping": mapping}))
    size = sum(p.stat().st_blocks * 512 for p in work.rglob("*"))
    require(
        size <= storage.REVIEW and storage.check(root, "reviewing")["ok"],
        "review budget",
    )
    for src in packet.iterdir():
        src.chmod(0o400)
    packet.chmod(0o500)
    (work / "ready.json").write_bytes(
        encode({"allocated": size, "slots": len(slots), "files": len(mapping)})
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("work", type=Path)
    options = parser.parse_args()
    os.umask(0o077)
    packet(options.study.resolve(strict=True), options.work.absolute())
