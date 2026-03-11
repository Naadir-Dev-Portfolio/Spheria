"""
gemini_client.py — Shared Gemini client for ESO
================================================
Single place to configure the Gemini model, API key, and model name.
Import this instead of initialising Gemini independently in each tool/agent.

Usage:
    from agent_tools.shared.gemini_client import get_model, load_api_key

    model = get_model()                        # uses gemini.json
    model = get_model(api_key="sk-...")        # injectable key
    key   = load_api_key()                     # just the key string
"""

import json
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from agent_tools.shared.eso_config import get_creds_dir
from agent_tools.shared.eso_models import FLASH, CAPABLE  # noqa: F401 — re-exported for callers

_CREDS_DIR   = get_creds_dir()
_GEMINI_PATH = _CREDS_DIR / "gemini.json"

# Model names — defined in eso_models.py, imported here for convenience.
# To change a model, edit eso_models.py only.
MODEL_NAME = FLASH   # default used by get_model()


def load_api_key(api_key: str | None = None) -> str:
    """
    Return a Gemini API key.
    If api_key is provided, return it directly.
    Otherwise load from gemini.json in the credentials directory.
    """
    if api_key:
        return api_key
    if not _GEMINI_PATH.exists():
        raise RuntimeError(
            f"gemini.json not found at {_GEMINI_PATH}\n"
            'Create it with: {"api_key": "your-key-here"}'
        )
    with open(_GEMINI_PATH, encoding="utf-8") as f:
        return json.load(f).get("api_key", "")


def get_model(api_key: str | None = None, model_name: str | None = None):
    """
    Return a configured Gemini GenerativeModel instance.

    Args:
        api_key:    Optional — if None, loads from gemini.json
        model_name: Optional — if None, uses MODEL_NAME constant above

    Example:
        model = get_model()
        response = model.generate_content("hello")
    """
    try:
        import google.generativeai as genai
    except ImportError:
        raise RuntimeError(
            "google-generativeai not installed.\n"
            "Run: pip install google-generativeai"
        )

    key = load_api_key(api_key)
    genai.configure(api_key=key)
    return genai.GenerativeModel(model_name or MODEL_NAME)
