import json

import pytest

from video_note.cli import (
    _migrate_legacy_dir,
    _part_label,
    _resolve_note_dir,
    parse_pages,
    with_page,
)
from video_note.downloader import VideoMeta
from video_note.prompts import FINAL_PROMPT


def _meta(**overrides) -> VideoMeta:
    base = dict(
        url="https://www.bilibili.com/video/BV1Wv411h7kN/?p=9",
        video_id="BV1Wv411h7kN_p9",
        title="(强推)李宏毅2021/2022春机器学习课程 p09 2021-Pytorch 教学 part 1",
        duration=1320.0,
        subtitle_langs=["ai-zh"],
        series_id="BV1Wv411h7kN",
        series_title="(强推)李宏毅2021/2022春机器学习课程",
        part_index=9,
        part_count=155,
    )
    base.update(overrides)
    return VideoMeta(**base)


def test_parse_pages():
    assert parse_pages("1,3,5-8") == [1, 3, 5, 6, 7, 8]
    assert parse_pages("2, 2, 1") == [2, 1]
    assert parse_pages("9") == [9]


@pytest.mark.parametrize("spec", ["", "abc", "0", "5-3", "1-", "1,x"])
def test_parse_pages_invalid(spec):
    with pytest.raises(RuntimeError):
        parse_pages(spec)


def test_with_page_replaces_existing_p():
    url = "https://www.bilibili.com/video/BV1Wv411h7kN/?spm_id_from=333&p=9"
    out = with_page(url, 3)
    assert "p=3" in out
    assert "p=9" not in out
    assert "spm_id_from=333" in out


def test_part_label_strips_series_and_p():
    assert _part_label(_meta()) == "P09 2021-Pytorch 教学 part 1"


def test_series_note_dir_layout(tmp_path):
    note_dir = _resolve_note_dir(tmp_path, _meta())
    assert note_dir == (
        tmp_path / "(强推)李宏毅2021_2022春机器学习课程" / "P09 2021-Pytorch 教学 part 1"
    )


def test_single_video_keeps_flat_layout(tmp_path):
    meta = _meta(
        video_id="BV1xx411c7mD",
        title="单集视频",
        series_id="",
        series_title="",
        part_index=0,
        part_count=0,
    )
    assert _resolve_note_dir(tmp_path, meta) == tmp_path / "单集视频"


def test_migrate_legacy_dir(tmp_path):
    meta = _meta()
    legacy = tmp_path / "(强推)李宏毅2021_2022春机器学习课程 p09 2021-Pytorch 教学 part 1"
    legacy.mkdir()
    (legacy / "meta.json").write_text(
        json.dumps({"video_id": "BV1Wv411h7kN_p9"}), encoding="utf-8"
    )
    (legacy / "note.md").write_text("old note", encoding="utf-8")
    target = _resolve_note_dir(tmp_path, meta)
    _migrate_legacy_dir(tmp_path, target, meta)
    assert not legacy.exists()
    assert (target / "note.md").read_text(encoding="utf-8") == "old note"


def test_final_prompt_has_teacher_summary_section():
    assert "## 本讲总结（老师视角）" in FINAL_PROMPT
