from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from .sse import sse_event
from .translator import new_id, normalize_usage, response_shell


async def responses_stream(
    request: dict[str, Any],
    chat_chunks: AsyncIterator[dict[str, Any] | str],
    model: str | None = None,
) -> AsyncIterator[str]:
    response = response_shell(request, model=model)
    output: list[dict[str, Any]] = []
    response["output"] = output
    yield sse_event("response.created", {"response": response})

    text_state: dict[str, Any] | None = None
    reasoning_state: dict[str, Any] | None = None
    tool_states: dict[int, dict[str, Any]] = {}
    usage: dict[str, Any] | None = None

    async for chunk in chat_chunks:
        if chunk == "[DONE]":
            break
        if not isinstance(chunk, dict):
            continue

        if chunk.get("usage"):
            usage = normalize_usage(chunk.get("usage"))

        choice = (chunk.get("choices") or [{}])[0]
        delta = choice.get("delta") or {}

        reasoning_delta = delta.get("reasoning_content") or delta.get("reasoning")
        if reasoning_delta:
            if reasoning_state is None:
                reasoning_item = {
                    "id": new_id("rs"),
                    "type": "reasoning",
                    "status": "in_progress",
                    "summary": [],
                }
                reasoning_state = {"item": reasoning_item, "text": ""}
                output.append(reasoning_item)
                yield sse_event(
                    "response.output_item.added",
                    {"output_index": len(output) - 1, "item": reasoning_item},
                )
            reasoning_state["text"] += str(reasoning_delta)
            yield sse_event(
                "response.reasoning_text.delta",
                {
                    "item_id": reasoning_state["item"]["id"],
                    "output_index": output.index(reasoning_state["item"]),
                    "delta": str(reasoning_delta),
                },
            )

        content_delta = delta.get("content")
        if content_delta:
            if text_state is None:
                message_item = {
                    "id": new_id("msg"),
                    "type": "message",
                    "status": "in_progress",
                    "role": "assistant",
                    "content": [],
                }
                text_part = {"type": "output_text", "text": "", "annotations": []}
                message_item["content"].append(text_part)
                text_state = {"item": message_item, "part": text_part}
                output.append(message_item)
                output_index = len(output) - 1
                yield sse_event("response.output_item.added", {"output_index": output_index, "item": message_item})
                yield sse_event(
                    "response.content_part.added",
                    {
                        "item_id": message_item["id"],
                        "output_index": output_index,
                        "content_index": 0,
                        "part": text_part,
                    },
                )
            text_state["part"]["text"] += str(content_delta)
            yield sse_event(
                "response.output_text.delta",
                {
                    "item_id": text_state["item"]["id"],
                    "output_index": output.index(text_state["item"]),
                    "content_index": 0,
                    "delta": str(content_delta),
                },
            )

        for tool_call in delta.get("tool_calls") or []:
            index = int(tool_call.get("index", len(tool_states)))
            state = tool_states.get(index)
            fn_delta = tool_call.get("function") or {}
            if state is None:
                item = {
                    "id": new_id("fc"),
                    "type": "function_call",
                    "status": "in_progress",
                    "call_id": tool_call.get("id") or new_id("call"),
                    "name": fn_delta.get("name") or "",
                    "arguments": "",
                }
                state = {"item": item}
                tool_states[index] = state
                output.append(item)
                yield sse_event("response.output_item.added", {"output_index": len(output) - 1, "item": item})
            item = state["item"]
            if tool_call.get("id"):
                item["call_id"] = tool_call["id"]
            if fn_delta.get("name"):
                item["name"] += fn_delta["name"] if not item["name"] else fn_delta["name"]
            if fn_delta.get("arguments"):
                arg_delta = str(fn_delta["arguments"])
                item["arguments"] += arg_delta
                yield sse_event(
                    "response.function_call_arguments.delta",
                    {
                        "item_id": item["id"],
                        "output_index": output.index(item),
                        "delta": arg_delta,
                    },
                )

    if reasoning_state is not None:
        item = reasoning_state["item"]
        item["status"] = "completed"
        item["summary"] = [{"type": "summary_text", "text": reasoning_state["text"]}]
        yield sse_event(
            "response.reasoning_text.done",
            {"item_id": item["id"], "output_index": output.index(item), "text": reasoning_state["text"]},
        )
        yield sse_event("response.output_item.done", {"output_index": output.index(item), "item": item})

    if text_state is not None:
        item = text_state["item"]
        part = text_state["part"]
        item["status"] = "completed"
        yield sse_event(
            "response.output_text.done",
            {
                "item_id": item["id"],
                "output_index": output.index(item),
                "content_index": 0,
                "text": part["text"],
            },
        )
        yield sse_event(
            "response.content_part.done",
            {
                "item_id": item["id"],
                "output_index": output.index(item),
                "content_index": 0,
                "part": part,
            },
        )
        yield sse_event("response.output_item.done", {"output_index": output.index(item), "item": item})

    if text_state is None and not tool_states:
        message_item = {
            "id": new_id("msg"),
            "type": "message",
            "status": "completed",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "", "annotations": []}],
        }
        output.append(message_item)
        yield sse_event("response.output_item.added", {"output_index": len(output) - 1, "item": message_item})
        yield sse_event("response.output_item.done", {"output_index": len(output) - 1, "item": message_item})

    for index in sorted(tool_states):
        item = tool_states[index]["item"]
        item["status"] = "completed"
        yield sse_event(
            "response.function_call_arguments.done",
            {"item_id": item["id"], "output_index": output.index(item), "arguments": item["arguments"]},
        )
        yield sse_event("response.output_item.done", {"output_index": output.index(item), "item": item})

    response["status"] = "completed"
    response["usage"] = usage
    yield sse_event("response.completed", {"response": response})
