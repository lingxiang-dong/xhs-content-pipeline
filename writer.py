from __future__ import annotations

import json
import re
import ssl
from dataclasses import dataclass
from datetime import date
from itertools import combinations
from typing import Any
from urllib import error, request

import certifi

from books import Book
from config import Settings

CONTENT_MAX_CHARS = 500


@dataclass(frozen=True)
class GeneratedPost:
    subject: str
    meta_line: str
    display_line: str
    titles: list[str]
    content: str
    image_prompt: str
    source: str


def _extract_json_object(text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("模型返回中没有 JSON")
    return json.loads(match.group(0))


def _split_long_paragraph(paragraph: str, max_chars: int = 58) -> list[str]:
    text = paragraph.strip()
    if not text:
        return [""]
    if len(text) <= max_chars:
        return [text]

    sentences = re.split(r"(?<=[。！？；])", text)
    parts: list[str] = []
    current = ""
    for sentence in sentences:
        item = sentence.strip()
        if not item:
            continue
        candidate = f"{current}{item}"
        if current and len(candidate) > max_chars:
            parts.append(current.strip())
            current = item
        else:
            current = candidate
    if current:
        parts.append(current.strip())

    refined: list[str] = []
    for item in parts:
        if len(item) <= max_chars:
            refined.append(item)
            continue
        chunks = re.split(r"(?<=[，、：])", item)
        current_chunk = ""
        for chunk in chunks:
            clean = chunk.strip()
            if not clean:
                continue
            candidate = f"{current_chunk}{clean}"
            if current_chunk and len(candidate) > max_chars:
                refined.append(current_chunk.strip())
                current_chunk = clean
            else:
                current_chunk = candidate
        if current_chunk:
            refined.append(current_chunk.strip())

    return [item for item in refined if item]


def _normalize_content_spacing(content: str) -> str:
    paragraphs = [part.strip() for part in content.split("\n") if part.strip()]
    normalized: list[str] = []
    for paragraph in paragraphs:
        normalized.extend(_split_long_paragraph(paragraph, max_chars=46))
    return "\n\n".join(normalized).strip()


def _visible_text_length(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def _trim_content_to_limit(content: str, max_chars: int = CONTENT_MAX_CHARS) -> str:
    paragraphs = [part.strip() for part in content.split("\n\n") if part.strip()]
    if not paragraphs:
        return content.strip()

    kept: list[str] = []
    current_length = 0
    for paragraph in paragraphs:
        paragraph_length = _visible_text_length(paragraph)
        if current_length + paragraph_length <= max_chars:
            kept.append(paragraph)
            current_length += paragraph_length
            continue

        remaining = max_chars - current_length
        if remaining < 35:
            break

        sentences = [item.strip() for item in re.split(r"(?<=[。！？；])", paragraph) if item.strip()]
        partial = ""
        for sentence in sentences:
            candidate = f"{partial}{sentence}"
            if _visible_text_length(candidate) <= remaining:
                partial = candidate
            else:
                break
        if partial:
            kept.append(partial.strip())
        break

    return "\n\n".join(kept).strip()


BAD_PHRASES = [
    "适合展示在图片里的短句",
    "用于生成读书推荐知识卡片海报的图片提示词",
    "用于生成",
    "作为AI",
    "今天给大家分享",
    "值得读者因为其引发共鸣",
    "humanity",
    "crossroad",
]

GENERIC_PHRASES = [
    "很有力量",
    "很有韵味",
    "很治愈",
    "后劲很大",
    "值得一读",
    "引发共鸣",
]

COMMON_CHINESE_WORDS = {
    "这本书", "一个人", "他们", "自己", "生活", "命运", "时代", "故事", "人物", "情绪",
    "现实", "普通人", "日常", "小说", "散文", "诗歌", "内容", "文字", "作者", "书里",
    "这部书", "作品", "世界", "人生", "成长", "家庭", "亲情", "爱情", "故乡", "土地",
}


def _sentences(text: str) -> list[str]:
    return [item.strip() for item in re.split(r"[。！？；\n]+", text) if item.strip()]


def _extract_keywords(text: str) -> list[str]:
    candidates: list[str] = []
    for token in re.findall(r"[\u4e00-\u9fff]{2,8}", text):
        if token in COMMON_CHINESE_WORDS:
            continue
        if token not in candidates:
            candidates.append(token)
    return candidates[:12]


def _has_repeated_sentences(text: str) -> bool:
    sentences = _sentences(text)
    if len(sentences) < 4:
        return False
    unique_ratio = len(set(sentences)) / len(sentences)
    return unique_ratio < 0.75


def _looks_too_generic(content: str) -> bool:
    hit_count = sum(content.count(phrase) for phrase in GENERIC_PHRASES)
    return hit_count >= 4


def _misses_book_specifics(content: str, book: Book) -> bool:
    source = " ".join(part for part in [book.summary, book.highlight, book.hook] if part)
    keywords = _extract_keywords(source)
    if not keywords:
        return False

    hit_count = sum(1 for keyword in keywords if keyword in content)
    if hit_count >= 2:
        return False

    for left, right in combinations(keywords[:6], 2):
        if left in content and right in content:
            return False
    return True


def _first_paragraph_is_weak(content: str, book: Book) -> bool:
    paragraphs = [item.strip() for item in content.split("\n\n") if item.strip()]
    if not paragraphs:
        return True
    first = paragraphs[0]
    if any(bad in first for bad in BAD_PHRASES):
        return True
    if len(first) < 32:
        return True
    if not re.search(r"(写|讲|围绕|通过|聚焦|回望|展开|呈现|记录)", first):
        return True
    if book.summary:
        summary_keywords = _extract_keywords(book.summary)
        if summary_keywords and not any(keyword in first for keyword in summary_keywords[:4]):
            return True
    return False


def _looks_bad_title(title: str) -> bool:
    clean = title.strip()
    if not clean:
        return True
    if len(clean) < 10:
        return True
    if re.search(r"[A-Za-z]{4,}", clean):
        return True
    return any(item in clean for item in BAD_PHRASES)


def _looks_bad_content(content: str) -> bool:
    clean = content.strip()
    if _visible_text_length(clean) < 180:
        return True
    if any(item in clean for item in BAD_PHRASES):
        return True
    paragraphs = [item.strip() for item in clean.split("\n\n") if item.strip()]
    if len(paragraphs) < 5:
        return True
    if _has_repeated_sentences(clean):
        return True
    if _looks_too_generic(clean):
        return True
    return False


def _looks_bad_display_line(text: str) -> bool:
    clean = text.strip()
    if not clean:
        return True
    if any(item in clean for item in BAD_PHRASES):
        return True
    return len(clean) < 8 or len(clean) > 40


def _looks_bad_image_prompt(text: str) -> bool:
    clean = text.strip()
    if not clean:
        return True
    if any(item in clean for item in BAD_PHRASES):
        return True
    return len(clean) < 18


def _fallback_titles(book: Book) -> list[str]:
    return [
        f"如果你最近想读点有故事感的文字，试试《{book.title}》",
        f"这本《{book.title}》，很适合在安静的晚上慢慢读",
        f"《{book.title}》：一本会让你读完后沉默很久的书",
    ]


def _fallback_content(book: Book) -> str:
    summary = book.summary or f"这本书最打动人的地方，在于它让你看见：{book.hook}。"
    highlight = book.highlight or f"《{book.title}》真正厉害的地方，是它不会把情绪说满，却能把余味留得很长。"
    return "\n".join(
        [
            f"今天想推荐《{book.title}》。{summary}",
            "",
            f"读这本书时，你很容易被它写到的处境拽进去。它不是靠热闹情节取胜，而是把人物一步步推到现实里，让你看见人在日子和命运面前会怎样被改变。",
            "",
            f"{highlight}这种打动不是轻飘飘的感触，而是你会真的记住书里的人，记住他们怎么熬、怎么撑、怎么继续往前走。",
            "",
            f"我觉得《{book.title}》特别适合慢慢读。作者不是在替人物喊口号，而是在把那些不容易说出口的委屈、犹豫和舍不得，一层层写给你看。",
            "",
            f"如果你最近想读一本不空、读完心里会留下东西的{book.category}作品，这本书很值得放进书单。它不一定让人轻松，但很容易让人真正记住。",
            "",
            f"适合谁读：想知道这本书到底讲了什么的人，想读有内容的文学作品的人，或者最近刚好需要一点沉下来阅读的人。",
        ]
    ).strip()


def _fallback_display_line(book: Book) -> str:
    return book.highlight or f"读《{book.title}》，像在一段静下来的时间里重新看见自己。"


def _fallback_prompt(book: Book) -> str:
    return (
        f"读书推荐图文卡片，主题《{book.title}》，作者{book.author}，"
        "风格安静克制、书香感、米白底色、中文大标题、正文分段清晰、适合1080x1440竖版海报。"
    )


def _call_llm(book: Book, day_index: int, target_date: date, settings: Settings) -> GeneratedPost:
    endpoint = f"{settings.llm_base_url}/chat/completions"
    prompt = f"""
你是一个成熟的小红书读书博主。请围绕这本书输出 JSON：
{{
  "display_line": "适合展示在图片里的短句，12到28字",
  "titles": ["标题1", "标题2", "标题3"],
  "content": "可直接发布的读书推荐正文成稿，纯文字，分段输出",
  "image_prompt": "用于生成读书推荐知识卡片海报的图片提示词"
}}

书籍信息：
- 书名：{book.title}
- 作者：{book.author}
- 分类：{book.category}
- 推荐角度：{book.hook}
- 事实提纲1（这本书讲了什么）：{book.summary or '请根据书名和作者写出准确内容梗概'}
- 事实提纲2（最打动人的点）：{book.highlight or '请写出这本书独有的情绪或力量'}
- 今日序号：第{day_index}本
- 日期：{target_date.isoformat()}

要求：
1. 正文必须是可直接发布的最终成稿，不要写提示话术。
2. 不要编造情节细节，不要长篇引用原文，不要像论文摘要。
3. 要写清：这本书大概讲什么、核心人物或核心处境是什么、它最打动人的点、为什么值得读、适合谁读。
4. 风格要像小红书读书博主，真诚、克制、有推荐感，但不要浮夸。
5. 正文长度控制在 320 到 500 字，分成 5 到 7 段，每段 1 到 3 句。
6. 标题不要太泛，必须像真实会发出去的小红书标题，长度控制在 14 到 28 个字。
7. 标题优先使用这些角度之一：适合某类人、一个瞬间被打动、读完后的感受、为什么值得一读。
8. 标题不要只写书名，不要写成论文题目，不要过度营销。
9. 正文结尾加一句自然的收束，可以是“如果你最近刚好处在类似阶段，这本书值得翻开看看”这种感觉。
10. 不要 emoji，不要 markdown 代码块，不要出现“作为AI”“今天给大家分享”这种陈词滥调。
11. display_line 要像摘录感短句，适合展示在图片上，但请用原创表达，不要直接照搬原书原句。
12. image_prompt 要体现“小红书读书卡片、安静、治愈、书香感、奶油色、留白感、适合竖版图文”。
13. 正文绝对不要空洞，不要出现“很有力量”“很有韵味”“很治愈”这种没有内容支撑的泛话。
14. 正文必须尽量写出这本书独有的内容精华，而不是任意一本到处都能套用的推荐模板。
15. 如果是小说或故事性作品，要点出它讲了怎样的人生处境、人物关系或命运走向；如果是散文或诗歌，要点出它的气质、观察对象和最值得读的部分。
16. 第一段必须明确交代“这本书讲了什么”，不能一上来只抒情。
17. 上面的“事实提纲”只是素材，不是成稿，不能照抄原句，必须重新组织成自然中文。
18. 不要故作玄虚，不要硬拗文艺腔，不要写得像评论家，不要出现明显失真的情节细节。
""".strip()
    body: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": [
            {
                "role": "system",
                "content": "你输出稳定、可解析的 JSON。你会把素材改写成自然中文，不会照抄提纲，不会空泛。",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
    }
    if "openrouter.ai" in settings.llm_base_url and settings.llm_model != "openrouter/free":
        body["models"] = [settings.llm_model, "openrouter/free"]
    payload = json.dumps(body).encode("utf-8")
    req = request.Request(
        endpoint,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.llm_api_key}",
            "HTTP-Referer": "https://local.codex.cli",
            "X-Title": "xhs-content-pipeline",
        },
        method="POST",
    )
    ssl_context = ssl.create_default_context(cafile=certifi.where())
    try:
        with request.urlopen(req, timeout=settings.request_timeout, context=ssl_context) as response:
            raw = response.read().decode("utf-8")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"模型调用失败: HTTP {exc.code} {detail[:300]}") from exc
    parsed_response = json.loads(raw)
    content = parsed_response["choices"][0]["message"]["content"]
    data = _extract_json_object(content)
    titles = [item.strip() for item in data.get("titles", []) if item.strip()][:3]
    generated = GeneratedPost(
        subject=book.title,
        meta_line=f"{book.author} · {book.category} · 第{day_index}本",
        display_line=data.get("display_line", "").strip() or _fallback_display_line(book),
        titles=titles or _fallback_titles(book),
        content=_trim_content_to_limit(_normalize_content_spacing(data.get("content", "").strip() or _fallback_content(book))),
        image_prompt=data.get("image_prompt", "").strip() or _fallback_prompt(book),
        source="ai",
    )
    if (
        any(_looks_bad_title(title) for title in generated.titles)
        or _looks_bad_display_line(generated.display_line)
        or _looks_bad_content(generated.content)
        or _looks_bad_image_prompt(generated.image_prompt)
        or _first_paragraph_is_weak(generated.content, book)
        or _misses_book_specifics(generated.content, book)
    ):
        raise RuntimeError("模型输出质量不达标，回退到稳定版本")
    return generated


def generate_book_post(book: Book, day_index: int, target_date: date, settings: Settings) -> GeneratedPost:
    if settings.ai_enabled:
        try:
            return _call_llm(book, day_index, target_date, settings)
        except Exception:
            pass
    return GeneratedPost(
        subject=book.title,
        meta_line=f"{book.author} · {book.category} · 第{day_index}本",
        display_line=_fallback_display_line(book),
        titles=_fallback_titles(book),
        content=_trim_content_to_limit(_normalize_content_spacing(_fallback_content(book))),
        image_prompt=_fallback_prompt(book),
        source="template",
    )
