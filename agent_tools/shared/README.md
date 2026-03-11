# agent_tools/shared

Shared utilities used across all ESO tools and agents.

---

## Files

| File | Purpose |
|------|---------|
| `eso_config.py` | Central configuration — credentials directory path |
| `gemini_client.py` | Shared Gemini client — single place to set model and API key |
| `list_gemini_models.py` | Test which Gemini models are available on your API key |

---

## eso_config.py

The single source of truth for the credentials directory path. All tools and agents import `get_creds_dir()` from here instead of hardcoding the path.

```python
from tools.shared.eso_config import get_creds_dir
_CREDS_DIR = get_creds_dir()
```

**Priority order:**
1. `ESO_CREDS_DIR` environment variable — for GitHub Actions, custom setups
2. `config.json` in the ESO root folder — your normal local installation
3. Hardcoded fallback: `C:\Users\Studio\Desktop\Creds`

**To change your credentials location:** edit `config.json` in the ESO root:

```json
{
    "creds_dir": "C:\\Users\\YourName\\Documents\\ESO_Creds"
}
```

That's the only file you need to change — all tools pick it up automatically.

---

## gemini_client.py

Shared Gemini model setup. Import this instead of initialising Gemini independently in each tool.

```python
from tools.shared.gemini_client import get_model, load_api_key

# Get a ready-to-use GenerativeModel instance
model = get_model()
response = model.generate_content("your prompt here")

# Just the API key string
key = load_api_key()

# Override model for a specific call
model = get_model(model_name="gemini-2.5-flash-lite")
```

**Changing the model for all tools at once:** edit `MODEL_NAME` at the top of this file:

```python
MODEL_NAME = "gemini-2.0-flash"
```

Change it here and it propagates to every tool that uses `get_model()`. Currently `news_feeds.py` and `youtube.py` use this shared client. The food agent uses its own direct key load (still reads from the same `gemini.json`).

**Current model as of Feb 2026:** `gemini-2.0-flash`. The food agent uses `gemini-2.5-flash-lite` (cheapest available) — configured in `agents/food_agent/agent.py`.

---

## list_gemini_models.py

Utility to test which Gemini models your API key can actually call. Useful when a model returns 404 "not available to new users".

```bash
python agent_tools/shared/list_gemini_models.py
```

Prints each model name and whether it responds successfully. Use this to find available models when the documented ones aren't working.

---

## How It Fits Into ESO

```
agent_tools/shared/eso_config.py
    ← imported by: ALL tools and agents that need credentials

agent_tools/shared/gemini_client.py
    ← imported by: news_feeds.py, youtube.py
    ← available to: any new tool/agent

agent_tools/shared/list_gemini_models.py
    ← run manually when debugging Gemini availability
```

---

## Credentials

| File | Purpose |
|------|---------|
| `Creds/gemini.json` | `{"api_key": "..."}` — Gemini API key |
| `config.json` | ESO root — `{"creds_dir": "..."}` — path to the Creds folder |
