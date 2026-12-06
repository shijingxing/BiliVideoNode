import json
from pathlib import Path

from video_note.cli import normalize_url
from video_note.notes import fix_slide_links, normalize_math
from video_note.subtitle import (
    merge_segments,
    parse_bilibili_json,
    parse_timed_text,
    to_plain_text,
    write_srt,
)
from video_note.summarize import chunk_segments
from video_note.utils import fmt_ts, parse_ts_from_filename, safe_filename


def test_fmt_ts():
    assert fmt_ts(0) == "00:00"
    assert fmt_ts(75) == "01:15"
    assert fmt_ts(3725) == "01:02:05"
    assert fmt_ts(3725, always_hours=True) == "01:02:05"
    assert fmt_ts(75, always_hours=True) == "00:01:15"


def test_ts_for_filename_roundtrip():
    assert parse_ts_from_filename("01-02-05") == 3725
    assert parse_ts_from_filename("bad") == 0


def test_safe_filename():
    assert safe_filename('a/b:c*?"<>|d') == "a_b_c_d"
    assert safe_filename("   ") == "untitled"


def test_parse_vtt():
    vtt = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:04.000\n"
        "<c>大家好</c>，今天讲 Transformer\n\n"
        "00:00:04.500 --> 00:00:08.000 align:start\n"
        "第一部分：注意力机制\n"
    )
    assert parse_timed_text(vtt) == [
        (1.0, "大家好，今天讲 Transformer"),
        (4.5, "第一部分：注意力机制"),
    ]


def test_parse_srt():
    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:04,000\n"
        "第一句\n\n"
        "2\n"
        "00:00:05,000 --> 00:00:09,000\n"
        "第二句\n"
    )
    assert parse_timed_text(srt) == [(1.0, "第一句"), (5.0, "第二句")]


def test_parse_bilibili_json(tmp_path: Path):
    path = tmp_path / "sub.json"
    path.write_text(
        json.dumps(
            {
                "body": [
                    {"from": 0.0, "to": 2.0, "content": "第一句"},
                    {"from": 2.0, "to": 4.0, "content": ""},
                    {"from": 4.0, "to": 6.0, "content": "第三句"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert parse_bilibili_json(path) == [(0.0, "第一句"), (4.0, "第三句")]


def test_merge_segments():
    segments = [(0.0, "a" * 100), (10.0, "b" * 30), (100.0, "c")]
    assert merge_segments(segments, max_chars=160, max_span=60.0) == [
        (0.0, "a" * 100 + " " + "b" * 30),
        (100.0, "c"),
    ]


def test_chunk_segments_merges_short_tail():
    segments = [(i * 10.0, "字" * 100) for i in range(10)]  # 共 1000 字
    chunks = chunk_segments(segments, chunk_chars=350)
    assert [len(chunk) for chunk in chunks] == [4, 4, 2]


def test_to_plain_text_and_srt(tmp_path: Path):
    segments = [(0.0, "你好"), (2.5, "再见")]
    assert to_plain_text(segments) == "[00:00] 你好\n[00:02] 再见"
    out = tmp_path / "x.srt"
    write_srt(out, segments)
    text = out.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:02,500" in text


def test_normalize_math():
    assert normalize_math("行内 \\(a+b\\) 结束") == "行内 $a+b$ 结束"
    block = normalize_math("前\n\\[\ny = wx + b\n\\]\n后")
    assert "$$\ny = wx + b\n$$" in block
    # 代码块内的反斜杠原样保留
    code = "```\n\\(x\\)\n```"
    assert normalize_math(code) == code


def test_fix_slide_links(tmp_path: Path):
    (tmp_path / "slides").mkdir()
    (tmp_path / "slides" / "00-15-20.jpg").write_bytes(b"x")
    text = "![图](slides/00-15:20.jpg) 与 ![图](slides/00-01-30.jpg)"
    fixed = fix_slide_links(text, tmp_path)
    assert "slides/00-15-20.jpg" in fixed
    assert "slides/00-01-30.jpg" in fixed


def test_normalize_url():
    assert normalize_url("BV1xx411c7mD") == "https://www.bilibili.com/video/BV1xx411c7mD"
    assert normalize_url("av12345") == "https://www.bilibili.com/video/av12345"
    url = "https://www.bilibili.com/video/BV1xx411c7mD?p=2"
    assert normalize_url(url) == url