"""Runtime settings. The CRM token is read from the environment and never logged."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_BASE = os.environ.get(
    "BH_SITE_BASE", "https://analyst-assessment-production.up.railway.app"
).rstrip("/")
API_BASE = f"{SITE_BASE}/api/v1"
DB_PATH = Path(os.environ.get("BH_DB_PATH", ROOT / "data" / "state.db"))
CRM_FIXTURE = os.environ.get("BH_CRM_FIXTURE", "")
BELLHAVEN_PARENT_MARKERS = ("bellhaven", "parent")
PAGE_SIZE = 50  # documented maximum


def load_env_file(path: Path | None = None) -> None:
    """Load KEY=VALUE lines into the environment without overriding existing vars."""
    path = path or (ROOT / ".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, value = line.split("=", 1)
        value = value.strip().strip("'").strip('"')
        os.environ.setdefault(key.strip(), value)


def api_token() -> str:
    load_env_file()
    token = (
        os.environ.get("CLIPBOARD_CRM_TOKEN")
        or os.environ.get("BH_API_TOKEN")
        or os.environ.get("CRM_API_TOKEN")
        or ""
    )
    token = token.strip()
    if not token:
        raise RuntimeError(
            "CLIPBOARD_CRM_TOKEN is not set. Put it in .env or export it in the shell. "
            "The pipeline will not call the CRM without it."
        )
    return token


def token_configured() -> bool:
    load_env_file()
    return bool(
        (
            os.environ.get("CLIPBOARD_CRM_TOKEN")
            or os.environ.get("BH_API_TOKEN")
            or os.environ.get("CRM_API_TOKEN")
            or ""
        ).strip()
    )
