import pytest

from video_note.summarize import _env_int
from video_note.transcribe import DEFAULT_PROMPT, resolve_prompt


def test_env_int_default_when_unset(monkeypatch):
    monkeypatch.delenv("VIDEONOTE_MAX_TOKENS", raising=False)
    assert _env_int("VIDEONOTE_MAX_TOKENS", 8192) == 8192


def test_env_int_parses_value(monkeypatch):
    monkeypatch.setenv("VIDEONOTE_MAX_TOKENS", "4096")
    assert _env_int("VIDEONOTE_MAX_TOKENS", 8192) == 4096


def test_env_int_rejects_non_integer(monkeypatch):
    monkeypatch.setenv("VIDEONOTE_MAX_TOKENS", "abc")
    with pytest.raises(RuntimeError, match="必须是整数"):
        _env_int("VIDEONOTE_MAX_TOKENS", 8192)


def test_env_int_rejects_non_positive(monkeypatch):
    monkeypatch.setenv("VIDEONOTE_MAX_TOKENS", "0")
    with pytest.raises(RuntimeError, match="必须大于 0"):
        _env_int("VIDEONOTE_MAX_TOKENS", 8192)


def test_resolve_prompt():
    # 中文默认加内置提示
    assert resolve_prompt("zh", None) == DEFAULT_PROMPT
    # 其它语言没传提示语时不加
    assert resolve_prompt("en", None) is None
    assert resolve_prompt("auto", None) is None
    # 用户显式传入的提示语任何语言都生效
    assert resolve_prompt("en", "custom terms") == "custom terms"
    assert resolve_prompt("zh", "custom terms") == "custom terms"
