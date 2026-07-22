"""清单生成:两栏纯文本。

确认删除 = confidence in (high, medium) and rating < min_rating
待人工确认 = confidence == low(含查询失败和模糊)
"""
import logging
import os
from dataclasses import dataclass

from rater import RatedItem

logger = logging.getLogger(__name__)

CONFIRM_SECTION = "确认删除"
REVIEW_SECTION = "待人工确认"


@dataclass
class ListSummary:
    """清单汇总。"""
    confirm_count: int
    review_count: int
    total_count: int


def write_list(rated_items: list[RatedItem], min_rating: float, output_path: str) -> ListSummary:
    """生成两栏清单文件。"""
    confirm: list[RatedItem] = []
    review: list[RatedItem] = []

    for r in rated_items:
        # 待确认:置信度低(查询失败或模糊)不计入自动删除
        if r.confidence == "low":
            review.append(r)
        # 确认删除:置信度高/中且评分低于阈值
        elif r.rating is not None and r.rating < min_rating:
            confirm.append(r)
        # 高分或评分未知(非 low)的既不删也不待确认,跳过
        else:
            # 评分未知但非 low 的(理论上少见)归待确认
            if r.rating is None:
                review.append(r)

    lines: list[str] = []
    lines.append(f"===== {CONFIRM_SECTION} (共 {len(confirm)} 部,评分 < {min_rating}) =====")
    lines.append("格式: 评分 | 置信度 | 片名 | 路径")
    lines.append("")
    if confirm:
        for r in confirm:
            rating_str = f"{r.rating:.1f}" if r.rating is not None else "-"
            lines.append(f"{rating_str} | {r.confidence} | {r.item.dir_name} | {r.item.path}")
    else:
        lines.append("(无)")
    lines.append("")
    lines.append("")
    lines.append(f"===== {REVIEW_SECTION} (共 {len(review)} 部,识别不确定,需人工判断) =====")
    lines.append("格式: 评分 | 置信度 | 片名 | 路径 | 备注")
    lines.append("")
    if review:
        for r in review:
            rating_str = f"{r.rating:.1f}" if r.rating is not None else "-"
            note = _review_note(r)
            lines.append(f"{rating_str} | {r.confidence} | {r.item.dir_name} | {r.item.path} | {note}")
    else:
        lines.append("(无)")
    lines.append("")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    summary = ListSummary(
        confirm_count=len(confirm),
        review_count=len(review),
        total_count=len(rated_items),
    )
    logger.info(
        "清单已生成: 确认删除 %d 部, 待确认 %d 部, 总计 %d 部 → %s",
        summary.confirm_count, summary.review_count, summary.total_count, output_path,
    )
    return summary


def _review_note(r: RatedItem) -> str:
    """待确认项备注。"""
    if r.rating is None:
        return "TMDB 查询失败/无结果"
    if r.confidence == "low":
        return f"匹配模糊(搜索到:{r.tmdb_title or '未知'})"
    return ""


def read_confirm_paths(list_path: str) -> list[str]:
    """从清单文件读取「确认删除」栏的路径列表(供 execute 用)。

    路径本身含「|」时会破坏 split,因此按最多 4 段切,保留路径尾部原样:
    评分 | 置信度 | 片名 | 路径(路径可能含管道符)。
    """
    if not os.path.exists(list_path):
        return []

    paths: list[str] = []
    in_confirm = False
    with open(list_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("===== "):
                in_confirm = CONFIRM_SECTION in line
                continue
            if not in_confirm:
                continue
            if line.startswith("格式:"):
                continue
            if line.strip() == "(无)":
                continue
            # 评分 | 置信度 | 片名 | 路径 —— 路径可能含「|」,按最多 4 段切
            parts = line.split("|", 3)
            if len(parts) < 4:
                continue
            path = parts[3].strip()
            if path:
                paths.append(path)
    return paths
