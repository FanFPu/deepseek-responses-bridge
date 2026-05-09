from __future__ import annotations

import json
import time
import uuid
from typing import Any


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:24]}"


def created_at() -> int:
    return int(time.time())


def extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    return token.strip()


def response_shell(
    request: dict[str, Any],
    response_id: str | None = None,
    status: str = "in_progress",
    model: str | None = None,
) -> dict[str, Any]:
    return {
        "id": response_id or new_id("resp"),
        "object": "response",
        "created_at": created_at(),
        "status": status,
        "model": model or request.get("model"),
        "output": [],
        "parallel_tool_calls": request.get("parallel_tool_calls", True),
        "tool_choice": request.get("tool_choice", "auto"),
        "tools": request.get("tools", []),
        "usage": None,
    }


def build_chat_payload(request: dict[str, Any], default_model: str, force_model: bool = False) -> dict[str, Any]:
    messages = responses_input_to_chat_messages(request.get("input"), request.get("instructions"))
    payload: dict[str, Any] = {
        "model": default_model if force_model else (request.get("model") or default_model),
        "messages": messages,
        "stream": bool(request.get("stream", False)),
    }

    for source, target in (
        ("temperature", "temperature"),
        ("top_p", "top_p"),
        ("max_output_tokens", "max_tokens"),
        ("max_tokens", "max_tokens"),
        ("presence_penalty", "presence_penalty"),
        ("frequency_penalty", "frequency_penalty"),
    ):
        if source in request and request[source] is not None:
            payload[target] = request[source]

    tools = responses_tools_to_chat_tools(request.get("tools") or [])
    if tools:
        payload["tools"] = tools
        tool_choice = responses_tool_choice_to_chat_tool_choice(request.get("tool_choice"))
        if tool_choice is not None:
            payload["tool_choice"] = tool_choice

    if payload["stream"]:
        payload["stream_options"] = {"include_usage": True}

    return payload


def responses_input_to_chat_messages(input_value: Any, instructions: str | None = None) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    if instructions:
        messages.append({"role": "system", "content": instructions})

    if input_value is None:
        return messages
    if isinstance(input_value, str):
        messages.append({"role": "user", "content": input_value})
        return messages
    if isinstance(input_value, dict):
        input_items = [input_value]
    elif isinstance(input_value, list):
        input_items = input_value
    else:
        messages.append({"role": "user", "content": json.dumps(input_value, ensure_ascii=False)})
        return messages

    for item in input_items:
        if not isinstance(item, dict):
            messages.append({"role": "user", "content": stringify(item)})
            continue

        item_type = item.get("type")
        role = item.get("role")

        if item_type == "message" or role in {"system", "user", "assistant", "developer"}:
            chat_role = "system" if role in {"system", "developer"} else role or "user"
            messages.append({"role": chat_role, "content": content_to_text(item.get("content"))})
            continue

        if item_type == "function_call_output":
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": item.get("call_id") or item.get("id") or new_id("call"),
                    "content": stringify(item.get("output", "")),
                }
            )
            continue

        if item_type == "function_call":
            call_id = item.get("call_id") or item.get("id") or new_id("call")
            messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": item.get("name") or "unknown_tool",
                                "arguments": item.get("arguments") or "{}",
                            },
                        }
                    ],
                }
            )
            continue

        if item_type == "reasoning":
            continue

        text = content_to_text(item.get("content", item.get("text", item)))
        if text:
            messages.append({"role": "user", "content": text})

    return messages


def content_to_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                part_type = part.get("type")
                if part_type in {"input_text", "output_text", "text"}:
                    parts.append(str(part.get("text", "")))
                elif "text" in part:
                    parts.append(str(part.get("text", "")))
                elif part_type in {"input_image", "image_url"}:
                    parts.append("[image input omitted: DeepSeek chat endpoint is text-only]")
                else:
                    parts.append(json.dumps(part, ensure_ascii=False))
            else:
                parts.append(stringify(part))
        return "\n".join(p for p in parts if p)
    return stringify(content)


def stringify(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def responses_tools_to_chat_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        if tool.get("type") != "function":
            continue
        fn = tool.get("function") if isinstance(tool.get("function"), dict) else tool
        name = fn.get("name")
        if not name:
            continue
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": fn.get("description", ""),
                    "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
                },
            }
        )
    return converted


def responses_tool_choice_to_chat_tool_choice(tool_choice: Any) -> Any:
    if tool_choice in (None, "auto"):
        return "auto"
    if tool_choice in {"none", "required"}:
        return tool_choice
    if isinstance(tool_choice, dict):
        if tool_choice.get("type") == "function":
            name = tool_choice.get("name") or (tool_choice.get("function") or {}).get("name")
            if name:
                return {"type": "function", "function": {"name": name}}
    return None


def chat_completion_to_response(chat: dict[str, Any], request: dict[str, Any], model: str | None = None) -> dict[str, Any]:
    response = response_shell(request, status="completed", model=model)
    choice = (chat.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    output: list[dict[str, Any]] = []

    reasoning = message.get("reasoning_content") or message.get("reasoning")
    if reasoning:
        output.append(
            {
                "id": new_id("rs"),
                "type": "reasoning",
                "status": "completed",
                "summary": [{"type": "summary_text", "text": str(reasoning)}],
            }
        )

    content = message.get("content")
    if content is not None and (content or not message.get("tool_calls")):
        output.append(
            {
                "id": new_id("msg"),
                "type": "message",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": str(content), "annotations": []}],
            }
        )

    for tool_call in message.get("tool_calls") or []:
        fn = tool_call.get("function") or {}
        output.append(
            {
                "id": new_id("fc"),
                "type": "function_call",
                "status": "completed",
                "call_id": tool_call.get("id") or new_id("call"),
                "name": fn.get("name") or "",
                "arguments": fn.get("arguments") or "{}",
            }
        )

    response["output"] = output
    response["usage"] = normalize_usage(chat.get("usage"))
    return response


def normalize_usage(usage: dict[str, Any] | None) -> dict[str, Any] | None:
    if not usage:
        return None
    input_tokens = usage.get("prompt_tokens") or usage.get("input_tokens") or 0
    output_tokens = usage.get("completion_tokens") or usage.get("output_tokens") or 0
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": usage.get("total_tokens", input_tokens + output_tokens),
        "input_tokens_details": usage.get("prompt_tokens_details", {}),
        "output_tokens_details": usage.get("completion_tokens_details", {}),
    }
