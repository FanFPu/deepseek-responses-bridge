from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_dotenv(path: Path | None = None) -> None:
    env_path = path or PROJECT_ROOT / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    bridge_api_key: str
    deepseek_api_key: str | None
    deepseek_base_url: str
    deepseek_model: str
    force_deepseek_model: bool
    host: str
    port: int
    allow_incoming_key_as_deepseek_key: bool

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            bridge_api_key=os.getenv("DEEPSEEK_BRIDGE_API_KEY", ""),
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY") or None,
            deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").rstrip("/"),
            deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro"),
            force_deepseek_model=env_bool("DEEPSEEK_FORCE_MODEL", True),
            host=os.getenv("BRIDGE_HOST", "127.0.0.1"),
            port=int(os.getenv("BRIDGE_PORT", "8787")),
            allow_incoming_key_as_deepseek_key=env_bool("ALLOW_INCOMING_KEY_AS_DEEPSEEK_KEY", False),
        )
