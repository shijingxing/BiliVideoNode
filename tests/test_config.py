from types import SimpleNamespace

import pytest

from video_note.summarize import _MAX_CONTINUES, _chat, _env_int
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


class _FakeClient:
    def __init__(self, responses: list[tuple[str, str]]):
        self._responses = list(responses)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        content, finish_reason = self._responses.pop(0)
        choice = SimpleNamespace(
            message=SimpleNamespace(content=content),
            finish_reason=finish_reason,
        )
        return SimpleNamespace(choices=[choice])


def test_chat_returns_single_response():
    client = _FakeClient([("完整内容", "stop")])
    assert _chat(client, "m", "p", 100) == "完整内容"
    assert len(client.calls) == 1


def test_chat_auto_continues_after_length():
    client = _FakeClient([("前半段", "length"), ("后半段", "stop")])
    assert _chat(client, "m", "p", 100) == "前半段后半段"
    assert len(client.calls) == 2
    second_messages = client.calls[1]["messages"]
    assert second_messages[1] == {"role": "assistant", "content": "前半段"}
    assert second_messages[2]["role"] == "user"


def test_chat_raises_when_still_truncated():
    client = _FakeClient([("片段", "length")] * (_MAX_CONTINUES + 1))
    with pytest.raises(RuntimeError, match="达到上限仍未结束"):
        _chat(client, "m", "p", 100)


def test_chat_raises_on_empty_content():
    client = _FakeClient([("", "stop")])
    with pytest.raises(RuntimeError, match="空内容"):
        _chat(client, "m", "p", 100)
