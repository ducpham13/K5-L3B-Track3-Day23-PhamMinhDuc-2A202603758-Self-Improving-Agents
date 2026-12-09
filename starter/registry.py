import shutil
import tempfile
from pathlib import Path

from harness.registry_ops import ReleaseBlocked, smoke, smoke_label


def release(version: str, gate_report: Path, lock: Path, approve: bool) -> dict:
    from harness.contracts import atomic_text, file_hash, read_json, tree_hash, write_json
    from tools import lock as candidate_lock

    if approve is not True:
        raise ReleaseBlocked("Cần phê duyệt tường minh")
    if version != "v1":
        raise ReleaseBlocked("Chỉ hỗ trợ phát hành v1")

    lock = Path(lock)
    gate_report = Path(gate_report)
    workspace = lock.parent.parent
    registry_dir = workspace / "versions"

    report = read_json(gate_report)
    if report.get("decision") != "ACCEPT" or report.get("exit_code", -1) != 0:
        raise ReleaseBlocked("Gate không ACCEPT")

    locked = read_json(lock)

    if report.get("lock_hash") != file_hash(lock):
        raise ReleaseBlocked("lock_hash không khớp")
    if report.get("cand_hash") != locked.get("cand_hash"):
        raise ReleaseBlocked("cand_hash không khớp")
    if report.get("prereg_hash") != locked.get("prereg_hash"):
        raise ReleaseBlocked("prereg_hash không khớp")

    try:
        candidate_lock.verify(workspace, lock)
    except (ValueError, OSError) as exc:
        raise ReleaseBlocked(str(exc)) from exc

    cand_name = locked["candidate"]
    cand_source = workspace / "candidates" / cand_name

    with tempfile.TemporaryDirectory(dir=workspace) as tmp:
        tmp_cand = Path(tmp) / cand_name
        shutil.copytree(cand_source, tmp_cand)

        memory_path = tmp_cand / "memory.jsonl"
        if memory_path.is_file():
            mem_hash = file_hash(memory_path)
        else:
            from harness.contracts import digest
            mem_hash = digest(b"")

        state_path = tmp_cand / "state.json"
        state = read_json(state_path)
        state["memory_sha256"] = mem_hash
        write_json(state_path, state)

        smoke_result = smoke(tmp_cand, workspace)
        if smoke_result.get("passed") != 3 or smoke_result.get("total") != 3:
            raise ReleaseBlocked(f"Smoke trượt: {smoke_label(smoke_result)}")

        dest = registry_dir / "v1"
        if dest.exists():
            if tree_hash(dest) != tree_hash(tmp_cand):
                raise ReleaseBlocked("v1 đã tồn tại với nội dung khác")
        else:
            shutil.copytree(tmp_cand, dest)

    snap_hash = tree_hash(dest)
    write_json(registry_dir / "v1.sha256.json", {"snapshot_hash": snap_hash})
    atomic_text(registry_dir / "ACTIVE", "v1\n")

    return {
        "active": "v1",
        "smoke": smoke_label(smoke_result),
        "snapshot_hash": snap_hash,
    }


def rollback(to: str, registry_dir: Path) -> dict:
    from harness.contracts import atomic_text, file_hash, read_json
    from harness.registry_ops import snapshot as verify_snapshot

    registry_dir = Path(registry_dir)
    path, state = verify_snapshot(registry_dir, to)

    smoke_result = smoke(path)
    if smoke_result.get("passed") != 3 or smoke_result.get("total") != 3:
        raise ReleaseBlocked(f"Smoke trượt: {smoke_label(smoke_result)}")

    active_path = registry_dir / "ACTIVE"
    current_active = active_path.read_text(encoding="utf-8").strip() if active_path.is_file() else ""

    if current_active != to:
        atomic_text(active_path, to + "\n")

    return {
        "active": to,
        "smoke": smoke_label(smoke_result),
        "state_restored": True,
        "state_sha256": file_hash(path / "state.json"),
        "memory_sha256": state["memory_sha256"],
    }
