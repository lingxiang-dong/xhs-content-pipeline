from __future__ import annotations

import argparse
from pathlib import Path

from books import BOOKS
from config import Settings
from pipeline import build_book_assets, parse_target_date


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="100本书每日推荐图文生成器")
    parser.add_argument("--date", help="指定日期，格式 YYYY-MM-DD")
    parser.add_argument("--index", type=int, help="直接指定第几本书，1 到 100")
    parser.add_argument("--list", action="store_true", help="只输出 100 本书目录")
    return parser

def _write_summary(output_path: Path, record: dict[str, object]) -> None:
    sections = [
        "# 每日推荐一本书",
        "",
        f"- 日期：{record['date']}",
        f"- 第 {record['index']} 本",
        f"- 书名：{record['book']}",
        f"- 作者：{record['author']}",
        f"- 图片：{', '.join(record['images'])}",
        "",
        "## 标题",
        "",
        *[f"- {item}" for item in record["titles"]],
        "",
        "## 正文",
        "",
        record["content"],
        "",
    ]
    output_path.write_text("\n".join(sections), encoding="utf-8")
def main() -> None:
    args = _build_parser().parse_args()
    if args.list:
        for index, book in enumerate(BOOKS, start=1):
            print(f"{index:03d}. {book.title} | {book.author} | {book.category}")
        return

    settings = Settings.from_env()
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    print(f"AI配置状态: {'已配置' if settings.ai_enabled else '未配置'}")

    rendered = build_book_assets(
        settings=settings,
        index=args.index,
        target_date=parse_target_date(args.date),
    )
    book = rendered.book
    day_index = rendered.day_index
    target_date = rendered.target_date
    post = rendered.post
    background = rendered.background
    image_files = rendered.image_files
    image_names = [str(path.relative_to(settings.project_root)) for path in image_files]

    print(f"[Day {day_index}] {book.title} | {book.author}")
    for title_index, title in enumerate(post.titles, start=1):
        print(f"  标题{title_index}: {title}")
    print(f"  展示短句: {post.display_line}")
    print("  正文:")
    for line in post.content.splitlines():
        print(f"    {line}")
    if background:
        print(f"  背景图: {background.name}")
    print(f"  图片: {', '.join(image_names)}")
    print(f"  配图提示词: {post.image_prompt}")
    print(f"  生成来源: {post.source}")

    _write_summary(
        settings.output_dir / "summary.md",
        {
            "date": target_date.isoformat(),
            "index": day_index,
            "book": book.title,
            "author": book.author,
            "titles": post.titles,
            "content": post.content,
            "images": image_names,
        },
    )


if __name__ == "__main__":
    main()
