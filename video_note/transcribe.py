"""语音转写：Apple Silicon 用 mlx-whisper，其它平台用 faster-whisper。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from .utils import log

DEFAULT_PROMPT = "以下是中文课程讲解，包含专业术语和英文缩写。"


def resolve_language(language: str) -> str | None:
    return None if language in ("", "auto") else language


def resolve_prompt(language: str, initial_prompt: str | None) -> str | None:
    # 用户显式传入的提示语一律使用；没传时只对中文加默认提示，
    # 避免把中文提示塞进英文/自动识别的转写里
    if initial_prompt is None and resolve_language(language) == "zh":
        return DEFAULT_PROMPT
    return initial_prompt


def transcribe(
    audio: Path,
    language: str = "zh",
    initial_prompt: str | None = None,
) -> list[tuple[float, str]]:
    lang = resolve_language(language)
    prompt = resolve_prompt(language, initial_prompt)

    if importlib.util.find_spec("mlx_whisper") is not None:
        import mlx_whisper

        log("  → 使用 mlx-whisper（Apple Silicon 加速，首次会下载模型）…")
        result = mlx_whisper.transcribe(
            str(audio),
            path_or_hf_repo="mlx-community/whisper-large-v3-mlx",
            language=lang,
            initial_prompt=prompt,
        )
        return [
            (float(seg["start"]), seg["text"].strip())
            for seg in result.get("segments", [])
            if seg.get("text", "").strip()
        ]

    if importlib.util.find_spec("faster_whisper") is not None:
        from faster_whisper import WhisperModel

        log("  → 使用 faster-whisper（首次会下载模型）…")
        model = WhisperModel("large-v3", device="auto", compute_type="auto")
        segments, _ = model.transcribe(
            str(audio),
            language=lang,
            initial_prompt=prompt,
            vad_filter=True,
        )
        return [(float(seg.start), seg.text.strip()) for seg in segments if seg.text.strip()]

    raise RuntimeError(
        "未安装语音转写依赖。请执行：pip install mlx-whisper"
        "（Apple Silicon）或 pip install faster-whisper"
    )