import json
import time
from pathlib import Path
from typing import Any, Dict, List


_HISTORY_PATH = Path("memory/historical_conversation_store.json")


def _read_all() -> List[Dict[str, Any]]:
    if not _HISTORY_PATH.exists():
        return []
    with _HISTORY_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def append_history(record: Dict[str, Any]) -> None:
    _HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    all_records = _read_all()
    payload = {
        "timestamp": time.time(),
        **record,
    }
    all_records.append(payload)
    with _HISTORY_PATH.open("w", encoding="utf-8") as f:
        json.dump(all_records, f, indent=2)
