from __future__ import annotations

import hashlib
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import Settings
from writer import GeneratedPost


FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _wrap_text(text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    dummy = Image.new("RGB", (10, 10))
    draw = ImageDraw.Draw(dummy)
    lines: list[str] = []
    for paragraph in text.splitlines():
        clean = paragraph.strip()
        if not clean:
            lines.append("")
            continue
        current = ""
        for char in clean:
            candidate = f"{current}{char}"
            if draw.textlength(candidate, font=font) <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = char
        if current:
            lines.append(current)
    return lines


def _balanced_paginate(lines: list[str], max_lines_per_page: int) -> list[list[str]]:
    filtered = lines or [""]
    total_lines = len(filtered)
    page_count = max(1, (total_lines + max_lines_per_page - 1) // max_lines_per_page)
    base = total_lines // page_count
    remainder = total_lines % page_count

    pages: list[list[str]] = []
    start = 0
    for index in range(page_count):
        size = base + (1 if index < remainder else 0)
        end = start + size
        pages.append(filtered[start:end])
        start = end
    return pages


def _oil_paint_background(size: tuple[int, int], seed_text: str) -> Image.Image:
    seed = int(hashlib.md5(seed_text.encode("utf-8")).hexdigest(), 16)
    rng = random.Random(seed)
    image = Image.new("RGB", size, "#E8DDD0")
    draw = ImageDraw.Draw(image, "RGBA")

    palette = [
        (230, 216, 201, 255),
        (214, 190, 168, 180),
        (194, 167, 146, 150),
        (161, 140, 124, 100),
        (242, 234, 224, 150),
    ]

    for _ in range(240):
        color = rng.choice(palette)
        x1 = rng.randint(-120, size[0] - 80)
        y1 = rng.randint(-120, size[1] - 80)
        width = rng.randint(80, 260)
        height = rng.randint(30, 140)
        draw.ellipse((x1, y1, x1 + width, y1 + height), fill=color)

    for _ in range(120):
        color = rng.choice(palette[:-1])
        x = rng.randint(0, size[0])
        y = rng.randint(0, size[1])
        length = rng.randint(120, 320)
        thickness = rng.randint(8, 18)
        draw.rounded_rectangle(
            (x, y, min(size[0], x + length), min(size[1], y + thickness)),
            radius=8,
            fill=(color[0], color[1], color[2], 60),
        )

    return image.filter(ImageFilter.GaussianBlur(radius=8))


def _photo_background(path: Path, size: tuple[int, int]) -> Image.Image:
    image = Image.open(path).convert("RGB")
    src_w, src_h = image.size
    dst_w, dst_h = size
    src_ratio = src_w / src_h
    dst_ratio = dst_w / dst_h
    if src_ratio > dst_ratio:
        new_h = src_h
        new_w = int(src_h * dst_ratio)
        left = (src_w - new_w) // 2
        box = (left, 0, left + new_w, src_h)
    else:
        new_w = src_w
        new_h = int(src_w / dst_ratio)
        top = (src_h - new_h) // 2
        box = (0, top, src_w, top + new_h)
    return image.crop(box).resize(size).filter(ImageFilter.GaussianBlur(radius=1.5))


def render_post(
    post: GeneratedPost,
    settings: Settings,
    background_image: Path | None = None,
    output_subdir: str | None = None,
) -> list[Path]:
    output_dir = settings.output_dir / output_subdir / post.subject if output_subdir else settings.output_dir / post.subject
    output_dir.mkdir(parents=True, exist_ok=True)
    for existing in output_dir.glob("*.png"):
        existing.unlink()

    title_font = _load_font(56)
    meta_font = _load_font(24)
    subtitle_font = _load_font(30)
    body_font = _load_font(settings.body_font_size)
    footer_font = _load_font(settings.footer_font_size)

    content_width = settings.image_width - settings.page_padding * 2
    body_lines = _wrap_text(post.content, body_font, content_width)
    line_height = int(settings.body_font_size * 1.65)
    usable_height = settings.image_height - 430
    max_lines_per_page = max(8, usable_height // line_height)
    pages = _balanced_paginate(body_lines, max_lines_per_page)

    file_paths: list[Path] = []
    total_pages = len(pages)
    for index, page_lines in enumerate(pages, start=1):
        background = _oil_paint_background(
            (settings.image_width, settings.image_height),
            f"{post.subject}-{index}",
        ) if background_image is None else _photo_background(background_image, (settings.image_width, settings.image_height))
        overlay = Image.new("RGBA", (settings.image_width, settings.image_height), (255, 255, 255, 0))
        draw = ImageDraw.Draw(overlay)

        draw.rounded_rectangle(
            (42, 42, settings.image_width - 42, settings.image_height - 42),
            radius=40,
            fill=(255, 251, 244, 228),
            outline=(233, 223, 210, 255),
            width=3,
        )
        draw.rounded_rectangle(
            (72, 72, settings.image_width - 72, 220),
            radius=28,
            fill=(244, 231, 217, 220),
        )

        title_width = draw.textlength(post.subject, font=title_font)
        title_x = max(settings.page_padding, int((settings.image_width - title_width) / 2))
        draw.text((title_x, 102), post.subject, font=title_font, fill="#3B2F2A")

        meta_width = draw.textlength(post.meta_line, font=meta_font)
        meta_x = max(settings.page_padding, int((settings.image_width - meta_width) / 2))
        draw.text((meta_x, 176), post.meta_line, font=meta_font, fill="#75675D")

        subtitle_lines = _wrap_text(post.display_line, subtitle_font, content_width)[:2]
        subtitle_y = 252 if len(subtitle_lines) == 1 else 230
        subtitle_gap = 46
        for subtitle_line in subtitle_lines:
            subtitle_width = draw.textlength(subtitle_line, font=subtitle_font)
            subtitle_x = max(settings.page_padding, int((settings.image_width - subtitle_width) / 2))
            draw.text((subtitle_x, subtitle_y), subtitle_line, font=subtitle_font, fill="#6D5A4D")
            subtitle_y += subtitle_gap

        draw.line(
            (settings.page_padding, 352, settings.image_width - settings.page_padding, 352),
            fill="#DED1C4",
            width=2,
        )

        y = 390
        for line in page_lines:
            if line:
                draw.text((settings.page_padding, y), line, font=body_font, fill="#2F2926")
            y += line_height

        footer = f"{index}/{total_pages}  ·  每日读书推荐"
        footer_width = draw.textlength(footer, font=footer_font)
        draw.text(
            (settings.image_width - settings.page_padding - footer_width, settings.image_height - 82),
            footer,
            font=footer_font,
            fill="#837469",
        )

        image = Image.alpha_composite(background.convert("RGBA"), overlay).convert("RGB")
        file_path = output_dir / f"{index:02d}.png"
        image.save(file_path)
        file_paths.append(file_path)

    return file_paths
