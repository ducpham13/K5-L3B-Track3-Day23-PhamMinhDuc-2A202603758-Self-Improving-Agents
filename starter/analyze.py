import json
from collections import defaultdict
from dataclasses import dataclass


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def load_dev_trace(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if "split" not in row or row["split"] != "dev":
            raise SplitError("Trace chứa split khác dev")
        rows.append(row)
    return rows


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    if min_size < 1:
        raise ValueError("min_size phải >= 1")
    for row in rows:
        if row.get("split") != "dev":
            raise SplitError("Trace chứa split khác dev")

    groups = defaultdict(lambda: {"task_ids": set(), "evidence": []})
    for row in rows:
        if row.get("passed"):
            continue
        tags = row.get("failed_tags", [])
        family = row.get("family", "")
        if not tags:
            continue
        tag = tags[0]
        key = f"{family}:{tag}"
        task_id = row["task_id"]
        groups[key]["task_ids"].add(task_id)
        for event in row.get("events", []):
            if event.get("type") == "test_result":
                groups[key]["evidence"].append({
                    "task_id": task_id,
                    "split": "dev",
                    "event": {
                        k: v for k, v in event.items()
                        if k in ("suite", "passed", "attempt", "failed_tags", "type")
                    },
                })

    clusters = []
    for key in sorted(groups.keys()):
        g = groups[key]
        task_ids = sorted(g["task_ids"])
        evidence = g["evidence"]
        if len(task_ids) >= min_size and len(evidence) >= 2:
            clusters.append(Cluster(
                key=key,
                task_ids=task_ids,
                evidence=evidence,
            ))
    return clusters
