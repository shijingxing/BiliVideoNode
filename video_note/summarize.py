"""调用大模型：短材料单次总结，长材料 map-reduce。"""

from __future__ import annotations

import os
from pathlib import Path

from openai import OpenAI, OpenAIError

from .downloader import VideoMeta
from .prompts import FINAL_PROMPT, MAP_PROMPT
from .subtitle import to_plain_text
from .utils import fmt_ts, log


def _env_int(name: str, default: int) -> int:
    """读取正整数环境变量，填错时给出可读报错而不是 Python 堆栈。"""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise RuntimeError(f"环境变量 {name} 必须是整数，当前值：{raw!r}") from None
    if value <= 0:
        raise RuntimeError(f"环境变量 {name} 必须大于 0，当前值：{value}")
    return value


def _build_client() -> tuple[OpenAI, str, int]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("未配置 OPENAI_API_KEY：请复制 .env.example 为 .env 并填写")
    base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
    model = os.getenv("VIDEONOTE_MODEL", "deepseek-chat").strip()
    max_tokens = _env_int("VIDEONOTE_MAX_TOKENS", 8192)
    return OpenAI(api_key=api_key, base_url=base_url), model, max_tokens


_MAX_CONTINUES = 3
_CONTINUE_PROMPT = (
    "你上一条回复因长度限制被截断。请紧接着最后一句继续输出剩余内容，"
    "不要重复已经输出的部分，也不要添加任何解释。"
)


def _chat(client: OpenAI, model: str, prompt: str, max_tokens: int) -> str:
    messages: list[dict[str, str]] = [{"role": "user", "content": prompt}]
    parts: list[str] = []
    for attempt in range(_MAX_CONTINUES + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.3,
                max_tokens=max_tokens,
            )
        except OpenAIError as exc:
            raise RuntimeError(f"调用大模型失败：{exc}") from exc
        choice = response.choices[0]
        parts.append(choice.message.content or "")
        if choice.finish_reason != "length":
            break
        if attempt == _MAX_CONTINUES:
            raise RuntimeError(
                f"大模型输出连续 {_MAX_CONTINUES + 1} 次达到上限仍未结束，"
                "请调大 VIDEONOTE_MAX_TOKENS、更换模型或调小 VIDEONOTE_CHUNK_CHARS"
            )
        log("  ! 大模型输出达到上限，自动续写…")
        messages = [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": "".join(parts)},
            {"role": "user", "content": _CONTINUE_PROMPT},
        ]
    content = "".join(parts).strip()
    if not content:
        raise RuntimeError("大模型返回了空内容，请重试或更换模型")
    return content


def chunk_segments(
    segments: list[tuple[float, str]], chunk_chars: int
) -> list[list[tuple[float, str]]]:
    chunks: list[list[tuple[float, str]]] = []
    current: list[tuple[float, str]] = []
    size = 0
    for ts, text in segments:
        current.append((ts, text))
        size += len(text)
        if size >= chunk_chars:
            chunks.append(current)
            current, size = [], 0
    if current:
        if chunks and size < chunk_chars * 0.3:
            chunks[-1].extend(current)
        else:
            chunks.append(current)
    return chunks


def _slides_hint(slide_list: list[tuple[float, Path]]) -> str:
    if not slide_list:
        return "（本次没有附幻灯片图片。）"
    lines = [
        "本次笔记附带了从视频截取的幻灯片图片。正文中如需插图，只能使用下面列出的文件名，"
        "格式为 `![](slides/文件名)`：",
    ]
    for ts, path in slide_list:
        lines.append(f"- {path.name}（{fmt_ts(ts)}）")
    return "\n".join(lines)


def summarize(
    segments: list[tuple[float, str]],
    meta: VideoMeta,
    note_dir: Path,
    slide_list: list[tuple[float, Path]],
    force: bool = False,
) -> str:
    client, model, max_tokens = _build_client()
    total_chars = sum(len(text) for _, text in segments)
    chunk_chars = _env_int("VIDEONOTE_CHUNK_CHARS", 15000)

    common = {
        "title": meta.title,
        "duration": fmt_ts(meta.duration, always_hours=True),
        "url": meta.url,
    }
    slides_hint = _slides_hint(slide_list)

    if total_chars <= chunk_chars * 2:
        log(f"  → 转写稿约 {total_chars} 字，单次总结")
        material = "课程转写稿（带时间戳，由语音识别生成）：\n" + to_plain_text(segments)
        return _chat(
            client,
            model,
            FINAL_PROMPT.format(slides_hint=slides_hint, material=material, **common),
            max_tokens,
        )

    chunks = chunk_segments(segments, chunk_chars)
    log(f"  → 转写稿约 {total_chars} 字，分 {len(chunks)} 段 map-reduce")
    workdir = note_dir / "work"
    workdir.mkdir(parents=True, exist_ok=True)

    parts: list[str] = []
    for idx, chunk in enumerate(chunks, 1):
        cache = workdir / f"chunk_{idx:02d}.md"
        if cache.exists() and not force:
            log(f"    · 第 {idx}/{len(chunks)} 段：使用缓存")
            parts.append(cache.read_text(encoding="utf-8"))
            continue
        log(f"    · 第 {idx}/{len(chunks)} 段：调用 {model} …")
        prompt = MAP_PROMPT.format(
            idx=idx,
            total=len(chunks),
            start=fmt_ts(chunk[0][0]),
            end=fmt_ts(chunk[-1][0]),
            title=meta.title,
            transcript=to_plain_text(chunk),
        )
        text = _chat(client, model, prompt, max_tokens)
        cache.write_text(text, encoding="utf-8")
        parts.append(text)

    material = "以下为各分段笔记：\n\n" + "\n\n---\n\n".join(parts)
    log("  → 合并分段笔记，生成最终笔记")
    return _chat(
        client,
        model,
        FINAL_PROMPT.format(slides_hint=slides_hint, material=material, **common),
        max_tokens,
    )