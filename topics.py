from __future__ import annotations

import re
from dataclasses import dataclass, field

from crawler import Note


@dataclass
class TopicSummary:
    name: str
    total_likes: int = 0
    note_count: int = 0
    sample_titles: list[str] = field(default_factory=list)
    sample_snippets: list[str] = field(default_factory=list)
    note_urls: set[str] = field(default_factory=set)


def _fallback_topic(note: Note) -> str:
    source = (note.content or note.title).replace("#", " ")
    source = re.sub(r"\s+", " ", source).strip()
    pieces = re.split(r"[，。！？、/ ]", source)
    for piece in pieces:
        cleaned = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", piece)
        if 4 <= len(cleaned) <= 12:
            return cleaned
    return (re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", source) or "热门选题")[:8]


def build_top_topics(notes: list[Note], limit: int) -> list[TopicSummary]:
    bucket: dict[str, TopicSummary] = {}
    for note in notes:
        topics = note.topics or [_fallback_topic(note)]
        for topic in list(dict.fromkeys(topics)):
            summary = bucket.setdefault(topic, TopicSummary(name=topic))
            summary.total_likes += note.likes
            summary.note_count += 1
            summary.note_urls.add(note.url)
            if len(summary.sample_titles) < 3:
                summary.sample_titles.append(note.title)
            if len(summary.sample_snippets) < 3:
                summary.sample_snippets.append(note.content[:120])

    ranked = sorted(
        bucket.values(),
        key=lambda item: (item.total_likes, item.note_count, item.name),
        reverse=True,
    )

    selected: list[TopicSummary] = []
    for candidate in ranked:
        if not selected:
            selected.append(candidate)
            if len(selected) >= limit:
                break
            continue

        is_too_similar = False
        for existing in selected:
            overlap = len(candidate.note_urls & existing.note_urls)
            base = min(len(candidate.note_urls), len(existing.note_urls)) or 1
            if overlap / base >= 0.8:
                is_too_similar = True
                break
        if is_too_similar:
            continue

        selected.append(candidate)
        if len(selected) >= limit:
            break
    return selected
