"""配置加载与校验。"""
import logging
import os
import sys
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# 分类 → TMDB 媒体类型映射
CATEGORY_TYPE = {"电影": "movie", "剧集": "tv", "动漫": "tv"}


@dataclass(frozen=True)
class Config:
    tmdb_api_key: str
    media_root: str
    scan_categories: list[str]
    min_rating: float
    cache_dir: str
    output_dir: str


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError:
        logger.warning("环境变量 %s 不是有效浮点数，使用默认 %s", name, default)
        return default


def load_config() -> Config:
    """加载并校验配置。必填项缺失则 sys.exit(1)。"""
    missing: list[str] = []

    tmdb_api_key = os.getenv("TMDB_API_KEY", "").strip()
    if not tmdb_api_key:
        missing.append("TMDB_API_KEY（TMDB API Key）")

    if missing:
        print("=" * 60, file=sys.stderr)
        print("❌ 配置不完整，无法运行。请补齐以下必填环境变量：", file=sys.stderr)
        for item in missing:
            print(f"  - {item}", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
        sys.exit(1)

    media_root = os.getenv("MEDIA_ROOT", "/media/cloud/影视").strip()
    cats_raw = os.getenv("SCAN_CATEGORIES", "电影,剧集,动漫").strip()
    scan_categories = [c.strip() for c in cats_raw.split(",") if c.strip()]

    # 校验分类是否在映射表里
    for cat in scan_categories:
        if cat not in CATEGORY_TYPE:
            logger.warning("分类「%s」未在 CATEGORY_TYPE 映射，默认按 movie 处理", cat)

    return Config(
        tmdb_api_key=tmdb_api_key,
        media_root=media_root,
        scan_categories=scan_categories,
        min_rating=_get_float("MIN_RATING", 7.0),
        cache_dir=os.getenv("CACHE_DIR", "/data").strip(),
        output_dir=os.getenv("OUTPUT_DIR", "/output").strip(),
    )
