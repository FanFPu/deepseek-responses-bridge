from fastapi.testclient import TestClient

from deepseek_responses_bridge.app import create_app
from deepseek_responses_bridge.config import Settings
from deepseek_responses_bridge.deepseek import DeepSeekClient


def test_healthz() -> None:
    client = TestClient(create_test_app())

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json()["has_bridge_api_key"] is True


def test_responses_requires_bridge_auth() -> None:
    client = TestClient(create_test_app())

    response = client.post("/v1/responses", json={"input": "hi"})

    assert response.status_code == 401


def test_responses_non_streaming(monkeypatch) -> None:
    async def fake_completion(self, payload):
        assert payload["messages"] == [{"role": "user", "content": "hi"}]
        return {
            "choices": [{"message": {"content": "hello"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }

    monkeypatch.setattr(DeepSeekClient, "create_chat_completion", fake_completion)
    client = TestClient(create_test_app())

    response = client.post(
        "/v1/responses",
        headers={"Authorization": "Bearer bridge-token"},
        json={"model": "deepseek-v4-pro", "input": "hi", "stream": False},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["output"][0]["content"][0]["text"] == "hello"
    assert body["usage"]["total_tokens"] == 2


def create_test_app():
    return create_app(
        Settings(
            bridge_api_key="bridge-token",
            deepseek_api_key="deepseek-token",
            deepseek_base_url="https://example.test/v1",
            deepseek_model="deepseek-v4-pro",
            force_deepseek_model=True,
            host="127.0.0.1",
            port=8787,
            allow_incoming_key_as_deepseek_key=False,
        )
    )
