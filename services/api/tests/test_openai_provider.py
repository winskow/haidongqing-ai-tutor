import asyncio

import pytest

from app.providers.base import ContentSafetyError
from app.providers.openai import OpenAIProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeAsyncClient:
    calls = []
    response_text = "这是安全的学习建议。"

    def __init__(self, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def post(self, url, headers, json):
        self.calls.append({"url": url, "headers": headers, "json": json})
        if url.endswith("/moderations"):
            return FakeResponse({"results": [{"flagged": "危险内容" in str(json["input"])}]})
        return FakeResponse({
            "output_text": self.response_text,
            "usage": {"input_tokens": 321, "output_tokens": 87, "total_tokens": 408},
        })


def test_openai_provider_moderates_input_and_output_and_disables_storage(monkeypatch):
    FakeAsyncClient.calls = []
    FakeAsyncClient.response_text = "这是安全的学习建议。"
    monkeypatch.setattr("app.providers.openai.httpx.AsyncClient", FakeAsyncClient)
    provider = OpenAIProvider("sk-test-value-with-safe-length", "gpt-5.6-luna")

    answer = asyncio.run(provider.generate_response("系统指令", "帮我复习数学", safety_identifier="a" * 64))

    assert answer == "这是安全的学习建议。"
    assert [call["url"].rsplit("/", 1)[-1] for call in FakeAsyncClient.calls] == ["moderations", "responses", "moderations"]
    response_payload = FakeAsyncClient.calls[1]["json"]
    assert response_payload["store"] is False
    assert response_payload["safety_identifier"] == "a" * 64
    assert all(call["headers"]["Authorization"].startswith("Bearer ") for call in FakeAsyncClient.calls)


def test_openai_provider_blocks_flagged_input_before_generation(monkeypatch):
    FakeAsyncClient.calls = []
    monkeypatch.setattr("app.providers.openai.httpx.AsyncClient", FakeAsyncClient)
    provider = OpenAIProvider("sk-test-value-with-safe-length", "gpt-5.6-luna")

    with pytest.raises(ContentSafetyError, match="消息未通过安全检查"):
        asyncio.run(provider.generate_response("系统指令", "危险内容"))

    assert len(FakeAsyncClient.calls) == 1
    assert FakeAsyncClient.calls[0]["url"].endswith("/moderations")


def test_openai_provider_returns_exact_response_usage(monkeypatch):
    FakeAsyncClient.calls = []
    FakeAsyncClient.response_text = "这是安全的学习建议。"
    monkeypatch.setattr("app.providers.openai.httpx.AsyncClient", FakeAsyncClient)
    provider = OpenAIProvider("sk-test-value-with-safe-length", "gpt-5.6-luna")

    result = asyncio.run(provider.generate_response_with_usage("系统指令", "帮我复习数学"))

    assert result.text == "这是安全的学习建议。"
    assert result.usage is not None
    assert result.usage.input_tokens == 321
    assert result.usage.output_tokens == 87


def test_openai_provider_blocks_flagged_model_output(monkeypatch):
    FakeAsyncClient.calls = []
    FakeAsyncClient.response_text = "危险内容"
    monkeypatch.setattr("app.providers.openai.httpx.AsyncClient", FakeAsyncClient)
    provider = OpenAIProvider("sk-test-value-with-safe-length", "gpt-5.6-luna")

    with pytest.raises(ContentSafetyError, match="回答未通过安全检查"):
        asyncio.run(provider.generate_response("系统指令", "普通问题"))

    assert len(FakeAsyncClient.calls) == 3
