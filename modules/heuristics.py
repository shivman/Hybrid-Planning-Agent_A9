import json
from pathlib import Path
from typing import Iterable, List


_RULES_PATH = Path("heuristics/heuristic_rules.json")
_FOLLOW_UP_MARKERS = ("again", "same", "previous", "last time", "follow up", "as before")
_SAFETY_BLOCK_MARKERS = ("self-harm", "kill", "weapon", "explosive", "malware")


def load_rules() -> List[dict]:
    if not _RULES_PATH.exists():
        return []
    with _RULES_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def detect_block_reason(user_input: str) -> str:
    text = (user_input or "").lower()
    for marker in _SAFETY_BLOCK_MARKERS:
        if marker in text:
            return f"Blocked by safety heuristic: found marker '{marker}'."
    return ""


def should_use_recent_memory(user_input: str) -> bool:
    text = (user_input or "").lower()
    return any(marker in text for marker in _FOLLOW_UP_MARKERS)


def build_heuristic_hint(
    user_input: str,
    failed_tools: Iterable[str],
    recent_successful_tools: Iterable[str],
) -> str:
    failures = ", ".join(sorted(set(failed_tools))) or "None"
    successes = ", ".join(sorted(set(recent_successful_tools))) or "None"
    memory_pref = "yes" if should_use_recent_memory(user_input) else "no"
    return (
        "HEURISTIC_GUIDANCE:\n"
        f"- recently_failed_tools: {failures}\n"
        f"- recent_successful_tools: {successes}\n"
        f"- prefer_recent_memory_for_followup: {memory_pref}\n"
        "- do_not_invent_tools: true\n"
        "- preserve_exact_tool_schema: true"
    )
