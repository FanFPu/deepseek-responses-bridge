from deepseek_responses_bridge.translator import (
    build_chat_payload,
    chat_completion_to_response,
    responses_tools_to_chat_tools,
)


def test_build_chat_payload_with_tool_output() -> None:
    request = {
        "model": "deepseek-v4-pro",
        "instructions": "Be useful.",
        "input": [
            {"role": "user", "content": [{"type": "input_text", "text": "List files"}]},
            {"type": "function_call", "call_id": "call_1", "name": "shell", "arguments": "{\"cmd\":\"ls\"}"},
            {"type": "function_call_output", "call_id": "call_1", "output": "README.md"},
        ],
        "stream": False,
    }

    payload = build_chat_payload(request, "deepseek-v4-pro")

    assert payload["messages"][0] == {"role": "system", "content": "Be useful."}
    assert payload["messages"][1] == {"role": "user", "content": "List files"}
    assert payload["messages"][2]["tool_calls"][0]["function"]["name"] == "shell"
    assert payload["messages"][3] == {"role": "tool", "tool_call_id": "call_1", "content": "README.md"}


def test_build_chat_payload_can_force_default_model() -> None:
    payload = build_chat_payload(
        {"model": "gpt-5.1-codex", "input": "hi"},
        "deepseek-v4-flash",
        force_model=True,
    )

    assert payload["model"] == "deepseek-v4-flash"


def test_tools_conversion() -> None:
    tools = [
        {
            "type": "function",
            "name": "shell",
            "description": "Run command",
            "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}},
        }
    ]

    converted = responses_tools_to_chat_tools(tools)

    assert converted == [
        {
            "type": "function",
            "function": {
                "name": "shell",
                "description": "Run command",
                "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}},
            },
        }
    ]


def test_chat_completion_to_response_with_tool_call() -> None:
    chat = {
        "choices": [
            {
                "message": {
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_abc",
                            "type": "function",
                            "function": {"name": "shell", "arguments": "{\"cmd\":\"pwd\"}"},
                        }
                    ],
                }
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }

    response = chat_completion_to_response(chat, {"model": "deepseek-v4-pro"})

    assert response["status"] == "completed"
    assert response["output"][0]["type"] == "function_call"
    assert response["output"][0]["call_id"] == "call_abc"
    assert response["usage"]["total_tokens"] == 15
