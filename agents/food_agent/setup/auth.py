"""
auth.py — FatSecret OAuth 1.0a One-Time Setup
===============================================
Run this ONCE to authorise ESO to access your FatSecret diary.

What it does:
  1. Opens FatSecret's authorization page in your browser
  2. You log in and click Allow
  3. FatSecret shows you a PIN
  4. You paste the PIN here
  5. Your access token is saved to Creds/fatsecret_token.json

After this, you never need to run it again (tokens don't expire).

Run:
    python agents/food_agent/setup/auth.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.food.fatsecret import run_auth

if __name__ == "__main__":
    print("\n  Make sure you have fatsecret.txt in your Creds folder with:")
    print("    Client ID: <your consumer key>")
    print("    Client Secret: <your consumer secret>\n")
    run_auth()
