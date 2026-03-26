from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from config import Settings


@dataclass(frozen=True)
class Note:
    title: str
    content: str
    likes: int
    url: str
    topics: list[str]
    author: str = ""
    is_video: bool = False


def parse_like_count(raw_value: str) -> int:
    value = raw_value.strip().replace(",", "").replace("点赞", "")
    value = value.replace("赞", "").replace("+", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*([万千kK]?)", value)
    if not match:
        return 0
    number = float(match.group(1))
    unit = match.group(2)
    if unit == "万":
        number *= 10000
    elif unit in {"千", "k", "K"}:
        number *= 1000
    return int(number)


def _normalize_topic(topic: str) -> str:
    cleaned = re.sub(r"[#\s]+", "", topic)
    cleaned = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", cleaned)
    return cleaned[:18]


def _extract_topics(text: str) -> list[str]:
    candidates = re.findall(r"#([\u4e00-\u9fffA-Za-z0-9_]{2,20})", text)
    seen: set[str] = set()
    result: list[str] = []
    for item in candidates:
        topic = _normalize_topic(item)
        if topic and topic not in seen:
            seen.add(topic)
            result.append(topic)
    return result


def _build_note_content(title: str, text: str, like_text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    cleaned_lines: list[str] = []
    noise_words = {"点赞", "赞", "评论", "收藏", "分享", "关注", "直播中", "置顶"}
    for line in lines:
        if line == title or line == like_text:
            continue
        if line in noise_words:
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?[万千kK]?", line):
            continue
        cleaned_lines.append(line)
    content = " ".join(cleaned_lines).strip()
    return content or text.strip()


def _looks_like_video(card: dict[str, Any]) -> bool:
    if card.get("has_video"):
        return True
    text = " ".join(
        [
            str(card.get("title", "")),
            str(card.get("text", "")),
            str(card.get("meta_text", "")),
        ]
    )
    video_markers = ("视频", "原声", "播放", "转场", "卡点", "bgm", "BGM")
    return any(marker in text for marker in video_markers)


def _looks_like_text_note(content: str) -> bool:
    plain_text = re.sub(r"#[^\s#]+", "", content)
    plain_text = re.sub(r"\s+", "", plain_text)
    return len(plain_text) >= 24


def _collect_cards(page: Any) -> list[dict[str, Any]]:
    script = """
    () => {
      const cards = [];
      const seen = new Set();
      const anchors = Array.from(document.querySelectorAll('a[href*="/explore/"]'));
      for (const anchor of anchors) {
        const href = anchor.href || '';
        if (!href || seen.has(href)) continue;
        seen.add(href);
        const container =
          anchor.closest('section') ||
          anchor.closest('div[class*="note"]') ||
          anchor.closest('div[class*="feed"]') ||
          anchor.parentElement;
        if (!container) continue;
        const text = (container.innerText || '').trim();
        if (!text) continue;
        const lines = text.split('\\n').map(line => line.trim()).filter(Boolean);
        const title = lines[0] || '';
        const likeLine = lines.find(line => /([0-9]+(?:\\.[0-9]+)?)(万|千|k|K)?/.test(line)) || '';
        const hasVideo = Boolean(
          container.querySelector('video') ||
          container.querySelector('[class*="video"]') ||
          container.querySelector('[class*="play"]') ||
          container.querySelector('[aria-label*="视频"]')
        );
        cards.push({
          url: href,
          title,
          text,
          like_text: likeLine,
          meta_text: (container.getAttribute('aria-label') || '').trim(),
          has_video: hasVideo,
        });
      }
      return cards;
    }
    """
    return page.evaluate(script)


def crawl_notes(settings: Settings) -> list[Note]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("缺少 playwright，请先安装依赖并执行 playwright install chromium") from exc

    notes: list[Note] = []
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(settings.browser_user_data_dir),
            headless=settings.headless,
            viewport={"width": 1440, "height": 2400},
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(settings.xhs_url, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(3000)

        raw_cards: list[dict[str, Any]] = []
        for _ in range(settings.scroll_rounds):
            raw_cards.extend(_collect_cards(page))
            page.mouse.wheel(0, 2600)
            page.wait_for_timeout(1600)

        context.close()

    seen_urls: set[str] = set()
    for card in raw_cards:
        url = card.get("url", "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        text = card.get("text", "").strip()
        title = card.get("title", "").strip() or "未命名笔记"
        content = _build_note_content(title, text, card.get("like_text", ""))
        likes = parse_like_count(card.get("like_text", ""))
        is_video = _looks_like_video(card)
        notes.append(
            Note(
                title=title,
                content=content,
                likes=likes,
                url=url,
                topics=_extract_topics(content),
                is_video=is_video,
            )
        )

    notes = [note for note in notes if note.likes > 0 and not note.is_video and _looks_like_text_note(note.content)]
    notes.sort(key=lambda item: item.likes, reverse=True)
    if not notes:
        raise RuntimeError("没有抓到有效的纯文字笔记，请确认页面可访问，或先登录后再运行。")
    return notes[: settings.max_notes]


def load_demo_notes() -> list[Note]:
    demo_rows = [
        (
            "通勤穿搭怎么穿才显贵",
            "我发现最近 #通勤穿搭 和 #早八穿什么 互动很高。核心不是买贵，而是颜色统一、版型利落、材质不皱。",
            18600,
        ),
        (
            "油痘肌护肤顺序终于搞懂了",
            "做对基础清洁比乱刷酸更重要。#油痘肌护肤 #护肤干货 #平价护肤 最近点赞都很高。",
            24200,
        ),
        (
            "3步做好租房改造",
            "小预算也能做出氛围感。#租房改造 #小户型收纳 #低成本布置",
            15300,
        ),
        (
            "普通人如何做副业内容",
            "别急着卖课，先做真实案例。#副业思路 #自媒体入门 #个人成长",
            19800,
        ),
        (
            "面试自我介绍模板直接套",
            "校招和社招都能用。#求职面试 #简历优化 #职场干货",
            21000,
        ),
        (
            "减脂期早餐怎么吃不饿",
            "关键是蛋白质和体积感。#减脂早餐 #减脂饮食 #健身打卡",
            26500,
        ),
        (
            "英语口语30天提升计划",
            "每天只做一件事：开口复述。#英语口语 #学习方法 #自律提升",
            17100,
        ),
        (
            "新手做自媒体最容易踩的坑",
            "内容一上来就求转化，用户会跑。#自媒体入门 #副业思路 #内容创作",
            22300,
        ),
        (
            "平价护肤也能稳定皮肤",
            "把预算放在精简有效上。#平价护肤 #护肤干货 #油痘肌护肤",
            19400,
        ),
        (
            "小个子通勤裤子怎么选",
            "高腰直筒比阔腿更稳。#小个子穿搭 #通勤穿搭 #早八穿什么",
            17500,
        ),
    ]
    return [
        Note(
            title=title,
            content=content,
            likes=likes,
            url=f"demo://{index}",
            topics=_extract_topics(content),
            is_video=False,
        )
        for index, (title, content, likes) in enumerate(demo_rows, start=1)
    ]
