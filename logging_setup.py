"""日志初始化：stdout + 文件双写。"""
import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logging(level: str, output_dir: str) -> None:
    """配置全局日志。文件日志写到 output_dir/cleanup.log。"""
    log_level = getattr(logging, level.upper(), logging.INFO)
    os.makedirs(output_dir, exist_ok=True)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root = logging.getLogger()
    root.setLevel(log_level)
    root.handlers.clear()

    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    stream.setLevel(log_level)
    root.addHandler(stream)

    try:
        file_handler = RotatingFileHandler(
            os.path.join(output_dir, "cleanup.log"),
            maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8",
        )
        file_handler.setFormatter(fmt)
        file_handler.setLevel(log_level)
        root.addHandler(file_handler)
    except (PermissionError, OSError) as e:
        root.warning("无法写入日志文件: %s，仅使用 stdout", e)
