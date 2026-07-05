from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ROOT_ENV = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), ".env"),
        extra="ignore",
    )

    youtube_ytdlp_enabled: bool = True
    youtube_transcript_languages: str = ""
    youtube_auto_export_cookies: bool = True
    youtube_ytdlp_cookies_browser: str = ""
    youtube_ytdlp_cookies_file: str = ""
    youtube_ytdlp_js_runtime: str = "node"
    youtube_ytdlp_timeout_sec: float = 90.0
    youtube_ytdlp_download_dir: str = "data/ytdlp-downloads"

    bilibili_ytdlp_enabled: bool = True
    bilibili_subtitle_languages: str = "ai-zh,zh-Hans,zh"
    bilibili_auto_export_cookies: bool = True
    bilibili_ytdlp_cookies_browser: str = ""
    bilibili_ytdlp_cookies_file: str = ""
    bilibili_ytdlp_timeout_sec: float = 120.0
    bilibili_ytdlp_download_dir: str = "data/ytdlp-downloads"


settings = Settings()
