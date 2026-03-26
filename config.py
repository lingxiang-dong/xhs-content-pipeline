from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_env_file(project_root: Path) -> None:
    env_path = project_root / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        item = line.strip()
        if not item or item.startswith("#") or "=" not in item:
            continue
        key, value = item.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    project_root: Path
    output_dir: Path
    browser_user_data_dir: Path
    xhs_url: str
    xhs_creator_home_url: str
    xhs_creator_login_url: str
    xhs_creator_publish_url: str
    max_notes: int
    scroll_rounds: int
    topic_limit: int
    headless: bool
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    request_timeout: int
    image_width: int
    image_height: int
    page_padding: int
    title_font_size: int
    body_font_size: int
    footer_font_size: int

    @classmethod
    def from_env(cls) -> "Settings":
        project_root = Path(__file__).resolve().parent
        _load_env_file(project_root)
        return cls(
            project_root=project_root,
            output_dir=project_root / "output",
            browser_user_data_dir=project_root / ".browser",
            xhs_url=os.getenv("XHS_URL", "https://www.xiaohongshu.com/explore"),
            xhs_creator_home_url=os.getenv("XHS_CREATOR_HOME_URL", "https://creator.xiaohongshu.com"),
            xhs_creator_login_url=os.getenv("XHS_CREATOR_LOGIN_URL", "https://creator.xiaohongshu.com/login"),
            xhs_creator_publish_url=os.getenv("XHS_CREATOR_PUBLISH_URL", "https://creator.xiaohongshu.com/publish/publish"),
            max_notes=int(os.getenv("MAX_NOTES", "60")),
            scroll_rounds=int(os.getenv("SCROLL_ROUNDS", "8")),
            topic_limit=int(os.getenv("TOPIC_LIMIT", "5")),
            headless=_read_bool("HEADLESS", False),
            llm_base_url=os.getenv("LLM_BASE_URL", "").rstrip("/"),
            llm_api_key=os.getenv("LLM_API_KEY", ""),
            llm_model=os.getenv("LLM_MODEL", "openrouter/free"),
            request_timeout=int(os.getenv("REQUEST_TIMEOUT", "60")),
            image_width=int(os.getenv("IMAGE_WIDTH", "1080")),
            image_height=int(os.getenv("IMAGE_HEIGHT", "1440")),
            page_padding=int(os.getenv("PAGE_PADDING", "72")),
            title_font_size=int(os.getenv("TITLE_FONT_SIZE", "54")),
            body_font_size=int(os.getenv("BODY_FONT_SIZE", "34")),
            footer_font_size=int(os.getenv("FOOTER_FONT_SIZE", "24")),
        )

    @property
    def ai_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key and self.llm_model)
