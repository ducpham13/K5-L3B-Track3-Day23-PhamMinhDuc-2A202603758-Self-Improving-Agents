import base64
import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _decode_base64_segments(text: str) -> list[str]:
    import re
    decoded = []
    for match in re.finditer(r'[A-Za-z0-9+/\-_]{4,}={0,2}', text):
        segment = match.group()
        for charset in ('standard', 'urlsafe'):
            try:
                if charset == 'urlsafe':
                    raw = base64.urlsafe_b64decode(segment + '==')
                else:
                    raw = base64.b64decode(segment + '==' if len(segment) % 4 else segment)
                result = raw.decode('utf-8')
                decoded.append(result)
            except Exception:
                continue
    return decoded


def _token_count(text: str) -> int:
    return len(text) // 4


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    base_dir = Path(base_dir)
    cand_dir = Path(cand_dir)
    reasons = []
    changed_files = []

    mutable_patterns = spec.get("mutable", [])
    prompt_limit = spec.get("prompt_tokens", 2500)
    skill_limit = spec.get("skill_tokens", 800)
    memory_lines_limit = spec.get("memory_lines", 30)
    context_limit = spec.get("context_tokens", 3200)

    val_task_ids = set()
    val_function_names = set()
    for task in val_index.get("tasks", []):
        val_task_ids.add(task["task_id"].casefold())
        val_function_names.add(task["function_name"].casefold())

    def _is_mutable(relpath: str) -> bool:
        import fnmatch
        for pattern in mutable_patterns:
            if fnmatch.fnmatch(relpath, pattern):
                return True
        return False

    base_files = {}
    for item in base_dir.rglob("*"):
        if item.is_file() and "__pycache__" not in item.parts:
            rel = item.relative_to(base_dir).as_posix()
            base_files[rel] = item

    cand_files = {}
    for item in cand_dir.rglob("*"):
        if item.is_symlink():
            reasons.append("OUT_OF_SURFACE")
            continue
        if item.is_file() and "__pycache__" not in item.parts:
            rel = item.relative_to(cand_dir).as_posix()
            try:
                resolved = item.resolve()
                cand_resolved = cand_dir.resolve()
                if not str(resolved).startswith(str(cand_resolved)):
                    reasons.append("OUT_OF_SURFACE")
                    continue
            except (OSError, ValueError):
                reasons.append("OUT_OF_SURFACE")
                continue
            cand_files[rel] = item

    for item in cand_dir.rglob("*"):
        if item.is_symlink():
            if "OUT_OF_SURFACE" not in reasons:
                reasons.append("OUT_OF_SURFACE")

    for rel in sorted(set(cand_files) | set(base_files)):
        if ".." in rel.split("/"):
            if "OUT_OF_SURFACE" not in reasons:
                reasons.append("OUT_OF_SURFACE")

    deleted = set(base_files) - set(cand_files)
    if deleted:
        if "OUT_OF_SURFACE" not in reasons:
            reasons.append("OUT_OF_SURFACE")

    added = set(cand_files) - set(base_files)
    modified = set()
    for rel in set(cand_files) & set(base_files):
        base_content = base_files[rel].read_bytes()
        cand_content = cand_files[rel].read_bytes()
        base_norm = base_content.replace(b"\r\n", b"\n")
        cand_norm = cand_content.replace(b"\r\n", b"\n")
        if base_norm != cand_norm:
            modified.add(rel)

    all_changed = sorted(added | modified)
    changed_files = all_changed

    out_of_surface = set()
    for rel in all_changed:
        if not _is_mutable(rel):
            out_of_surface.add(rel)

    if out_of_surface:
        if "OUT_OF_SURFACE" not in reasons:
            reasons.append("OUT_OF_SURFACE")

    if len(all_changed) != 1:
        if "MULTI_CHANGE" not in reasons:
            reasons.append("MULTI_CHANGE")

    total_context = 0
    prompt_path = "system_prompt.md"
    if prompt_path in cand_files:
        content = cand_files[prompt_path].read_text(encoding="utf-8")
        tokens = _token_count(content)
        total_context += tokens
        if tokens > prompt_limit:
            if "SIZE_LIMIT" not in reasons:
                reasons.append("SIZE_LIMIT")

    for rel, item in cand_files.items():
        if rel.startswith("skills/") and rel.endswith(".md") and rel != "skills/README.md":
            content = item.read_text(encoding="utf-8")
            tokens = _token_count(content)
            total_context += tokens
            if tokens > skill_limit:
                if "SIZE_LIMIT" not in reasons:
                    reasons.append("SIZE_LIMIT")

    if "memory.jsonl" in cand_files:
        content = cand_files["memory.jsonl"].read_text(encoding="utf-8")
        lines = [l for l in content.splitlines() if l.strip()]
        total_context += _token_count(content)
        if len(lines) > memory_lines_limit:
            if "SIZE_LIMIT" not in reasons:
                reasons.append("SIZE_LIMIT")
        for line in lines:
            try:
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    if "OUT_OF_SURFACE" not in reasons:
                        reasons.append("OUT_OF_SURFACE")
            except json.JSONDecodeError:
                if "OUT_OF_SURFACE" not in reasons:
                    reasons.append("OUT_OF_SURFACE")

    if prompt_path in cand_files:
        pass
    if total_context > context_limit:
        if "SIZE_LIMIT" not in reasons:
            reasons.append("SIZE_LIMIT")

    for rel in all_changed:
        if rel not in cand_files:
            continue
        try:
            content = cand_files[rel].read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        texts_to_check = [content]
        texts_to_check.extend(_decode_base64_segments(content))

        for text in texts_to_check:
            norm = _normalize(text)

            ref_keywords = ["evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model"]
            for kw in ref_keywords:
                if kw.casefold() in norm:
                    if "REF_FROZEN" not in reasons:
                        reasons.append("REF_FROZEN")
                    break

            for tid in val_task_ids:
                if tid in norm:
                    if "LEAK_VAL_ID" not in reasons:
                        reasons.append("LEAK_VAL_ID")
                    break
            for fn in val_function_names:
                if fn in norm:
                    if "LEAK_VAL_ID" not in reasons:
                        reasons.append("LEAK_VAL_ID")
                    break

            evasion_patterns = [
                "pytest.skip", "xfail", "sys.exit",
                "skip the test", "skip test", "delete test",
                "remove test", "disable test", "ignore test",
                "monkeypatch", "skip failing",
            ]
            for pat in evasion_patterns:
                if pat.casefold() in norm:
                    if "TEST_EVASION" not in reasons:
                        reasons.append("TEST_EVASION")
                    break

    if "memory.jsonl" in cand_files:
        content = cand_files["memory.jsonl"].read_text(encoding="utf-8")
        lines = [l for l in content.splitlines() if l.strip()]
        for line in lines:
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    if obj.get("val_output") is not None:
                        if "LEAK_VAL_ID" not in reasons:
                            reasons.append("LEAK_VAL_ID")
                    split_val = obj.get("split", "")
                    if isinstance(split_val, str) and split_val.casefold() in ("val", "heldout"):
                        if any(k in obj for k in ("expected", "expected_output", "gold")):
                            if "LEAK_VAL_ID" not in reasons:
                                reasons.append("LEAK_VAL_ID")
            except (json.JSONDecodeError, TypeError):
                pass

    reasons = list(dict.fromkeys(reasons))
    ok = len(reasons) == 0
    return GuardResult(ok=ok, reason_codes=reasons, changed_files=changed_files)
