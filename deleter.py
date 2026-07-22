"""按清单执行删除:shutil.rmtree + 删除日志。

只删「确认删除」栏的整目录。权限失败跳过 + WARNING 不中断。
仅靠本地文件系统,不调用网盘 API;误删兜底依赖网盘回收站。

删除记录统一写入 logging_setup 建立的 cleanup.log(经本模块 logger),
不再额外维护独立明文日志文件。
"""
import logging
import os
import shutil

from list_writer import read_confirm_paths

logger = logging.getLogger(__name__)


def execute_cleanup(list_path: str, confirm: bool) -> tuple[int, int]:
    """
    按清单删除「确认删除」栏的整目录。

    Args:
        list_path: 清单文件路径
        confirm: True 表示已在 CLI 层过 yes 确认,跳过交互;
                 False 时此处再 input 一次二次确认

    Returns:
        (deleted_count, skipped_count)
    """
    if not os.path.exists(list_path):
        logger.error("清单文件不存在: %s,请先运行 --scan", list_path)
        return 0, 0

    paths = read_confirm_paths(list_path)
    if not paths:
        logger.info("清单「确认删除」栏为空,无需删除")
        return 0, 0

    # 打印待删清单
    print("=" * 60)
    print(f"待删除目录共 {len(paths)} 个:")
    for i, p in enumerate(paths, 1):
        print(f"  {i}. {p}")
    print("=" * 60)

    # 未带 --confirm 时,这里二次交互确认
    if not confirm:
        answer = input("输入 yes 确认删除(其他取消): ").strip().lower()
        if answer != "yes":
            logger.info("用户取消删除")
            return 0, 0

    deleted = 0
    skipped = 0
    for path in paths:
        if _rmtree_with_log(path):
            deleted += 1
        else:
            skipped += 1

    logger.info("删除完成: 成功 %d, 跳过 %d", deleted, skipped)
    return deleted, skipped


def _rmtree_with_log(path: str) -> bool:
    """删除单个目录并记日志(写入 cleanup.log)。失败返回 False。"""
    if not os.path.exists(path):
        logger.warning("[SKIP] 路径不存在: %s", path)
        return False

    try:
        shutil.rmtree(path)
    except (PermissionError, OSError) as e:
        # 只读挂载或权限不足,跳过不中断
        logger.warning("[SKIP] 删除失败(检查挂载 rw 与权限): %s → %s", path, e)
        return False

    logger.info("[DELETE] 已删除: %s", path)
    return True
