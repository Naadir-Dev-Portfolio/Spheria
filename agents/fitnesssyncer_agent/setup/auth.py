"""
FitnessSyncer OAuth setup (one-time).

Creates/updates:
  <ESO_CREDS_DIR>/fitnesssyncer.json
"""

from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.fitnesssyncer.client import (
    CREDS_FILE,
    FitnessSyncerConfig,
    build_authorize_url,
    exchange_code_for_token,
)

DEFAULT_SCOPE = "source_read source_data_read destination_read destination_write"


def _mask(v: str) -> str:
    v = (v or "").strip()
    if len(v) < 8:
        return v
    return f"{v[:4]}...{v[-4:]}"


def _prompt(label: str, default: str = "") -> str:
    if default:
        raw = input(f"{label} [{default}]: ").strip()
        return raw or default
    return input(f"{label}: ").strip()


def main() -> int:
    print("\n" + "=" * 62)
    print("  FitnessSyncer OAuth Setup")
    print("=" * 62)
    print(f"  Credentials file: {CREDS_FILE}\n")

    existing = None
    if CREDS_FILE.exists():
        try:
            existing = FitnessSyncerConfig.load()
            print("Found existing config:")
            print(f"  client_id:    {_mask(existing.client_id)}")
            print(f"  redirect_uri: {existing.redirect_uri}")
            print()
        except Exception:
            existing = None

    client_id = _prompt("Client ID", existing.client_id if existing else "")
    client_secret = _prompt("Client Secret", existing.client_secret if existing else "")
    redirect_uri = _prompt("Redirect URI", existing.redirect_uri if existing else "")
    scope = DEFAULT_SCOPE

    if not client_id or not client_secret or not redirect_uri:
        print("Client ID, Client Secret and Redirect URI are required.")
        return 1

    print(f"Using scopes: {scope}")

    auth_url = build_authorize_url(
        client_id=client_id,
        redirect_uri=redirect_uri,
        scope=scope,
    )
    print("\nOpen this URL and approve your app:")
    print(auth_url)
    print("\nIf your app redirects to a URL containing ?code=..., copy that code here.")

    try:
        webbrowser.open(auth_url)
    except Exception:
        pass

    code = _prompt("Authorization code")
    if not code:
        print("No authorization code provided.")
        return 1

    token_payload = exchange_code_for_token(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        code=code,
    )

    cfg = FitnessSyncerConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        access_token=str(token_payload.get("access_token", "")),
        refresh_token=str(token_payload.get("refresh_token", "")),
    )
    expires_in = int(token_payload.get("expires_in", 0) or 0)
    if expires_in > 0:
        import time

        cfg.expires_at = int(time.time()) + expires_in
    cfg.save()

    print("\nSaved FitnessSyncer credentials and tokens.")
    print(f"File: {CREDS_FILE}")
    print("\nNow run:")
    print("  python agents/fitnesssyncer_agent/agent.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
