# DeepSeek Responses Bridge

Local bridge for using DeepSeek V4 from Codex through an OpenAI Responses-compatible endpoint. It is designed to be registered as a Codex provider in CC-Switch.

## How it works

Codex currently expects an OpenAI-style Responses API provider. DeepSeek V4 exposes a Chat Completions API instead, so this project runs a local adapter at `127.0.0.1:8787`.

Request flow:

1. Codex or CC-Switch sends a Responses request to `http://127.0.0.1:8787/v1/responses`.
2. The bridge verifies `DEEPSEEK_BRIDGE_API_KEY`, so random local callers cannot use it accidentally.
3. The bridge converts Responses input, instructions, tools, function calls, and tool outputs into DeepSeek `/chat/completions` messages.
4. DeepSeek returns text, reasoning, or tool calls.
5. The bridge converts the result back into Responses objects or streaming SSE events for Codex.

The bridge can force every upstream request to `DEEPSEEK_MODEL`, so CC-Switch or Codex model names like `gpt-5.1-codex` do not leak through to DeepSeek.

## Start

```bash
cd /Users/fanfengpu/Documents/Codex/deepseek-responses-bridge
python3 scripts/register_ccswitch.py
```

Put your real DeepSeek key in `.env`:

```bash
DEEPSEEK_API_KEY=sk-...
```

Run the local bridge:

```bash
scripts/start_bridge.sh
```

Or keep it running in the background with launchd:

```bash
scripts/install_launch_agent.sh
```

The launchd installer copies a runtime copy to `~/.cc-switch/deepseek-responses-bridge-runtime` because macOS may block background services from running directly under `~/Documents`.

Health check:

```bash
curl http://127.0.0.1:8787/healthz
```

After registration, open CC-Switch and switch Codex to `DeepSeek V4 Bridge`.

## Environment

Create `.env` from `.env.example`:

```bash
DEEPSEEK_BRIDGE_API_KEY=replace-with-local-bridge-token
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-v4-pro
DEEPSEEK_FORCE_MODEL=true
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
BRIDGE_HOST=127.0.0.1
BRIDGE_PORT=8787
```

`DEEPSEEK_FORCE_MODEL=true` is recommended for CC-Switch because provider checks may send a Codex model name that DeepSeek does not know.

## Test

```bash
PYTHONPATH= .venv/bin/python -m pytest -q
```

## Notes

- Codex talks to `http://127.0.0.1:8787/v1/responses`.
- The bridge talks to `https://api.deepseek.com/v1/chat/completions`.
- `DEEPSEEK_BRIDGE_API_KEY` protects the local endpoint from accidental outside use.
- `DEEPSEEK_API_KEY` is the real outbound DeepSeek key.
- `/v1/responses/compact` is best-effort summary compaction. It does not fabricate OpenAI `encrypted_content`.
