from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any


def sse_event(event: str, data: dict[str, Any]) -> str:
    payload = {"type": event, **data}
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"


def parse_sse_data_lines(lines: Iterator[str]) -> Iterator[dict[str, Any] | str]:
    for line in lines:
        if not line:
            continue
        if line.startswith("data:"):
            data = line[5:].strip()
        else:
            data = line.strip()
        if not data:
            continue
        if data == "[DONE]":
            yield "[DONE]"
            continue
        yield json.loads(data)
