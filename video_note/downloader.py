"""基于 yt-dlp 的视频探测与下载。"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .utils import log, run, which

PREFERRED_LANGS = ("zh-Hans", "zh-CN", "zh", "ai-zh")
_PART_ID_RE = re.compile(r"^(BV[0-9A-Za-z]+|av\d+)_p(\d+)$")


@dataclass
class VideoMeta:
    url: str
    video_id: str
    title: str
    duration: float
    subtitle_langs: list[str] = field(default_factory=list)
    series_id: str = ""
    series_title: str = ""
    part_index: int = 0
    part_count: int = 0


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

    def _cmd(self, *args: str, allow_playlist: bool = False) -> list[str]:
        base = [*_ytdlp_base(), "--no-warnings"]
        if not allow_playlist:
            base.append("--no-playlist")
        return [*base, *self.extra_args, *args]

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
        video_id = str(info.get("id") or "")
        title = str(info.get("title") or "untitled")
        series_id = ""
        series_title = ""
        part_index = 0
        part_count = 0
        match = _PART_ID_RE.match(video_id)
        if match:
            # 多 P 视频的 id 形如 BVxxxx_p9，再探测一次系列获取系列标题和总 P 数
            series_id = match.group(1)
            part_index = int(match.group(2))
            try:
                series_info = self.probe_series(series_id)
                series_title = str(series_info.get("title") or title)
                part_count = int(series_info.get("playlist_count") or 0)
            except (RuntimeError, ValueError, json.JSONDecodeError) as exc:
                log(f"  ! 获取系列信息失败（{exc}），按普通目录输出")
        return VideoMeta(
            url=self.url,
            video_id=video_id,
            title=title,
            duration=float(info.get("duration") or 0.0),
            subtitle_langs=langs,
            series_id=series_id,
            series_title=series_title,
            part_index=part_index,
            part_count=part_count,
        )

    def probe_series(self, series_id: str) -> dict:
        """探测多 P 视频的系列信息（系列标题、总 P 数）。"""
        url = f"https://www.bilibili.com/video/{series_id}/"
        proc = run(
            self._cmd(
                "--flat-playlist",
                "--dump-single-json",
                url,
                allow_playlist=True,
            )
        )
        return json.loads(proc.stdout.strip().splitlines()[-1])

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