"""
spheria_state.py — Central state bridge for the Spheria orb
============================================================
Singleton that any code in ESO can use to change the orb's visual state
and push lines to its floating terminal.

Usage from agents/tools:
    from spheria.spheria_state import spheria_state
    spheria_state.set("thinking")
    spheria_state.log("Fetching calendar events...")
    spheria_state.set("idle")

If Spheria is not running (no Qt app, no orb), everything is a no-op.
Tools and agents never depend on this — it's fire-and-forget.

Valid states:
    idle, listening, thinking, searching, speaking, success, error, sleeping
"""

from __future__ import annotations

import sys
from typing import Optional, Callable, List


class SpheriaState:
    """
    Lightweight singleton that decouples ESO backend code from the Spheria UI.

    The orb widget registers its callbacks on startup. If no widget is running,
    set() and log() silently do nothing.
    """

    _instance: Optional["SpheriaState"] = None

    VALID_STATES = frozenset({
        "idle", "listening", "thinking", "searching",
        "speaking", "success", "error", "sleeping",
    })

    def __new__(cls) -> "SpheriaState":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._current = "idle"
            cls._instance._state_callbacks: List[Callable[[str], None]] = []
            cls._instance._log_callbacks: List[Callable[[str], None]] = []
        return cls._instance

    # ── State control ────────────────────────────────────────────────────────

    @property
    def current(self) -> str:
        return self._current

    def set(self, state: str) -> None:
        """
        Change the orb state. If the state is invalid, does nothing.
        Safe to call from any thread — callbacks are responsible for
        their own thread safety (the orb uses Qt signals internally).
        """
        state = state.lower().strip()
        if state not in self.VALID_STATES:
            return
        self._current = state
        for cb in self._state_callbacks:
            try:
                cb(state)
            except Exception:
                pass

    def log(self, message: str) -> None:
        """
        Push a line to the orb's floating terminal.
        Also prints to real stdout so agent output is never lost.
        """
        # Print to real stdout (not the TeeStdout that the orb installs)
        _real_print(message)
        for cb in self._log_callbacks:
            try:
                cb(message)
            except Exception:
                pass

    # ── Callback registration (called by the orb widget on startup) ──────────

    def on_state_change(self, callback: Callable[[str], None]) -> None:
        """Register a callback that fires when state changes."""
        if callback not in self._state_callbacks:
            self._state_callbacks.append(callback)

    def on_log(self, callback: Callable[[str], None]) -> None:
        """Register a callback that fires when a log line is pushed."""
        if callback not in self._log_callbacks:
            self._log_callbacks.append(callback)

    def remove_callbacks(self) -> None:
        """Clean up all callbacks (called when orb widget closes)."""
        self._state_callbacks.clear()
        self._log_callbacks.clear()


def _real_print(msg: str) -> None:
    """Print to the actual stdout, bypassing any TeeStdout wrapper."""
    out = sys.__stdout__
    if out is not None:
        try:
            out.write(msg + "\n")
            out.flush()
        except Exception:
            pass


# ── Module-level singleton ────────────────────────────────────────────────────
spheria_state = SpheriaState()


if __name__ == "__main__":
    # Quick standalone test
    print("SpheriaState standalone test")
    print(f"  Current state: {spheria_state.current}")

    spheria_state.on_state_change(lambda s: print(f"  [callback] State → {s}"))
    spheria_state.on_log(lambda m: print(f"  [callback] Log: {m}"))

    spheria_state.set("thinking")
    print(f"  Current state: {spheria_state.current}")

    spheria_state.log("Test log line")

    spheria_state.set("idle")
    print(f"  Current state: {spheria_state.current}")

    # Invalid state — should be ignored
    spheria_state.set("invalid_state")
    print(f"  Current state after invalid: {spheria_state.current}")

    print("  PASS — all good.")
