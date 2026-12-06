"""字幕解析与转写稿读写。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .utils import fmt_ts

_TIMESTAMP = re.compile(r"(\d+):(\d{2}):(\d{2})[.,](\d{3})\s+-->")


def parse_bilibili_json(path: Path) -> list[tuple[float, str]]:
    """解析 B 站 CC / AI 字幕 JSON（形如 {"body": [{"from": .., "content": ..}]}）。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    body = data.get("body", []) if isinstance(data, dict) else data
    segments: list[tuple[float, str]] = []
    for item in body:
        text = str(item.get("content") or "").strip()
        if text:
            segments.append((float(item.get("from", 0.0)), text))
    return segments


def parse_timed_text(text: str) -> list[tuple[float, str]]:
    """解析 VTT / SRT 文本，返回 (起始秒, 文本) 列表。"""
    lines = text.splitlines()
    segments: list[tuple[float, str]] = []
    current: float | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer, current
        content = " ".join(part.strip() for part in buffer if part.strip())
        content = re.sub(r"<[^>]+>", "", content).strip()
        if content and current is not None:
            segments.append((current, content))
        buffer = []

    for idx, line in enumerate(lines):
        stripped = line.strip()
        # 紧挨着时间轴行的非空行是 SRT 序号或 VTT 标识，跳过
        next_is_ts = idx + 1 < len(lines) and _TIMESTAMP.match(lines[idx + 1].strip())
        if next_is_ts:
            continue
        match = _TIMESTAMP.match(stripped)
        if match:
            flush()
            h, m, s, ms = (int(x) for x in match.groups())
            current = h * 3600 + m * 60 + s + ms / 1000
        elif not stripped or stripped == "WEBVTT" or stripped.startswith("NOTE"):
            continue
        else:
            buffer.append(line)
    flush()
    return segments


def parse_subtitle_file(path: Path) -> list[tuple[float, str]]:
    if path.suffix.lower() == ".json":
        return parse_bilibili_json(path)
    return parse_timed_text(path.read_text(encoding="utf-8", errors="replace"))


def merge_segments(
    segments: list[tuple[float, str]],
    max_chars: int = 160,
    max_span: float = 60.0,
) -> list[tuple[float, str]]:
    """把零碎的字幕片段合并成适合阅读、也适合喂给大模型的段落。"""
    merged: list[tuple[float, str]] = []
    current: list[tuple[float, str]] = []
    chars = 0
    for ts, text in segments:
        if current and (chars + len(text) > max_chars or ts - current[0][0] >= max_span):
            merged.append((current[0][0], " ".join(t for _, t in current)))
            current, chars = [], 0
        current.append((ts, text))
        chars += len(text)
    if current:
        merged.append((current[0][0], " ".join(t for _, t in current)))
    return merged


def to_plain_text(segments: list[tuple[float, str]]) -> str:
    return "\n".join(f"[{fmt_ts(ts)}] {text}" for ts, text in segments)


def _srt_ts(seconds: float) -> str:
    ms_total = int(round(seconds * 1000))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path: Path, segments: list[tuple[float, str]]) -> None:
    lines: list[str] = []
    for idx, (start, text) in enumerate(segments):
        end = segments[idx + 1][0] if idx + 1 < len(segments) else start + 3.0
        lines.extend([str(idx + 1), f"{_srt_ts(start)} --> {_srt_ts(end)}", text, ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def save_segments(path: Path, segments: list[tuple[float, str]]) -> None:
    """缓存为 JSON，避免重复转写。"""
    data = [[ts, text] for ts, text in segments]
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def load_segments(path: Path) -> list[tuple[float, str]]:
    return [(float(ts), str(text)) for ts, text in json.loads(path.read_text(encoding="utf-8"))]