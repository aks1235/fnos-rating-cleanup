"""评分查询协调与置信度分级。

带 TMDB ID → high;无 ID 片名匹配明确 → medium;模糊 → low。
"""
import logging
import re
from difflib import SequenceMatcher
from dataclasses import dataclass

from scanner import MediaItem
from tmdb_client import RatingResult, TmdbClient

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 0.7


@dataclass
class RatedItem:
    """带评分和置信度的影片项。"""
    item: MediaItem
    rating: float | None
    confidence: str        # high/medium/low
    tmdb_title: str


def _normalize(s: str) -> str:
    """归一化字符串用于匹配:去空格/标点/转小写。"""
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r"[\s\W_]+", "", s)   # 去所有非字母数字字符
    return s


def _match_confidence(query_name: str, tmdb_title: str) -> str:
    """无 ID 时的置信度匹配。"""
    q = _normalize(query_name)
    t = _normalize(tmdb_title)
    if not t:
        return "low"
    if q and (q in t or t in q):
        return "medium"
    if q and SequenceMatcher(None, q, t).ratio() > SIMILARITY_THRESHOLD:
        return "medium"
    return "low"


def rate_item(item: MediaItem, client: TmdbClient) -> RatedItem:
    """查评分并分级置信度。"""
    result: RatingResult = client.get_rating(item.tmdb_id, item.clean_name, item.media_type)

    if result.rating is None:
        # 查询失败
        confidence = "low"
    elif item.tmdb_id is not None:
        # 带 ID 直接查,零误差
        confidence = "high"
    else:
        # 无 ID,按标题匹配度分级
        confidence = _match_confidence(item.clean_name, result.title)

    return RatedItem(
        item=item,
        rating=result.rating,
        confidence=confidence,
        tmdb_title=result.title,
    )


def rate_all(items: list[MediaItem], client: TmdbClient) -> list[RatedItem]:
    """批量查询评分。"""
    rated: list[RatedItem] = []
    total = len(items)
    for i, item in enumerate(items, 1):
        logger.info("[%d/%d] 评分查询: %s", i, total, item.dir_name)
        rated.append(rate_item(item, client))
    return rated
