from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    lock_tasks = lock["tasks"]
    expected_ids = set(lock_tasks.keys())

    for label, rows, expected_version in [("base", base, "v0"), ("cand", cand, "v1")]:
        seen_ids = []
        for row in rows:
            try:
                TraceRow.from_dict(row)
            except (ValueError, TypeError, KeyError) as exc:
                raise EvidenceError(f"Trace không hợp lệ: {exc}") from exc
            seen_ids.append(row["task_id"])

        row_ids = set(seen_ids)
        if len(seen_ids) != len(row_ids):
            raise EvidenceError(f"Có task_id trùng trong nhánh {label}")
        if row_ids != expected_ids:
            missing = expected_ids - row_ids
            extra = row_ids - expected_ids
            raise EvidenceError(f"Nhánh {label} không khớp lock: thiếu {missing}, thừa {extra}")

        for row in rows:
            tid = row["task_id"]
            if row["split"] != "val":
                raise EvidenceError(f"Split phải là val: {tid}")
            if row["version"] != expected_version:
                raise EvidenceError(f"Version phải là {expected_version}: {tid}")

            expected_config = lock["base_hash"] if expected_version == "v0" else lock["cand_hash"]
            if row["config_hash"] != expected_config:
                raise EvidenceError(f"config_hash không khớp: {tid}")

            task_meta = lock_tasks[tid]
            if row["task_hash"] != task_meta["sha256"]:
                raise EvidenceError(f"task_hash không khớp: {tid}")
            if row["family"] != task_meta.get("family", row["family"]):
                raise EvidenceError(f"family không khớp: {tid}")
            if row["protected"] != task_meta["protected"]:
                raise EvidenceError(f"protected không khớp: {tid}")

            if row["evaluator_hash"] != lock["evaluator_hash"]:
                raise EvidenceError(f"evaluator_hash không khớp: {tid}")
            if row["budget_hash"] != lock["budget_hash"]:
                raise EvidenceError(f"budget_hash không khớp: {tid}")
            if row["lock_hash"] != lock["lock_hash"]:
                raise EvidenceError(f"lock_hash không khớp: {tid}")

            call_ids = row["usage"].get("call_ids", [])
            if not isinstance(call_ids, list) or not (1 <= len(call_ids) <= 3) or len(set(call_ids)) != len(call_ids):
                raise EvidenceError(f"call_ids không hợp lệ: {tid}")

    base_meta = {(row["mode"], row["model"], row["seed"], row["run_id"]) for row in base}
    cand_meta = {(row["mode"], row["model"], row["seed"], row["run_id"]) for row in cand}
    if len(base_meta) != 1 or base_meta != cand_meta:
        raise EvidenceError("Hai nhánh phải cùng mode, model, seed, run_id")

    base_by_id = {row["task_id"]: row for row in base}
    cand_by_id = {row["task_id"]: row for row in cand}
    sorted_ids = sorted(expected_ids)
    for i, tid in enumerate(sorted_ids):
        v0_order = 2 * i if i % 2 == 0 else 2 * i + 1
        v1_order = 2 * i + 1 if i % 2 == 0 else 2 * i
        if base_by_id[tid]["pair_order"] != v0_order:
            raise EvidenceError(f"pair_order v0 sai: {tid}, expected {v0_order}, got {base_by_id[tid]['pair_order']}")
        if cand_by_id[tid]["pair_order"] != v1_order:
            raise EvidenceError(f"pair_order v1 sai: {tid}, expected {v1_order}, got {cand_by_id[tid]['pair_order']}")


def paired_table(base, cand, protected: set[str]) -> dict:
    base_by_id = {row["task_id"]: row["passed"] for row in base}
    cand_by_id = {row["task_id"]: row["passed"] for row in cand}

    n11 = b = c = n00 = 0
    c_protected = 0
    flips = []

    for tid in sorted(base_by_id.keys()):
        v0_pass = base_by_id[tid]
        v1_pass = cand_by_id[tid]
        is_protected = tid in protected

        if v0_pass and v1_pass:
            n11 += 1
        elif not v0_pass and v1_pass:
            b += 1
            family = next((row["family"] for row in base if row["task_id"] == tid), "")
            flips.append({"task_id": tid, "family": family, "direction": "b", "protected": is_protected})
        elif v0_pass and not v1_pass:
            c += 1
            if is_protected:
                c_protected += 1
            family = next((row["family"] for row in base if row["task_id"] == tid), "")
            flips.append({"task_id": tid, "family": family, "direction": "c", "protected": is_protected})
        else:
            n00 += 1

    return {
        "n11": n11,
        "b": b,
        "c": c,
        "n00": n00,
        "c_protected": c_protected,
        "flips": flips,
    }


def mcnemar_exact(b: int, c: int) -> float:
    if not isinstance(b, int) or not isinstance(c, int) or b < 0 or c < 0:
        raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    k = min(b, c)
    tail = sum(comb(m, i) for i in range(k + 1))
    p = min(1.0, 2.0 * tail / (2 ** m))
    return p


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    reasons = []
    net_gain = stats["b"] - stats["c"]

    if net_gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng {net_gain} < ngưỡng {prereg['min_net_gain']}")

    if stats["c"] > prereg["max_broken"]:
        reasons.append(f"Số bài hỏng {stats['c']} > ngưỡng {prereg['max_broken']}")

    if stats["c_protected"] > prereg["max_protected_broken"]:
        reasons.append(f"Hồi quy protected {stats['c_protected']} > ngưỡng {prereg['max_protected_broken']}")

    if stats.get("critical", 0) > prereg["max_critical"]:
        reasons.append(f"Lỗi nghiêm trọng {stats['critical']} > ngưỡng {prereg['max_critical']}")

    if stats.get("token_increase_pct", 0) > prereg["max_token_increase_pct"]:
        reasons.append(f"Tăng token {stats['token_increase_pct']:.1f}% > ngưỡng {prereg['max_token_increase_pct']}%")

    if prereg.get("require_significance", False):
        alpha = prereg.get("alpha", 0.10)
        p = stats.get("p_value", 1.0)
        if p > alpha:
            reasons.append(f"p = {p:.4f} > alpha {alpha}")

    if reasons:
        return ("REJECT", reasons)
    return ("ACCEPT", [])
