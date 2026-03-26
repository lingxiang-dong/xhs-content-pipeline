from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from books import BOOKS


@dataclass(frozen=True)
class DraftHistoryItem:
    index: int
    title: str
    saved_at: str


@dataclass(frozen=True)
class DraftState:
    drafted_indices: list[int]
    history: list[DraftHistoryItem]


def _state_path(project_root: Path) -> Path:
    return project_root / "output" / "draft_state.json"


def load_draft_state(project_root: Path) -> DraftState:
    path = _state_path(project_root)
    if not path.exists():
        return DraftState(drafted_indices=[], history=[])
    data = json.loads(path.read_text(encoding="utf-8"))
    history = [
        DraftHistoryItem(
            index=int(item["index"]),
            title=str(item["title"]),
            saved_at=str(item["saved_at"]),
        )
        for item in data.get("history", [])
    ]
    drafted_indices = [int(item) for item in data.get("drafted_indices", [])]
    return DraftState(drafted_indices=drafted_indices, history=history)


def save_draft_state(project_root: Path, state: DraftState) -> Path:
    path = _state_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "drafted_indices": state.drafted_indices,
        "history": [
            {"index": item.index, "title": item.title, "saved_at": item.saved_at}
            for item in state.history
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def next_undrafted_index(project_root: Path) -> int:
    state = load_draft_state(project_root)
    drafted = set(state.drafted_indices)
    for index in range(1, len(BOOKS) + 1):
        if index not in drafted:
            return index
    raise RuntimeError("100 本书都已经保存到草稿箱了")


def is_drafted(project_root: Path, index: int) -> bool:
    return index in set(load_draft_state(project_root).drafted_indices)


def mark_drafted(project_root: Path, index: int) -> Path:
    state = load_draft_state(project_root)
    if index in state.drafted_indices:
        return _state_path(project_root)

    history = list(state.history)
    history.append(
        DraftHistoryItem(
            index=index,
            title=BOOKS[index - 1].title,
            saved_at=datetime.now().isoformat(timespec="seconds"),
        )
    )
    drafted_indices = sorted([*state.drafted_indices, index])
    return save_draft_state(
        project_root,
        DraftState(drafted_indices=drafted_indices, history=history),
    )
