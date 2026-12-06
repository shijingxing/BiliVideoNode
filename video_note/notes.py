"""组装最终 Markdown 笔记文件。"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from .downloader import VideoMeta
from .utils import fmt_ts

_FENCE_RE = re.compile(r"(```.*?```|~~~.*?~~~)", re.S)
_BLOCK_MATH_RE = re.compile(r"\\\[(.*?)\\\]", re.S)
_INLINE_MATH_RE = re.compile(r"\\\((.*?)\\\)", re.S)
_SLIDE_LINK_RE = re.compile(r"(!\[[^\]]*\]\()slides/([^)]+)(\))")


def fix_slide_links(text: str, note_dir: Path) -> str:
    """修正模型写错的幻灯片文件名（常见错误：把 00-15-20.jpg 写成 00-15:20.jpg）。"""
    slides_dir = note_dir / "slides"
    if not slides_dir.is_dir():
        return text

    def repl(match: re.Match[str]) -> str:
        name = match.group(2)
        if (slides_dir / name).is_file():
            return match.group(0)
        fixed = name.replace(":", "-")
        if (slides_dir / fixed).is_file():
            return f"{match.group(1)}slides/{fixed}{match.group(3)}"
        return match.group(0)

    return _SLIDE_LINK_RE.sub(repl, text)


def normalize_math(text: str) -> str:
    """把 LaTeX 风格定界符 \\(...\\) / \\[...\\] 转成通用性更好的 $...$ / $$...$$。

    GitHub、VS Code、Typora 等多数 Markdown 渲染器只认 $ 定界符，
    模型偶尔会输出 \\( \\) / \\[ \\]，这里统一兜底；代码块内不转换。
    """
    parts = _FENCE_RE.split(text)
    for idx in range(0, len(parts), 2):  # 偶数下标是代码块之外的正文
        part = _BLOCK_MATH_RE.sub(lambda m: f"\n$$\n{m.group(1).strip()}\n$$\n", parts[idx])
        parts[idx] = _INLINE_MATH_RE.sub(lambda m: f"${m.group(1).strip()}$", part)
    return "".join(parts)


def write_note(note_path: Path, meta: VideoMeta, body: str, slide_count: int) -> None:
    title = json.dumps(meta.title, ensure_ascii=False)  # 生成 YAML 安全的引号字符串
    url = json.dumps(meta.url, ensure_ascii=False)
    front_matter = (
        "---\n"
        f"title: {title}\n"
        f"source: {url}\n"
        f'video_id: "{meta.video_id}"\n'
        f'duration: "{fmt_ts(meta.duration, always_hours=True)}"\n'
        f"created: {date.today().isoformat()}\n"
        f"slides: {slide_count}\n"
        "tags:\n"
        "  - B站\n"
        "  - 视频笔记\n"
        "---\n\n"
    )
    text = fix_slide_links(normalize_math(body), note_path.parent).strip()
    if not text.startswith("# "):
        text = f"# {meta.title}\n\n{text}"
    footer = (
        "\n\n---\n\n"
        "> 由 BiliVideoNode 根据视频转写稿自动整理，可能存在错漏；"
        f"完整转写见 [transcript.txt](transcript.txt)，原始视频见 [来源]({meta.url})。\n"
    )
    note_path.write_text(front_matter + text + footer, encoding="utf-8")