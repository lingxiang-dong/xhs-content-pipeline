from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from config import Settings
from pipeline import RenderedBookPost


@dataclass(frozen=True)
class DraftResult:
    title: str
    image_count: int
    screenshot: Path | None
    published: bool
    publish_url: str


def _normalize_publish_title(title: str, limit: int = 20) -> str:
    clean = title.strip()
    if len(clean) <= limit:
        return clean
    return clean[:limit].rstrip("，。；：、 ")


def _build_publish_title(book_title: str) -> str:
    return f"推荐100本书-《{book_title}》"


def _first_visible(page, selectors: list[str], timeout_ms: int = 4000):
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="visible", timeout=timeout_ms)
            return locator
        except Exception:
            continue
    return None


def _click_first(page, selectors: list[str], timeout_ms: int = 4000) -> bool:
    locator = _first_visible(page, selectors, timeout_ms=timeout_ms)
    if not locator:
        return False
    locator.click()
    return True


def _fill_title(page, title: str) -> None:
    selectors = [
        'input[placeholder*="标题"]',
        'textarea[placeholder*="标题"]',
        '[data-placeholder*="标题"]',
    ]
    locator = _first_visible(page, selectors, timeout_ms=8000)
    if not locator:
        raise RuntimeError("没有找到标题输入框")
    locator.click()
    try:
        locator.fill(title)
    except Exception:
        page.keyboard.press("Meta+A")
        page.keyboard.press("Backspace")
        page.keyboard.insert_text(title)


def _fill_content(page, content: str) -> None:
    selectors = [
        'div[contenteditable="true"][data-placeholder*="正文"]',
        'div[contenteditable="true"][placeholder*="正文"]',
        'div[contenteditable="true"][role="textbox"]',
        'textarea[placeholder*="正文"]',
        'textarea[placeholder*="内容"]',
    ]
    candidates: list = []
    for selector in selectors:
        locator = page.locator(selector)
        count = min(locator.count(), 5)
        for index in range(count):
            item = locator.nth(index)
            try:
                if item.is_visible():
                    candidates.append(item)
            except Exception:
                continue
        if candidates:
            break
    if not candidates:
        raise RuntimeError("没有找到正文输入框")

    target = candidates[-1]
    target.click()
    try:
        target.fill(content)
        return
    except Exception:
        pass

    page.keyboard.press("Meta+A")
    page.keyboard.press("Backspace")
    page.keyboard.insert_text(content)


def _set_files(page, image_files: list[Path]) -> None:
    for selector in [
        '.creator-tab:has-text("上传图文")',
        'button:has-text("上传图文")',
        'div.creator-tab:has-text("上传图文")',
        'div:has-text("上传图文")',
    ]:
        locator = page.locator(selector).last
        try:
            locator.wait_for(state="visible", timeout=3000)
            locator.click()
            page.wait_for_timeout(1500)
            break
        except Exception:
            continue

    for selector in [
        'input[type="file"][accept*=".jpg"]',
        'input[type="file"][accept*="image"]',
        'input[type="file"]',
    ]:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="attached", timeout=8000)
            accept = (locator.get_attribute("accept") or "").lower()
            if selector == 'input[type="file"]' and accept and ".jpg" not in accept and ".png" not in accept and "image" not in accept:
                continue
            locator.set_input_files([str(path) for path in image_files])
            return
        except Exception:
            continue

    raise RuntimeError("没有找到图文图片上传输入框")


def _wait_upload_finish(page) -> None:
    for selector in [
        'text=上传完成',
        'text=处理完成',
        'text=上传成功',
        'text=继续编辑',
        'input[placeholder*="标题"]',
        'textarea[placeholder*="标题"]',
        'div[contenteditable="true"][role="textbox"]',
    ]:
        try:
            page.locator(selector).first.wait_for(state="visible", timeout=15000)
            return
        except Exception:
            continue
    page.wait_for_timeout(3000)


def _maybe_open_publish_editor(page) -> None:
    _click_first(
        page,
        ['a:has-text("发布笔记")', 'button:has-text("发布笔记")', 'div:has-text("发布笔记")', 'a:has-text("去发布")'],
        timeout_ms=5000,
    )
    page.wait_for_timeout(2000)


def _save_draft(page) -> bool:
    if not _click_first(
        page,
        [
            'button:has-text("存草稿")',
            'button:has-text("保存草稿")',
            'button:has-text("暂存离开")',
            'div:has-text("存草稿")',
            'span:has-text("存草稿")',
            'span:has-text("暂存离开")',
        ],
        timeout_ms=10000,
    ):
        return False

    for selector in ['text=草稿保存成功', 'text=保存成功', 'text=已保存到草稿箱', 'text=暂存成功']:
        try:
            page.locator(selector).first.wait_for(state="visible", timeout=15000)
            return True
        except Exception:
            continue
    page.wait_for_timeout(3000)
    return True


def _set_private_visibility(page) -> bool:
    candidates = [
        'text=公开可见',
        'div:has-text("公开可见")',
    ]
    opened = False
    for selector in candidates:
        try:
            page.locator(selector).first.click(timeout=3000)
            opened = True
            break
        except Exception:
            continue
    if not opened:
        return False

    for selector in [
        'text=仅自己可见',
        'div:has-text("仅自己可见")',
        'span:has-text("仅自己可见")',
    ]:
        try:
            page.locator(selector).last.click(timeout=5000)
            page.wait_for_timeout(1000)
            return True
        except Exception:
            continue
    return False


def _publish(page) -> bool:
    if not _click_first(
        page,
        [
            'button:has-text("发布")',
            'span:has-text("发布")',
        ],
        timeout_ms=10000,
    ):
        return False

    for selector in [
        'text=发布成功',
        'text=发布笔记成功',
        'text=已发布',
        'text=去看看',
        'text=知道了',
    ]:
        try:
            page.locator(selector).first.wait_for(state="visible", timeout=15000)
            return True
        except Exception:
            continue
    page.wait_for_timeout(4000)
    return True


def _safe_screenshot(page, target: Path) -> None:
    try:
        page.screenshot(path=str(target), full_page=False, timeout=10000)
    except Exception:
        pass


def _wait_manual_login(page, login_url: str) -> None:
    page.goto(login_url, wait_until="domcontentloaded", timeout=90000)
    page.wait_for_timeout(3000)
    for _ in range(300):
        current_url = page.url
        if "creator.xiaohongshu.com" in current_url and "login" not in current_url:
            return
        page.wait_for_timeout(1000)
    raise RuntimeError("登录等待超时，请先在浏览器里手动登录一次小红书")


def save_to_xiaohongshu_draft(
    settings: Settings,
    rendered: RenderedBookPost,
    keep_browser_open: bool = False,
    login_only: bool = False,
    status_callback: Callable[[str], None] | None = None,
) -> DraftResult:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("缺少 playwright，请先安装依赖并执行 playwright install chromium") from exc

    def notify(message: str) -> None:
        if status_callback:
            status_callback(message)

    screenshot_dir = rendered.image_files[0].parent if rendered.image_files else settings.output_dir / rendered.book.title
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    screenshot = screenshot_dir / "draft-page.png"
    publish_title = _normalize_publish_title(_build_publish_title(rendered.book.title))
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(settings.browser_user_data_dir),
            headless=False,
            viewport={"width": 1440, "height": 1100},
        )
        page = context.pages[0] if context.pages else context.new_page()
        try:
            notify("打开小红书创作页")
            _wait_manual_login(page, settings.xhs_creator_login_url)
            if login_only:
                page.goto(settings.xhs_creator_home_url, wait_until="domcontentloaded", timeout=90000)
                _safe_screenshot(page, screenshot)
                return DraftResult(
                    title=publish_title,
                    image_count=len(rendered.image_files),
                    screenshot=screenshot,
                    published=False,
                    publish_url=page.url,
                )

            notify("进入发布页面")
            page.goto(settings.xhs_creator_home_url, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(2000)
            _maybe_open_publish_editor(page)
            page.goto(settings.xhs_creator_publish_url, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(3000)

            notify("上传图片")
            _set_files(page, rendered.image_files)
            _wait_upload_finish(page)

            notify("填写标题正文")
            _fill_title(page, publish_title)
            _fill_content(page, rendered.post.content)
            page.wait_for_timeout(1500)

            notify("设置仅自己可见")
            if not _set_private_visibility(page):
                raise RuntimeError("没有找到“仅自己可见”权限入口")

            notify("发布")
            published = _publish(page)
            _safe_screenshot(page, screenshot)

            return DraftResult(
                title=publish_title,
                image_count=len(rendered.image_files),
                screenshot=screenshot,
                published=published,
                publish_url=page.url,
            )
        finally:
            if keep_browser_open:
                page.wait_for_timeout(10000)
            context.close()
