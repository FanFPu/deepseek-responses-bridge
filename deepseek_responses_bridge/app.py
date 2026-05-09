from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .config import Settings
from .deepseek import DeepSeekClient, DeepSeekError
from .streaming import responses_stream
from .translator import (
    build_chat_payload,
    chat_completion_to_response,
    extract_bearer_token,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="DeepSeek Responses Bridge", version="0.1.0")

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {
            "ok": True,
            "model": settings.deepseek_model,
            "force_model": settings.force_deepseek_model,
            "deepseek_base_url": settings.deepseek_base_url,
            "has_deepseek_api_key": bool(settings.deepseek_api_key),
            "has_bridge_api_key": bool(settings.bridge_api_key),
        }

    @app.post("/v1/responses", response_model=None)
    async def create_response(request: Request, authorization: str | None = Header(default=None)):
        incoming_key = require_bridge_auth(settings, authorization)
        deepseek_key = resolve_deepseek_key(settings, incoming_key)
        body = await request.json()
        chat_payload = build_chat_payload(body, settings.deepseek_model, settings.force_deepseek_model)
        client = DeepSeekClient(deepseek_key, settings.deepseek_base_url)

        if chat_payload.get("stream"):
            async def event_generator():
                try:
                    async for event in responses_stream(body, client.stream_chat_completion(chat_payload), chat_payload["model"]):
                        yield event
                except DeepSeekError as exc:
                    yield "event: error\ndata: " + json.dumps({"type": "error", "error": str(exc)}, ensure_ascii=False) + "\n\n"

            return StreamingResponse(event_generator(), media_type="text/event-stream")

        try:
            chat = await client.create_chat_completion(chat_payload)
        except DeepSeekError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return JSONResponse(chat_completion_to_response(chat, body, chat_payload["model"]))

    @app.post("/v1/responses/compact", response_model=None)
    async def compact_response(request: Request, authorization: str | None = Header(default=None)):
        incoming_key = require_bridge_auth(settings, authorization)
        deepseek_key = resolve_deepseek_key(settings, incoming_key)
        body = await request.json()
        compact_request = build_compact_chat_request(body, settings.deepseek_model, settings.force_deepseek_model)
        client = DeepSeekClient(deepseek_key, settings.deepseek_base_url)
        try:
            chat = await client.create_chat_completion(compact_request)
        except DeepSeekError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        response_request = {
            "model": compact_request["model"],
            "input": body,
            "tool_choice": "auto",
            "tools": [],
        }
        return JSONResponse(chat_completion_to_response(chat, response_request, compact_request["model"]))

    return app


def require_bridge_auth(settings: Settings, authorization: str | None) -> str:
    token = extract_bearer_token(authorization)
    if not settings.bridge_api_key:
        raise HTTPException(status_code=500, detail="DEEPSEEK_BRIDGE_API_KEY is not configured")
    if not token or token != settings.bridge_api_key:
        raise HTTPException(status_code=401, detail="Invalid bridge bearer token")
    return token


def resolve_deepseek_key(settings: Settings, incoming_key: str) -> str:
    if settings.deepseek_api_key:
        return settings.deepseek_api_key
    if settings.allow_incoming_key_as_deepseek_key:
        return incoming_key
    raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")


def build_compact_chat_request(body: dict[str, Any], model: str, force_model: bool = False) -> dict[str, Any]:
    compact_payload = json.dumps(body, ensure_ascii=False)
    if len(compact_payload) > 180_000:
        compact_payload = compact_payload[:180_000] + "\n...[truncated for compact prompt]..."

    return {
        "model": model if force_model else (body.get("model") or model),
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You compact Codex agent conversations. Produce a concise but complete state summary "
                    "that preserves user goals, decisions, files touched, tool results, unresolved issues, "
                    "and exact next steps. Do not invent facts."
                ),
            },
            {"role": "user", "content": compact_payload},
        ],
    }


app = create_app()
