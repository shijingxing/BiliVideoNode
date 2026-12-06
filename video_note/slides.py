"""从视频中抽取 PPT 幻灯片：定时抽帧 + 感知哈希去重。"""

from __future__ import annotations

from pathlib import Path

from .utils import log, run, ts_for_filename


def extract_slides(
    video: Path,
    outdir: Path,
    interval: int = 10,
    threshold: int = 10,
) -> list[tuple[float, Path]]:
    """每 interval 秒抽一帧，按 pHash 去重，返回 (时间秒, 图片路径) 列表。"""
    import imagehash
    from PIL import Image

    frames_dir = outdir / "_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale in frames_dir.glob("*.jpg"):
        stale.unlink()

    log(f"  → 每 {interval} 秒抽一帧…")
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(video),
            "-vf",
            f"fps=1/{interval}",
            "-q:v",
            "2",
            str(frames_dir / "f%05d.jpg"),
        ]
    )

    frames = sorted(frames_dir.glob("f*.jpg"))
    outdir.mkdir(parents=True, exist_ok=True)
    for stale in outdir.glob("*.jpg"):
        stale.unlink()

    kept: list[tuple[float, Path]] = []
    last_hash = None
    for idx, frame in enumerate(frames):
        with Image.open(frame) as img:
            digest = imagehash.phash(img.convert("RGB"))
        if last_hash is None or (digest - last_hash) > threshold:
            ts = float(idx * interval)
            dest = outdir / f"{ts_for_filename(ts)}.jpg"
            frame.replace(dest)
            kept.append((ts, dest))
            last_hash = digest
        else:
            frame.unlink()

    try:
        frames_dir.rmdir()
    except OSError:
        pass

    log(f"  → 共 {len(frames)} 帧，去重后保留 {len(kept)} 张幻灯片")
    return kept