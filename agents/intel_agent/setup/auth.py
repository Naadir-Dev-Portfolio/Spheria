"""
auth.py — One-time authentication setup for ESO Agent
======================================================
Run this ONCE to authenticate with your Microsoft account.
After this, the agent handles token refresh automatically.

Run: python agents/intel_agent/setup/auth.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(ROOT))

# Credentials path is centralized in eso_config.py so setup scripts and runtime
# tools always read/write the same token cache location.
from agent_tools.shared.eso_config import get_creds_dir
_CREDS_DIR = get_creds_dir()
CREDS_PATH = _CREDS_DIR / "credentials.json"
CACHE_PATH = _CREDS_DIR / "token_cache.bin"

def load_credentials():
    if not CREDS_PATH.exists():
        print("[ERROR] credentials.json not found.")
        print(f"        Expected at: {CREDS_PATH}")
        sys.exit(1)

    with open(CREDS_PATH) as f:
        creds = json.load(f)

    if creds.get("client_id") == "PASTE_YOUR_CLIENT_ID_HERE":
        print("[ERROR] You haven't filled in your Client ID yet.")
        print(f"        Open: {CREDS_PATH}")
        print("        and paste your Azure App Client ID.")
        print("        See AZURE_SETUP.md for instructions.")
        sys.exit(1)

    return creds

def run_auth():
    try:
        import msal
    except ImportError:
        print("[ERROR] msal not installed. Run: pip install msal")
        sys.exit(1)

    creds = load_credentials()
    client_id = creds["client_id"]
    tenant_id = creds.get("tenant_id", "consumers")
    authority = f"https://login.microsoftonline.com/{tenant_id}"

    scopes = [
        "Tasks.ReadWrite",
        "Mail.Read",
        "Mail.Send",
        "Calendars.ReadWrite",   # upgraded from Calendars.Read — enables create_event()
    ]

    # Set up token cache (persists auth between runs)
    cache = msal.SerializableTokenCache()
    if CACHE_PATH.exists():
        cache.deserialize(CACHE_PATH.read_text())

    app = msal.PublicClientApplication(
        client_id,
        authority=authority,
        token_cache=cache,
    )

    # Check if we already have a valid token
    accounts = app.get_accounts()
    if accounts:
        result = app.acquire_token_silent(scopes, account=accounts[0])
        if result and "access_token" in result:
            print("✓ Already authenticated. Token is valid.")
            print(f"  Signed in as: {accounts[0].get('username', 'unknown')}")
            _save_cache(cache)
            return result["access_token"]

    # Device code flow — works without a browser redirect
    print("\n🔐 ESO Agent — Microsoft Authentication")
    print("=" * 45)

    flow = app.initiate_device_flow(scopes=scopes)

    if "user_code" not in flow:
        print(f"[ERROR] Failed to start auth flow: {flow.get('error_description')}")
        sys.exit(1)

    print(f"\n  1. Open this URL in your browser:")
    print(f"     {flow['verification_uri']}")
    print(f"\n  2. Enter this code: {flow['user_code']}")
    print(f"\n  3. Sign in with your Microsoft account")
    print(f"\nWaiting for you to sign in", end="", flush=True)

    result = app.acquire_token_by_device_flow(flow)

    if "access_token" not in result:
        print(f"\n[ERROR] Authentication failed: {result.get('error_description', 'Unknown error')}")
        sys.exit(1)

    _save_cache(cache)

    print(f"\n\n✓ Authentication successful!")
    print(f"  Token saved to: {CACHE_PATH}")
    print(f"\nYou can now run:")
    print(f"  python agents/intel_agent/setup/test_connection.py")
    return result["access_token"]

def _save_cache(cache):
    if cache.has_state_changed:
        CACHE_PATH.write_text(cache.serialize())

if __name__ == "__main__":
    run_auth()
