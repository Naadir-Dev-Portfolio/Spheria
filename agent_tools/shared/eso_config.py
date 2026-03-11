"""
eso_config.py — Central configuration loader for ESO
======================================================
Single place to change the credentials directory path.

When you move your Creds folder (new machine, new location), just edit
config.json in the ESO root folder — that's it. All tools and agents
pick it up automatically.

Priority order (highest first):
  1. ESO_CREDS_DIR environment variable  — GitHub Actions, CI, custom overrides
  2. config.json in the ESO root folder  — your normal local installation
  3. Hardcoded fallback                  — spheria_credentials folder

Usage in any tool or agent:
    from agent_tools.shared.eso_config import get_creds_dir
    _CREDS_DIR = get_creds_dir()
"""

import json
import os
from pathlib import Path

# ESO root is 3 levels up from tools/shared/eso_config.py
_ESO_ROOT    = Path(__file__).parent.parent.parent
_CONFIG_PATH = _ESO_ROOT / "config.json"
_FALLBACK    = r"C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\keys\spheria_credentials"


def get_creds_dir() -> Path:
    """
    Return the credentials directory as a Path object.

    Priority: ESO_CREDS_DIR env var > config.json creds_dir > hardcoded fallback.
    """
    # 1. Environment variable — highest priority (GitHub Actions, custom setups)
    env_val = os.environ.get("ESO_CREDS_DIR")
    if env_val:
        return Path(env_val)

    # 2. config.json in ESO root
    if _CONFIG_PATH.exists():
        try:
            with open(_CONFIG_PATH, encoding="utf-8") as f:
                cfg = json.load(f)
            creds = cfg.get("creds_dir")
            if creds:
                return Path(creds)
        except Exception:
            pass  # malformed config — fall through to default

    # 3. Hardcoded fallback
    return Path(_FALLBACK)
