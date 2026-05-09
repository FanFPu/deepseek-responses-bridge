from deepseek_responses_bridge.translator import chat_completion_to_response


def test_reasoning_only_response_still_has_assistant_message() -> None:
    response = chat_completion_to_response(
        {
            "choices": [
                {
                    "message": {
                        "reasoning_content": "thinking",
                        "content": "",
                    }
                }
            ]
        },
        {"model": "deepseek-v4-pro"},
    )

    assert response["output"][0]["type"] == "reasoning"
    assert response["output"][1]["type"] == "message"
    assert response["output"][1]["content"][0]["text"] == ""
