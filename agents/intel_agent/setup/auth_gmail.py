"""
auth_gmail.py — One-time Gmail OAuth authentication for ESO Agent
=================================================================
Run this once to authorise Gmail access. Saves a token to your Creds folder.
After that, gmail.py refreshes the token silently — you never need to run this again.

Run:
    python agents/intel_agent/setup/auth_gmail.py
"""

import os
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.shared.eso_config import get_creds_dir
_CREDS_DIR        = get_creds_dir()
GMAIL_CREDS_PATH  = _CREDS_DIR / "gmail_credentials.json"
GMAIL_TOKEN_PATH  = _CREDS_DIR / "gmail_token.json"

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def main():
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError:
        print("\n✗ Missing dependencies. Run:")
        print("  pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib")
        sys.exit(1)

    print("\n" + "═" * 50)
    print("  ESO Agent — Gmail Authentication")
    print("═" * 50 + "\n")

    if not GMAIL_CREDS_PATH.exists():
        print(f"✗ gmail_credentials.json not found at:\n  {GMAIL_CREDS_PATH}")
        print("\nFollow GMAIL_SETUP.md to download it from Google Cloud Console.")
        sys.exit(1)

    # Check if we already have a valid token
    creds = None
    if GMAIL_TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(GMAIL_TOKEN_PATH), SCOPES)

    if creds and creds.valid:
        print("✓ Already authenticated — token is valid.")
        print(f"  Token stored at: {GMAIL_TOKEN_PATH}\n")
        return

    if creds and creds.expired and creds.refresh_token:
        print("Token expired — attempting silent refresh...")
        try:
            from google.auth.transport.requests import Request as _Request
            from google.auth.exceptions import RefreshError as _RefreshError
            creds.refresh(_Request())
            print("✓ Token refreshed silently.\n")
        except _RefreshError:
            print("Silent refresh failed (token revoked) — opening browser for fresh login...\n")
            creds = None  # fall through to browser flow below

    if creds is None or not creds.valid:
        print("Opening browser for Gmail authorisation...")
        print("Sign in with the Gmail account you want the agent to read.\n")
        flow = InstalledAppFlow.from_client_secrets_file(str(GMAIL_CREDS_PATH), SCOPES)
        creds = flow.run_local_server(port=0)

    # Save token
    with open(GMAIL_TOKEN_PATH, "w") as f:
        f.write(creds.to_json())

    print(f"\n✓ Gmail authenticated successfully.")
    print(f"  Token saved to: {GMAIL_TOKEN_PATH}")
    print("\nYou can now run the agent — Gmail will be included automatically.\n")


if __name__ == "__main__":
    main()
