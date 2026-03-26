from __future__ import annotations

import argparse

from config import Settings
from draft_state import is_drafted, mark_drafted, next_undrafted_index
from pipeline import build_book_assets, parse_target_date
from publisher import save_to_xiaohongshu_draft


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="生成每日书单并自动发布到小红书（仅自己可见）")
    parser.add_argument("--index", type=int, help="直接指定第几本书，1 到 100")
    parser.add_argument("--date", help="指定日期，格式 YYYY-MM-DD")
    parser.add_argument("--login", action="store_true", help="只打开创作页并复用登录态")
    parser.add_argument("--keep-open", action="store_true", help="保存后额外保留浏览器几秒")
    parser.add_argument("--force", action="store_true", help="忽略已发标记，强制再次保存指定书目")
    parser.add_argument("--output-subdir", default="drafts", help="输出子目录，默认 drafts")
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    settings = Settings.from_env()
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    target_date = parse_target_date(args.date)

    index = args.index
    if not args.login and index is None and target_date is None:
        index = next_undrafted_index(settings.project_root)

    if not args.login and index is not None and not args.force and is_drafted(settings.project_root, index):
        raise RuntimeError(f"第 {index} 本已经进过草稿箱了，如需重发请加 --force")

    rendered = build_book_assets(
        settings=settings,
        index=index,
        target_date=target_date,
        output_subdir=args.output_subdir,
    )

    print(f"[Day {rendered.day_index}] {rendered.book.title} | {rendered.book.author}")
    result = save_to_xiaohongshu_draft(
        settings=settings,
        rendered=rendered,
        keep_browser_open=args.keep_open,
        login_only=args.login,
        status_callback=lambda message: print(f"进度: {message}"),
    )

    print(f"标题: {result.title}")
    print(f"图片数: {result.image_count}")
    print(f"页面: {result.publish_url}")
    print(f"结果: {'已发布（仅自己可见）' if result.published else '仅登录/未发布'}")
    if result.screenshot:
        print(f"截图: {result.screenshot.relative_to(settings.project_root)}")
    if result.published and not args.login:
        state_path = mark_drafted(settings.project_root, rendered.day_index)
        print(f"已标记: 第{rendered.day_index}本")
        print(f"状态文件: {state_path.relative_to(settings.project_root)}")


if __name__ == "__main__":
    main()
