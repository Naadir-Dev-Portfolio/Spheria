"""
eso_models.py — Centralised LLM model configuration for ESO
============================================================
Single source of truth for every Gemini model name used across ESO.

When Google deprecates a model, update the string(s) here ONLY.
Every agent and tool imports from this file — nothing else needs changing.

No other ESO imports in this file — kept dependency-free so anything can
import it without risk of circular imports.

── HOW TO USE ───────────────────────────────────────────────────────────────
    from agent_tools.shared.eso_models import FLASH, CAPABLE

    # Use FLASH for everything by default:
    model = genai.GenerativeModel(FLASH)

    # Use CAPABLE for tasks where output quality matters more than speed
    # e.g. the main intel brief, complex scheduling logic:
    model = genai.GenerativeModel(CAPABLE)

── TIERS ────────────────────────────────────────────────────────────────────
    FLASH   → Fast, cheap, high rate limits. Default for all tasks.
              Article summaries, video summaries, food logging, task gen.

    CAPABLE → More powerful reasoning. Reserved for complex outputs where
              quality is worth the extra cost/latency.
              Currently unused — wire in when a task needs it.
              Good candidates: main intel brief, schedule planning.

── UPDATING MODELS ──────────────────────────────────────────────────────────
    1. Check available models:   python list_gemini_models.py
    2. Update the string below
    3. Done — all agents and tools pick it up automatically

    NOTE: On this account, gemini-2.0-flash and gemini-1.5-flash return 404
    ("not available to new users"). Always test a new model string with
    list_gemini_models.py before deploying.
─────────────────────────────────────────────────────────────────────────────
"""

# ── Model strings ─────────────────────────────────────────────────────────────

FLASH = "gemini-2.5-flash-lite"
"""Fast, cheap model. Default for all ESO tasks. Update here if deprecated."""

CAPABLE = "gemini-2.5-flash-lite"
"""Kept as an alias pointing to FLASH — both are now Flash Lite for cost control.
If you ever need a stronger model for a specific task, change this string here only.
Upgrade candidate: gemini-2.5-flash or gemini-2.5-pro when quality justifies the cost."""
