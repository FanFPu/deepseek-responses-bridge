import json

from deepseek_responses_bridge.streaming import responses_stream


async def fake_chunks():
    yield {"choices": [{"delta": {"content": "hel"}}]}
    yield {"choices": [{"delta": {"content": "lo"}}]}
    yield {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "call_1",
                            "function": {"name": "shell", "arguments": "{\"cmd\""},
                        }
                    ]
                }
            }
        ]
    }
    yield {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": ":\"pwd\"}"}}]}}]}
    yield {"usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}, "choices": [{"delta": {}}]}
    yield "[DONE]"


async def test_streaming_events_include_text_and_tool_call() -> None:
    events = [event async for event in responses_stream({"model": "deepseek-v4-pro"}, fake_chunks())]
    joined = "".join(events)

    assert "response.created" in joined
    assert "response.output_text.delta" in joined
    assert "response.function_call_arguments.delta" in joined
    assert "response.completed" in joined

    completed = [
        json.loads(line.removeprefix("data: "))
        for line in joined.splitlines()
        if line.startswith("data: ") and '"response.completed"' in line
    ][0]
    assert completed["response"]["usage"]["total_tokens"] == 7
