"""命令行入口：videonote <B站链接或BV号>。"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

from .downloader import Downloader, VideoMeta, pick_subtitle_lang
from .notes import write_note
from .slides import extract_slides
from .subtitle import (
    load_segments,
    merge_segments,
    parse_subtitle_file,
    save_segments,
    to_plain_text,
    write_srt,
)
from .summarize import summarize
from .transcribe import transcribe
from .utils import (
    fmt_duration,
    log,
    parse_ts_from_filename,
    safe_filename,
    which,
)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


def normalize_url(raw: str) -> str:
    raw = raw.strip()
    if re.fullmatch(r"BV[0-9A-Za-z]{10}", raw):
        return f"https://www.bilibili.com/video/{raw}"
    if re.fullmatch(r"av\d+", raw):
        return f"https://www.bilibili.com/video/{raw}"
    return raw


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="videonote",
        description="把 B 站有讲解的视频（课程/讲座/教程）自动整理成 Markdown 复习笔记",
    )
    parser.add_argument("url", help="B 站视频链接或 BV 号")
    parser.add_argument("--out", default="notes", help="笔记输出根目录（默认 ./notes）")
    parser.add_argument("--model", help="总结模型名称（覆盖环境变量 VIDEONOTE_MODEL）")
    parser.add_argument("--no-slides", action="store_true", help="不下载视频、不抽取幻灯片")
    parser.add_argument(
        "--keep-video", action="store_true", help="保留下载的视频文件（默认抽帧后删除）"
    )
    parser.add_argument(
        "--no-summary", action="store_true", help="只生成转写稿和幻灯片，不调用大模型"
    )
    parser.add_argument(
        "--max-height", type=int, default=720, help="抽幻灯片用视频的分辨率上限（默认 720）"
    )
    parser.add_argument("--frame-interval", type=int, default=10, help="抽帧间隔秒数（默认 10）")
    parser.add_argument(
        "--slide-threshold", type=int, default=10, help="幻灯片去重阈值，越小越敏感（默认 10）"
    )
    parser.add_argument("--lang", default="zh", help="语音识别语言（默认 zh，可设 auto）")
    parser.add_argument(
        "--whisper-prompt",
        default=None,
        help="Whisper 转写提示语，帮助识别专业术语（默认仅中文语言加内置提示）",
    )
    parser.add_argument(
        "--cookies-from-browser", help="从浏览器读取登录 Cookie，如 chrome、safari、edge"
    )
    parser.add_argument("--cookies", help="cookies.txt 文件路径")
    parser.add_argument("--force", action="store_true", help="忽略缓存，重新执行全部步骤")
    return parser.parse_args(argv)


def _resolve_note_dir(out_root: Path, meta: VideoMeta) -> Path:
    note_dir = out_root / safe_filename(meta.title)
    meta_file = note_dir / "meta.json"
    if meta_file.exists():
        try:
            old = json.loads(meta_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            old = {}
        if old.get("video_id") and old["video_id"] != meta.video_id:
            # 同名但不同视频，目录加 ID 区分
            note_dir = out_root / safe_filename(f"{meta.title} [{meta.video_id}]")
    return note_dir


def _get_segments(
    dl: Downloader, meta: VideoMeta, note_dir: Path, args: argparse.Namespace
) -> tuple[list[tuple[float, str]], bool]:
    """返回 (转写段落, 是否本次新生成)。"""
    seg_path = note_dir / "transcript.json"
    if seg_path.exists() and not args.force:
        log("→ 使用缓存的转写稿")
        return load_segments(seg_path), False

    log("→ 获取转写稿…")
    lang = pick_subtitle_lang(meta.subtitle_langs)
    segments: list[tuple[float, str]] = []

    if lang:
        log(f"  → 发现字幕（{lang}），直接下载")
        try:
            sub_file = dl.download_subtitles(lang, note_dir)
            segments = merge_segments(parse_subtitle_file(sub_file))
        except RuntimeError as exc:
            log(f"  ! 字幕下载失败（{exc}），改用 Whisper 转写")
        finally:
            for leftover in note_dir.glob("sub.*"):
                leftover.unlink(missing_ok=True)

    if not segments:
        if not args.cookies_from_browser and not args.cookies:
            log(
                "  ! 未提供登录 Cookie：B 站 AI 字幕需要登录才能获取，"
                "可加 --cookies-from-browser chrome 后重试"
            )
        log("  → 没有可用字幕，下载音频并用 Whisper 转写")
        audio = dl.download_audio(note_dir)
        log("  → 开始转写，1 小时视频通常需要 5~15 分钟…")
        segments = transcribe(audio, language=args.lang, initial_prompt=args.whisper_prompt)
        audio.unlink(missing_ok=True)

    if not segments:
        raise RuntimeError("转写结果为空，请检查视频链接、Cookie 或语言设置")

    save_segments(seg_path, segments)
    write_srt(note_dir / "transcript.srt", segments)
    (note_dir / "transcript.txt").write_text(to_plain_text(segments), encoding="utf-8")
    log(f"  → 转写完成，共 {len(segments)} 段")
    return segments, True


def _get_video(dl: Downloader, note_dir: Path, args: argparse.Namespace) -> Path:
    existing = [p for p in sorted(note_dir.glob("video.*")) if p.suffix != ".part"]
    if existing and not args.force:
        log(f"→ 使用已下载的视频（{existing[0].name}）")
        return existing[0]
    log(f"→ 下载视频（≤{args.max_height}p）…")
    return dl.download_video(note_dir, max_height=args.max_height)


def _get_slides(
    dl: Downloader, meta: VideoMeta, note_dir: Path, args: argparse.Namespace
) -> list[tuple[float, Path]]:
    slides_dir = note_dir / "slides"
    existing = sorted(slides_dir.glob("*.jpg"))
    if existing and not args.force:
        log(f"→ 使用缓存的幻灯片（{len(existing)} 张）")
        if args.keep_video:
            _get_video(dl, note_dir, args)
        return [(parse_ts_from_filename(p.stem), p) for p in existing]

    video = _get_video(dl, note_dir, args)
    try:
        return extract_slides(
            video,
            slides_dir,
            interval=args.frame_interval,
            threshold=args.slide_threshold,
        )
    finally:
        if not args.keep_video:
            video.unlink(missing_ok=True)


def _run(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    load_dotenv(_PROJECT_ROOT / ".env")
    load_dotenv(Path.cwd() / ".env")  # pip 安装后从当前目录也能读到 .env
    if args.model:
        os.environ["VIDEONOTE_MODEL"] = args.model

    missing = [tool for tool in ("ffmpeg",) if not which(tool)]
    if missing:
        raise RuntimeError(f"缺少外部工具：{', '.join(missing)}。macOS 可执行：brew install {missing[0]}")

    url = normalize_url(args.url)
    dl = Downloader(url, browser=args.cookies_from_browser, cookies_file=args.cookies)

    log(f"→ 解析视频信息：{url}")
    meta = dl.probe()
    log(f"  《{meta.title}》 时长 {fmt_duration(meta.duration)}")

    out_root = Path(args.out).expanduser().resolve()
    note_dir = _resolve_note_dir(out_root, meta)
    note_dir.mkdir(parents=True, exist_ok=True)
    (note_dir / "meta.json").write_text(
        json.dumps(meta.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    segments, regenerated = _get_segments(dl, meta, note_dir, args)
    if regenerated:
        workdir = note_dir / "work"
        if workdir.exists():
            for stale in workdir.glob("chunk_*.md"):
                stale.unlink()

    slide_list: list[tuple[float, Path]] = []
    if not args.no_slides:
        slide_list = _get_slides(dl, meta, note_dir, args)
    elif args.keep_video:
        # 不要幻灯片，但只要视频：下载后不抽帧
        _get_video(dl, note_dir, args)

    if args.no_summary:
        log(f"完成（已跳过总结）：{note_dir}")
        print(note_dir)
        return

    log("→ 调用大模型生成笔记…")
    body = summarize(segments, meta, note_dir, slide_list, force=args.force)
    note_path = note_dir / "note.md"
    write_note(note_path, meta, body, len(slide_list))
    log("✓ 完成")
    print(note_path)


def main(argv: list[str] | None = None) -> None:
    try:
        _run(argv)
    except RuntimeError as exc:
        sys.exit(f"错误：{exc}")
    except KeyboardInterrupt:
        sys.exit("\n已取消")