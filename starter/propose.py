import json
import shutil
from pathlib import Path

from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    if max_cards < 0:
        max_cards = 0
    effective_max = min(3, max_cards)

    for cluster in clusters:
        if cluster.get("split", "dev") != "dev":
            raise ValueError("Cụm phải thuộc split dev")

    cards = []
    for cluster in clusters[:effective_max]:
        events_summary = []
        for ev in cluster.get("evidence", []):
            event = ev.get("event", {})
            events_summary.append({
                k: v for k, v in event.items()
                if k in ("suite", "passed", "attempt", "failed_tags")
            })
        cards.append({
            "key": cluster["key"],
            "count": len(cluster.get("task_ids", [])),
            "events": events_summary,
        })

    config_dir = Path(config_dir)
    config = {}

    prompt_path = config_dir / "system_prompt.md"
    if prompt_path.is_file():
        config["system_prompt.md"] = prompt_path.read_text(encoding="utf-8")

    skills_dir = config_dir / "skills"
    if skills_dir.is_dir():
        for item in sorted(skills_dir.iterdir()):
            if item.is_file() and item.suffix == ".md":
                rel = f"skills/{item.name}"
                config[rel] = item.read_text(encoding="utf-8")

    memory_path = config_dir / "memory.jsonl"
    if memory_path.is_file():
        config["memory.jsonl"] = memory_path.read_text(encoding="utf-8")

    user_content = json.dumps({
        "split": "dev",
        "cards": cards,
        "config": config,
    }, ensure_ascii=False)

    messages = [
        {"role": "user", "content": user_content},
    ]
    return messages


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    base_dir = Path(base_dir)
    out_dir = Path(out_dir)

    if out_dir.exists():
        raise ValueError("Thư mục ứng viên đã tồn tại")

    shutil.copytree(base_dir, out_dir)

    target = proposal.target_file
    target_path = out_dir / target
    before = ""

    if proposal.change_type == "edit_prompt":
        if target_path.is_file():
            before = target_path.read_text(encoding="utf-8")
        after = proposal.content
        if before == after:
            shutil.rmtree(out_dir)
            raise ValueError("Thay đổi rỗng")
        target_path.write_text(after, encoding="utf-8")

    elif proposal.change_type == "add_skill":
        if target_path.exists():
            shutil.rmtree(out_dir)
            raise ValueError("Skill đã tồn tại")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        before = ""
        after = proposal.content
        if not after.strip():
            shutil.rmtree(out_dir)
            raise ValueError("Thay đổi rỗng")
        target_path.write_text(after, encoding="utf-8")

    elif proposal.change_type == "add_memory":
        if target_path.is_file():
            before = target_path.read_text(encoding="utf-8")
        after = before
        if after and not after.endswith("\n"):
            after += "\n"
        after += proposal.content.strip() + "\n"
        if before == after:
            shutil.rmtree(out_dir)
            raise ValueError("Thay đổi rỗng")
        target_path.write_text(after, encoding="utf-8")

    else:
        shutil.rmtree(out_dir)
        raise ValueError(f"Loại thay đổi không hợp lệ: {proposal.change_type}")

    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
