"""Configuration — reads credentials from .env, falling back to ~/.claude/settings.json."""

import json
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


def _claude_settings() -> dict:
    try:
        return json.loads((Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


_settings = _claude_settings()

_warehouse = os.getenv("DATABRICKS_WAREHOUSE_ID", "").strip()
if not _warehouse:
    raise EnvironmentError(
        "Missing DATABRICKS_WAREHOUSE_ID.\n"
        "Add it to your .env file."
    )

WAREHOUSE_ID: str = _warehouse

# Pre-seed values for the sidebar Connect form. Empty string = user must type them.
DEFAULT_HOST: str = os.getenv("DATABRICKS_HOST", "").strip()
DEFAULT_TOKEN: str = os.getenv("DATABRICKS_TOKEN", "").strip()

# Anthropic API key — falls back to ~/.claude/settings.json apiKeyHelper.
def _claude_api_key() -> str:
    helper = _settings.get("apiKeyHelper", "")
    if helper.startswith("echo "):
        return helper[5:].strip()
    return ""

ANTHROPIC_API_KEY: str = (os.getenv("ANTHROPIC_API_KEY") or _claude_api_key()).strip()

# Proxy base URL — falls back to ~/.claude/settings.json env block.
ANTHROPIC_BASE_URL: str = (
    os.getenv("ANTHROPIC_BASE_URL")
    or _settings.get("env", {}).get("ANTHROPIC_BASE_URL", "")
).strip()
