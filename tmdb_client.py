"""TMDB API 客户端:查询评分 + 缓存 + 限频。

缓存 5 天,查询间限频 0.3s,429 退避重试一次。
"""
import json
import logging
import os
import time
from dataclasses import dataclass

import requests

logger = logging.getLogger(__name__)

API_BASE = "https://api.themoviedb.org/3"
TIMEOUT = 15
CACHE_TTL_DAYS = 5
RATE_LIMIT_SEC = 0.3


@dataclass
class RatingResult:
    """查询结果。"""
    rating: float | None    # TMDB 评分,查询失败为 None
    tmdb_id: int | None     # 实际查到的 ID
    title: str              # TMDB 返回标题(置信度匹配用)
    from_cache: bool


class TmdbClient:
    """TMDB 评分查询客户端。"""

    def __init__(self, api_key: str, cache_dir: str, cache_ttl_days: int = CACHE_TTL_DAYS):
        self.api_key = api_key
        self.cache_path = os.path.join(cache_dir, "tmdb_cache.json")
        self.cache_ttl = cache_ttl_days * 86400
        self.session = requests.Session()
        self.session.params = {"api_key": api_key, "language": "zh-CN"}
        os.makedirs(cache_dir, exist_ok=True)
        self._cache: dict = self._load_cache()
        self._last_query_ts: float = 0.0

    def _load_cache(self) -> dict:
        """加载缓存文件,损坏则当作空。"""
        try:
            with open(self.cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError) as e:
            logger.warning("缓存加载失败(将重建): %s", e)
            return {}

    def _save_cache(self) -> None:
        """保存缓存到文件。"""
        try:
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, ensure_ascii=False, indent=2)
        except OSError as e:
            logger.warning("缓存写入失败: %s", e)

    def _rate_limit(self) -> None:
        """限频:与上次查询间隔至少 RATE_LIMIT_SEC。"""
        now = time.time()
        elapsed = now - self._last_query_ts
        if elapsed < RATE_LIMIT_SEC:
            time.sleep(RATE_LIMIT_SEC - elapsed)
        self._last_query_ts = time.time()

    def get_rating(self, tmdb_id: int | None, name: str, media_type: str) -> RatingResult:
        """
        查询评分。

        优先缓存;未命中则限频后查询。带 ID 直接查详情;
        无 ID 搜索取首个结果再查详情。
        """
        # 构造缓存 key
        if tmdb_id is not None:
            cache_key = f"id:{tmdb_id}:{media_type}"
        else:
            cache_key = f"name:{name}:{media_type}"

        # 查缓存
        cached = self._cache.get(cache_key)
        if cached and (time.time() - cached.get("ts", 0)) < self.cache_ttl:
            logger.debug("缓存命中: %s", cache_key)
            return RatingResult(
                rating=cached.get("rating"),
                tmdb_id=cached.get("tmdb_id"),
                title=cached.get("title", ""),
                from_cache=True,
            )

        # 缓存未命中,查询
        self._rate_limit()

        if tmdb_id is not None:
            result = self._query_by_id(tmdb_id, media_type)
        else:
            result = self._query_by_search(name, media_type)

        # 写缓存(查询失败不写,下次重试)
        if result.rating is not None:
            self._cache[cache_key] = {
                "rating": result.rating,
                "tmdb_id": result.tmdb_id,
                "title": result.title,
                "ts": time.time(),
            }
            self._save_cache()

        return result

    def _query_by_id(self, tmdb_id: int, media_type: str, _retried: bool = False) -> RatingResult:
        """按 TMDB ID 查详情。429 仅重试一次。"""
        endpoint = f"{API_BASE}/{media_type}/{tmdb_id}"
        try:
            resp = self.session.get(endpoint, timeout=TIMEOUT)
            if resp.status_code == 429:
                if _retried:
                    logger.warning("[TMDB] 按 ID 查询仍被限流(429),放弃 (id=%s)", tmdb_id)
                    return RatingResult(rating=None, tmdb_id=tmdb_id, title="", from_cache=False)
                return self._retry_by_id(tmdb_id, media_type)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError) as e:
            logger.warning("[TMDB] 按 ID 查询失败 (id=%s): %s", tmdb_id, e)
            return RatingResult(rating=None, tmdb_id=tmdb_id, title="", from_cache=False)

        rating = data.get("vote_average")
        title = data.get("title") or data.get("name") or ""
        logger.info("[TMDB] 按 ID 查询: %s → 评分 %.1f", tmdb_id, rating or 0)
        return RatingResult(
            rating=float(rating) if rating is not None else None,
            tmdb_id=tmdb_id,
            title=title,
            from_cache=False,
        )

    def _retry_by_id(self, tmdb_id: int, media_type: str) -> RatingResult:
        """429 退避 2s 后重试一次(_retried=True 防止再次递归)。"""
        logger.warning("[TMDB] 触发限流(429),2s 后重试")
        time.sleep(2)
        return self._query_by_id(tmdb_id, media_type, _retried=True)

    def _query_by_search(self, name: str, media_type: str, _retried: bool = False) -> RatingResult:
        """按片名搜索,取首个结果再查详情。429 仅重试一次。"""
        if not name:
            return RatingResult(rating=None, tmdb_id=None, title="", from_cache=False)

        endpoint = f"{API_BASE}/search/{media_type}"
        try:
            resp = self.session.get(endpoint, params={"query": name}, timeout=TIMEOUT)
            if resp.status_code == 429:
                if _retried:
                    logger.warning("[TMDB] 搜索仍被限流(429),放弃 (query=%s)", name)
                    return RatingResult(rating=None, tmdb_id=None, title="", from_cache=False)
                return self._retry_search(name, media_type)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError) as e:
            logger.warning("[TMDB] 搜索失败 (query=%s): %s", name, e)
            return RatingResult(rating=None, tmdb_id=None, title="", from_cache=False)

        results = data.get("results", [])
        if not results:
            logger.info("[TMDB] 搜索无结果: %s", name)
            return RatingResult(rating=None, tmdb_id=None, title="", from_cache=False)

        best = results[0]
        best_id = best.get("id")
        best_title = best.get("title") or best.get("name") or ""
        logger.info("[TMDB] 搜索「%s」→ 最佳匹配 id=%s title=%s", name, best_id, best_title)

        # 用查到的 ID 查详情评分。
        # _query_by_id 自身不限频(限频只在 get_rating 调用一次),因此
        # 「搜索 + 详情」整体仅产生一次 0.3s 限频,符合 TMDB 速率限制要求。
        return self._query_by_id(int(best_id), media_type)

    def _retry_search(self, name: str, media_type: str) -> RatingResult:
        """搜索 429 退避 2s 后重试一次(_retried=True 防止再次递归)。"""
        logger.warning("[TMDB] 搜索触发限流(429),2s 后重试")
        time.sleep(2)
        return self._query_by_search(name, media_type, _retried=True)
