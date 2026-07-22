"""TMDB 评分清理工具 CLI 入口。

用法:
    cleanup.py --scan                # 扫描+生成清单(dry-run)
    cleanup.py --execute             # 按清单删除(需 input yes 确认)
    cleanup.py --execute --confirm   # 按清单删除(跳过交互,用于脚本)
"""
import argparse
import logging
import os
import sys

from config import load_config
from logging_setup import setup_logging
from scanner import scan_all
from tmdb_client import TmdbClient
from rater import rate_all
from list_writer import write_list, CONFIRM_SECTION, REVIEW_SECTION
from deleter import execute_cleanup

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog="cleanup.py",
        description="按 TMDB 评分批量清理低分影视资源(scan → 审清单 → execute)",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scan", action="store_true", help="扫描并生成清单,不删除(dry-run)")
    mode.add_argument("--execute", action="store_true", help="按已有清单执行删除")
    parser.add_argument("--confirm", action="store_true",
                        help="配合 --execute:跳过 inputyes 交互(慎用)")
    parser.add_argument("--log-level", default="INFO",
                        help="日志级别(DEBUG/INFO/WARNING/ERROR),默认 INFO")
    return parser


def _print_summary(summary) -> None:
    """打印清单汇总。"""
    print("=" * 60)
    print(f"扫描总数: {summary.total_count} 部")
    print(f"  「{CONFIRM_SECTION}」: {summary.confirm_count} 部")
    print(f"  「{REVIEW_SECTION}」: {summary.review_count} 部")
    print("=" * 60)


def run_scan(config) -> int:
    """执行扫描流程,返回退出码。"""
    items = scan_all(config)
    if not items:
        print("未扫描到任何影片目录,请检查 MEDIA_ROOT 与 SCAN_CATEGORIES。")
        return 1

    client = TmdbClient(
        api_key=config.tmdb_api_key,
        cache_dir=config.cache_dir,
    )
    rated = rate_all(items, client)

    output_path = os.path.join(config.output_dir, "cleanup_list.txt")
    summary = write_list(rated, config.min_rating, output_path)

    _print_summary(summary)
    print(f"清单已写入: {output_path}")
    print("审清单后,运行: cleanup.py --execute --confirm  执行删除")
    return 0


def run_execute(config, confirm: bool) -> int:
    """执行删除流程,返回退出码。"""
    list_path = os.path.join(config.output_dir, "cleanup_list.txt")
    if not os.path.exists(list_path):
        print(f"清单不存在: {list_path}", file=sys.stderr)
        print("请先运行: cleanup.py --scan", file=sys.stderr)
        return 1

    deleted, skipped = execute_cleanup(list_path, confirm=confirm)
    print("=" * 60)
    print(f"删除完成: 成功 {deleted} 个, 跳过 {skipped} 个")
    print("删除日志见: ", os.path.join(config.output_dir, "cleanup.log"))
    print("=" * 60)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # 配置加载(缺 TMDB_API_KEY 等会在此清晰报错退出)
    config = load_config()

    setup_logging(args.log_level, config.output_dir)
    logger.info("启动模式: scan=%s execute=%s confirm=%s",
                args.scan, args.execute, args.confirm)

    try:
        if args.scan:
            return run_scan(config)
        if args.execute:
            return run_execute(config, args.confirm)
    except KeyboardInterrupt:
        print("\n用户中断", file=sys.stderr)
        return 130
    except Exception as e:  # noqa: BLE001
        # 兜底:不打裸 traceback,给清晰报错
        logger.error("运行失败: %s", e, exc_info=True)
        print(f"运行失败: {e}", file=sys.stderr)
        return 1

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
