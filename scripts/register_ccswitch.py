#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import secrets
import shutil
import sqlite3
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path.home() / ".cc-switch" / "cc-switch.db"
DEFAULT_CODEX_CONFIG = Path.home() / ".codex" / "config.toml"
PROVIDER_ID = "codex-deepseek-v4-bridge"
MODEL_PROVIDER_ID = "deepseek_responses_bridge"


def main() -> int:
    parser = argparse.ArgumentParser(description="Register DeepSeek Responses Bridge in CC-Switch.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--codex-config", type=Path, default=DEFAULT_CODEX_CONFIG)
    parser.add_argument("--make-current", action="store_true", help="Set this provider as current Codex provider in CC-Switch.")
    args = parser.parse_args()

    if not args.db.exists():
        raise SystemExit(f"CC-Switch database not found: {args.db}")

    env_path = ROOT / ".env"
    bridge_key = ensure_env(env_path)
    config = build_codex_config(args.codex_config)
    settings_config = json.dumps(
        {"config": config, "auth": {"OPENAI_API_KEY": bridge_key}},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    now_ms = int(time.time() * 1000)

    backup_dir = args.db.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_path = backup_dir / f"db_backup_before_deepseek_bridge_{time.strftime('%Y%m%d_%H%M%S')}.db"
    shutil.copy2(args.db, backup_path)

    con = sqlite3.connect(args.db)
    try:
        con.execute("pragma foreign_keys=on")
        if args.make_current:
            con.execute("update providers set is_current=0 where app_type='codex'")

        sort_index = con.execute(
            "select coalesce(max(sort_index), 0) + 1 from providers where app_type='codex'"
        ).fetchone()[0]

        con.execute(
            """
            insert into providers (
                id, app_type, name, settings_config, website_url, category, created_at,
                sort_index, notes, icon, icon_color, meta, is_current, in_failover_queue,
                cost_multiplier, provider_type
            )
            values (?, 'codex', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '1.0', ?)
            on conflict(id, app_type) do update set
                name=excluded.name,
                settings_config=excluded.settings_config,
                website_url=excluded.website_url,
                category=excluded.category,
                notes=excluded.notes,
                icon=excluded.icon,
                icon_color=excluded.icon_color,
                meta=excluded.meta,
                is_current=case when ? then 1 else providers.is_current end,
                provider_type=excluded.provider_type
            """,
            (
                PROVIDER_ID,
                "DeepSeek V4 Bridge",
                settings_config,
                "https://platform.deepseek.com",
                "Local bridge",
                now_ms,
                sort_index,
                "Local OpenAI Responses-compatible bridge for Codex through DeepSeek /chat/completions.",
                "server",
                "#2563eb",
                json.dumps({"commonConfigEnabled": False, "endpointAutoSelect": True}, separators=(",", ":")),
                1 if args.make_current else 0,
                "openai-compatible",
                1 if args.make_current else 0,
            ),
        )

        con.execute(
            "delete from provider_endpoints where provider_id=? and app_type='codex'",
            (PROVIDER_ID,),
        )
        con.execute(
            """
            insert into provider_endpoints(provider_id, app_type, url, added_at)
            values (?, 'codex', 'http://127.0.0.1:8787/v1', ?)
            """,
            (PROVIDER_ID, now_ms),
        )
        con.execute(
            """
            insert into provider_health(provider_id, app_type, is_healthy, updated_at)
            values (?, 'codex', 1, datetime('now'))
            on conflict(provider_id, app_type) do update set
                is_healthy=1,
                last_error=null,
                updated_at=datetime('now')
            """,
            (PROVIDER_ID,),
        )
        if args.make_current:
            update_settings_current_provider(con)
        con.commit()
    finally:
        con.close()

    print(f"Registered CC-Switch provider: {PROVIDER_ID}")
    print(f"Database backup: {backup_path}")
    print(f"Bridge env: {env_path}")
    return 0


def ensure_env(path: Path) -> str:
    existing = {}
    lines: list[str] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            lines.append(line)
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                existing[key.strip()] = value.strip().strip('"').strip("'")

    bridge_key = existing.get("DEEPSEEK_BRIDGE_API_KEY") or f"dsbridge_{secrets.token_urlsafe(32)}"
    if "DEEPSEEK_BRIDGE_API_KEY" not in existing:
        lines.append(f"DEEPSEEK_BRIDGE_API_KEY={bridge_key}")
    if "DEEPSEEK_API_KEY" not in existing:
        lines.append("DEEPSEEK_API_KEY=")
    if "DEEPSEEK_MODEL" not in existing:
        lines.append("DEEPSEEK_MODEL=deepseek-v4-pro")
    if "DEEPSEEK_BASE_URL" not in existing:
        lines.append("DEEPSEEK_BASE_URL=https://api.deepseek.com/v1")
    if "BRIDGE_HOST" not in existing:
        lines.append("BRIDGE_HOST=127.0.0.1")
    if "BRIDGE_PORT" not in existing:
        lines.append("BRIDGE_PORT=8787")

    path.write_text("\n".join(line for line in lines if line is not None).strip() + "\n", encoding="utf-8")
    path.chmod(0o600)
    return bridge_key


def build_codex_config(current_config_path: Path) -> str:
    prefix = f'''model_provider = "{MODEL_PROVIDER_ID}"
model = "deepseek-v4-pro"
disable_response_storage = true
model_reasoning_effort = "high"
model_context_window = 128000
model_auto_compact_token_limit = 90000
model_supports_reasoning_summaries = false

[model_providers.{MODEL_PROVIDER_ID}]
name = "DeepSeek V4 via local Responses bridge"
base_url = "http://127.0.0.1:8787/v1"
wire_api = "responses"
requires_openai_auth = true
supports_websockets = false
request_max_retries = 2
stream_max_retries = 1
stream_idle_timeout_ms = 600000
'''
    body = strip_provider_top_level_keys(current_config_path.read_text(encoding="utf-8") if current_config_path.exists() else "")
    return prefix.rstrip() + "\n\n" + body.strip() + "\n"


def strip_provider_top_level_keys(config: str) -> str:
    blocked = {
        "model",
        "base_url",
        "model_provider",
        "disable_response_storage",
        "model_reasoning_effort",
        "model_context_window",
        "model_auto_compact_token_limit",
        "model_supports_reasoning_summaries",
    }
    output: list[str] = []
    in_top_level = True
    for line in config.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_top_level = False
        if in_top_level and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in blocked:
                continue
        output.append(line)
    return "\n".join(output)


def update_settings_current_provider(con: sqlite3.Connection) -> None:
    row = con.execute("select value from settings where key='currentProviderCodex'").fetchone()
    if row:
        con.execute("update settings set value=? where key='currentProviderCodex'", (PROVIDER_ID,))
    else:
        con.execute("insert into settings(key, value) values ('currentProviderCodex', ?)", (PROVIDER_ID,))

    settings_path = Path.home() / ".cc-switch" / "settings.json"
    if settings_path.exists():
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        data["currentProviderCodex"] = PROVIDER_ID
        settings_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
