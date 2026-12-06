"""基于 yt-dlp 的视频探测与下载。"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .utils import run, which

PREFERRED_LANGS = ("zh-Hans", "zh-CN", "zh", "ai-zh")


@dataclass
class VideoMeta:
    url: str
    video_id: str
    title: str
    duration: float
    subtitle_langs: list[str] = field(default_factory=list)


def pick_subtitle_lang(langs: list[str]) -> str | None:
    for lang in PREFERRED_LANGS:
        if lang in langs:
            return lang
    for lang in langs:
        if lang.lower().startswith("zh"):
            return lang
    for lang in langs:
        if lang.lower().startswith("en"):
            return lang
    return langs[0] if langs else None


def _ytdlp_base() -> list[str]:
    if which("yt-dlp"):
        return ["yt-dlp"]
    # 未安装可执行文件时退回 `python -m yt_dlp`
    return [sys.executable, "-m", "yt_dlp"]


class Downloader:
    def __init__(
        self,
        url: str,
        browser: str | None = None,
        cookies_file: str | None = None,
    ) -> None:
        self.url = url
        self.extra_args: list[str] = []
        if browser:
            self.extra_args += ["--cookies-from-browser", browser]
        if cookies_file:
            self.extra_args += ["--cookies", cookies_file]

    def _cmd(self, *args: str) -> list[str]:
        return [*_ytdlp_base(), "--no-warnings", "--no-playlist", *self.extra_args, *args]

    def probe(self) -> VideoMeta:
        # B 站等站点只有显式请求字幕时 yt-dlp 才会抓取字幕列表，否则 subtitles 恒为空
        proc = run(
            self._cmd(
                "--skip-download",
                "--write-subs",
                "--write-auto-subs",
                "--dump-json",
                self.url,
            )
        )
        info = json.loads(proc.stdout.strip().splitlines()[-1])
        subtitles = info.get("subtitles") or {}
        automatic = info.get("automatic_captions") or {}
        langs = list(subtitles) + [key for key in automatic if key not in subtitles]
        langs = [lang for lang in langs if lang != "danmaku"]  # 弹幕不是语音字幕
        return VideoMeta(
            url=self.url,
            video_id=str(info.get("id") or ""),
            title=str(info.get("title") or "untitled"),
            duration=float(info.get("duration") or 0.0),
            subtitle_langs=langs,
        )

    def download_subtitles(self, lang: str, outdir: Path) -> Path:
        outdir.mkdir(parents=True, exist_ok=True)
        run(
            self._cmd(
                "--skip-download",
                "--write-subs",
                "--write-auto-subs",
                "--sub-langs",
                lang,
                "--sub-format",
                "json/vtt/srt/best",
                "-o",
                str(outdir / "sub.%(ext)s"),
                self.url,
            )
        )
        files = [p for p in sorted(outdir.glob("sub.*")) if p.is_file()]
        if not files:
            raise RuntimeError("字幕下载失败：未找到字幕文件")
        for path in files:
            if path.suffix.lower() == ".json":
                return path
        return files[0]

    def download_audio(self, outdir: Path) -> Path:
        outdir.mkdir(parents=True, exist_ok=True)
        run(
            self._cmd(
                "-f",
                "bestaudio/best",
                "-o",
                str(outdir / "audio.%(ext)s"),
                self.url,
            )
        )
        files = [p for p in outdir.glob("audio.*") if p.suffix != ".part"]
        if not files:
            raise RuntimeError("音频下载失败")
        return files[0]

    def download_video(self, outdir: Path, max_height: int = 720) -> Path:
        outdir.mkdir(parents=True, exist_ok=True)
        fmt = f"bv*[height<={max_height}]+ba/b[height<={max_height}]/bv*+ba/b"
        run(
            self._cmd(
                "-f",
                fmt,
                "--merge-output-format",
                "mp4",
                "-o",
                str(outdir / "video.%(ext)s"),
                self.url,
            )
        )
        files = [p for p in outdir.glob("video.*") if p.suffix != ".part"]
        if not files:
            raise RuntimeError("视频下载失败")
        return files[0]