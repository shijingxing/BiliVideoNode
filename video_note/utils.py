"""通用工具：时间格式化、命令执行、文件名处理。"""

from __future__ import annotations

import re
import subprocess
import sys
from shutil import which as _which


def which(name: str) -> bool:
    return _which(name) is not None


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    # 显式用 UTF-8 解码：yt-dlp 的输出是 UTF-8，中文 Windows 默认 locale
    # 是 cp936，不指定会乱码甚至解码失败
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-2000:]
        raise RuntimeError(f"命令执行失败：{' '.join(cmd)}\n{tail}")
    return proc


def fmt_ts(seconds: float, always_hours: bool = False) -> str:
    """把秒数格式化成 mm:ss 或 hh:mm:ss。"""
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if always_hours or h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def ts_for_filename(seconds: float) -> str:
    return fmt_ts(seconds, always_hours=True).replace(":", "-")


def parse_ts_from_filename(stem: str) -> float:
    try:
        h, m, s = (int(x) for x in stem.split("-"))
    except (ValueError, AttributeError):
        return 0.0
    return h * 3600 + m * 60 + s


def safe_filename(name: str, max_len: int = 80) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", name)
    name = re.sub(r"\s+", " ", name).strip(" ._")
    return name[:max_len].strip(" ._") or "untitled"


def fmt_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h} 小时 {m:02d} 分"
    if m:
        return f"{m} 分 {s:02d} 秒"
    return f"{s} 秒"


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)