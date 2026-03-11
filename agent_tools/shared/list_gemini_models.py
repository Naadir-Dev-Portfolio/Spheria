"""
list_gemini_models.py
=====================
Lists all Gemini models available to your API key,
filtered to those that support generateContent (i.e. can be used for text generation).

Run from project root:
    python list_gemini_models.py
"""

import sys
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.shared.eso_config import get_creds_dir

_CREDS_DIR  = get_creds_dir()
_GEMINI_PATH = _CREDS_DIR / "gemini.json"

def load_key():
    with open(_GEMINI_PATH, encoding="utf-8") as f:
        return json.load(f).get("api_key", "")

try:
    import google.generativeai as genai
except ImportError:
    print("google-generativeai not installed. Run: pip install google-generativeai")
    sys.exit(1)

api_key = load_key()
if not api_key:
    print(f"No api_key found in {_GEMINI_PATH}")
    sys.exit(1)

genai.configure(api_key=api_key)

print("\nTesting Gemini models that support generateContent...\n")

working = []
blocked = []

for m in genai.list_models():
    if "generateContent" not in m.supported_generation_methods:
        continue
    # Skip obvious non-text / preview / specialist models
    name = m.name
    try:
        test_model = genai.GenerativeModel(name.replace("models/", ""))
        test_model.generate_content("Say OK", generation_config={"max_output_tokens": 5})
        working.append(name)
        print(f"  ✓ {name}")
    except Exception as e:
        err = str(e)[:80]
        blocked.append((name, err))
        print(f"  ✗ {name}  ({err})")

print(f"\n✓ Working: {len(working)}  ✗ Blocked: {len(blocked)}\n")
print("Use one of the working models above in agent.py")
