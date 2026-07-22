"""本地媒体目录扫描与片名/TMDB ID 解析。

纯文件系统操作,不调用网盘 API。
遍历 MEDIA_ROOT 下各分类目录的影片子目录,提取 TMDB ID 和清理后片名。
"""
import logging
import os
import re
from dataclasses import dataclass

from config import Config, CATEGORY_TYPE

logger = logging.getLogger(__name__)

# 视频扩展名(判断 is_tv)
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".rmvb", ".wmv", ".ts", ".m2ts", ".flv", ".mpeg", ".mpg"}

# TMDB ID 提取:兼容 {tmdb=123} {tmdb-123} {tmdbid=123} {tmdbId=123}
TMDB_ID_RE = re.compile(r"\{tmdb(?:id)?[=-](\d+)\}", re.IGNORECASE)

# 忽略目录
IGNORE_DIRS = {"sample", "samples", "extras", "@eaDir", ".@__thumb"}


@dataclass
class MediaItem:
    """一个影片目录。"""
    dir_name: str           # 原始目录名
    path: str               # 完整路径
    category: str           # 电影/剧集/动漫
    media_type: str         # movie/tv
    tmdb_id: int | None     # 从 {tmdb=xxx} 提取,无则 None
    clean_name: str         # 清理后片名(供搜索)
    is_tv: bool             # 多视频=True


def clean_search_name(name: str) -> str:
    """清理目录名为搜索关键词:去年份/分辨率/格式标记/TMDB ID。

    与 subtitle-bot 的 clean_search_name 保持一致逻辑。
    """
    if not name:
        return ""
    s = name
    # 去 TMDB ID 标记 {tmdb=xxx}
    s = TMDB_ID_RE.sub(" ", s)
    # 去其他花括号/方括号标记
    s = re.sub(r"\s*[{\[][^}\]]*[}\]]\s*", " ", s)
    # 去年份 (2010)
    s = re.sub(r"\s*\(\d{4}\)\s*", " ", s)
    # 去分辨率
    s = re.sub(r"\s*\d{3,4}[piPI]\s*", " ", s)
    # 去格式标记
    s = re.sub(
        r"\s*(BluRay|WEB-DL|BRRip|HDRip|REMUX|DVDRip|BDRip|x264|x265|H\.?264|H\.?265|DDP|AC3|DTS|FLAC|10bit|HDR|DV|ATMOS|原盘|国英双音|双语|4K|8K|HD)\s*",
        " ", s, flags=re.IGNORECASE,
    )
    s = re.sub(r"\s*[._]\s*", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _extract_tmdb_id(dir_name: str) -> int | None:
    """从目录名提取 TMDB ID。"""
    m = TMDB_ID_RE.search(dir_name)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def _is_tv(path: str) -> bool:
    """判断是否剧集:目录内含多个视频文件。"""
    try:
        video_count = sum(
            1 for fn in os.listdir(path)
            if os.path.splitext(fn)[1].lower() in VIDEO_EXTS
            and not fn.startswith(".")
        )
        return video_count > 1
    except OSError:
        return False


def scan_all(config: Config) -> list[MediaItem]:
    """扫描 MEDIA_ROOT 下各分类目录的影片子目录。"""
    if not os.path.isdir(config.media_root):
        logger.error("媒体根路径不存在: %s", config.media_root)
        return []

    items: list[MediaItem] = []

    for category in config.scan_categories:
        media_type = CATEGORY_TYPE.get(category, "movie")
        cat_path = os.path.join(config.media_root, category)
        if not os.path.isdir(cat_path):
            logger.warning("分类目录不存在,跳过: %s", cat_path)
            continue

        for entry in sorted(os.listdir(cat_path)):
            if entry in IGNORE_DIRS or entry.startswith("."):
                continue
            entry_path = os.path.join(cat_path, entry)
            if not os.path.isdir(entry_path):
                continue

            tmdb_id = _extract_tmdb_id(entry)
            clean_name = clean_search_name(entry)
            is_tv = _is_tv(entry_path)
            # is_tv 优先:电影目录若含多视频(实际是剧集),按 tv 查
            final_media_type = "tv" if is_tv else media_type

            items.append(MediaItem(
                dir_name=entry,
                path=entry_path,
                category=category,
                media_type=final_media_type,
                tmdb_id=tmdb_id,
                clean_name=clean_name,
                is_tv=is_tv,
            ))

    logger.info("扫描 %s 完成,共 %d 个影片目录", config.media_root, len(items))
    return items
