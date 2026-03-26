from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from books import BOOKS, Book, select_book_for_day
from config import Settings
from renderer import render_post
from writer import GeneratedPost, generate_book_post


@dataclass(frozen=True)
class RenderedBookPost:
    book: Book
    day_index: int
    target_date: date
    post: GeneratedPost
    image_files: list[Path]
    background: Path | None


def resolve_book(index: int | None = None, target_date: date | None = None) -> tuple[Book, int, date]:
    if index is not None:
        if not 1 <= index <= len(BOOKS):
            raise RuntimeError(f"--index 只能在 1 到 {len(BOOKS)} 之间")
        return BOOKS[index - 1], index, target_date or date.today()

    actual_date = target_date or date.today()
    book, day_index = select_book_for_day(actual_date)
    return book, day_index, actual_date


def parse_target_date(raw_date: str | None) -> date | None:
    if not raw_date:
        return None
    return datetime.strptime(raw_date, "%Y-%m-%d").date()


def pick_background(project_root: Path, book_index: int) -> Path | None:
    pictures = sorted((project_root / "pictures").glob("*.png"))
    if not pictures:
        return None
    return pictures[(book_index - 1) % len(pictures)]


def build_book_assets(
    settings: Settings,
    index: int | None = None,
    target_date: date | None = None,
    output_subdir: str | None = None,
) -> RenderedBookPost:
    book, day_index, actual_date = resolve_book(index=index, target_date=target_date)
    post = generate_book_post(book, day_index, actual_date, settings)
    background = pick_background(settings.project_root, day_index)
    image_files = render_post(post, settings, background_image=background, output_subdir=output_subdir)
    return RenderedBookPost(
        book=book,
        day_index=day_index,
        target_date=actual_date,
        post=post,
        image_files=image_files,
        background=background,
    )
