"""
windows_toast.py — Windows toast notification tool for ESO
===========================================================
Fires a Windows system tray notification using winotify.
Called by the intel agent when Gemini returns alerts.

Main function:
    show_alerts(alerts: list[dict]) -> None

Each alert dict:
    {
        "title":   "Short alert title (shown in bold)",
        "message": "One sentence detail"
    }

Install dependency:
    pip install winotify

Notes:
- winotify only works on Windows 10/11. On other platforms,
  alerts are printed to the terminal instead (graceful fallback).
- Notifications are non-blocking — agent continues immediately.
- Duration "short" = 7 seconds, "long" = 25 seconds.
"""

import sys
from pathlib import Path

# ─── CONFIG ───────────────────────────────────────────────────────────────────

APP_ID       = "ESO Intel Agent"
ICON_PATH    = ""          # Optional: absolute path to a .png icon file
DURATION     = "short"     # "short" (7s) or "long" (25s)
MAX_ALERTS   = 5           # Cap to avoid notification spam


# ─── MAIN FUNCTION ────────────────────────────────────────────────────────────

def show_alerts(alerts: list[dict]) -> None:
    """
    Fire a Windows toast notification for each alert.

    Args:
        alerts: List of dicts, each with "title" and "message" keys.

    Falls back to terminal print if winotify is unavailable or not on Windows.
    """
    if not alerts:
        return

    # Cap at MAX_ALERTS to prevent notification floods
    capped = alerts[:MAX_ALERTS]
    if len(alerts) > MAX_ALERTS:
        print(f"  ⚠ {len(alerts)} alerts — showing first {MAX_ALERTS} only")

    if sys.platform != "win32":
        _print_fallback(capped)
        return

    try:
        from winotify import Notification
    except ImportError:
        print("  ⚠ winotify not installed — printing alerts to terminal instead")
        print("  Install with: pip install winotify")
        _print_fallback(capped)
        return

    fired = 0
    for alert in capped:
        title   = alert.get("title",   "ESO Alert")
        message = alert.get("message", "")

        try:
            toast = Notification(
                app_id   = APP_ID,
                title    = title,
                msg      = message,
                duration = DURATION,
                icon     = ICON_PATH,
            )
            toast.show()
            fired += 1
            print(f"  🔔 Alert fired: {title}")

        except Exception as e:
            print(f"  ⚠ Toast failed for '{title}': {e}")
            print(f"     {message}")

    if fired:
        print(f"  ✓ {fired} notification(s) sent to system tray\n")


def show_single(title: str, message: str, duration: str = DURATION) -> None:
    """
    Convenience wrapper for firing a single notification.

    Args:
        title:    Bold header text in the notification.
        message:  Body text.
        duration: "short" or "long".
    """
    show_alerts([{"title": title, "message": message}])


# ─── FALLBACK ─────────────────────────────────────────────────────────────────

def _print_fallback(alerts: list[dict]) -> None:
    """Print alerts to terminal when toast is unavailable."""
    print("\n  ── ALERTS (toast unavailable — printed instead) ──")
    for alert in alerts:
        print(f"  🔔 {alert.get('title', '')}")
        if alert.get("message"):
            print(f"     {alert['message']}")
    print()


# ─── QUICK TEST ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n🔔 windows_toast.py — Quick Test")
    print("=" * 40)

    test_alerts = [
        {
            "title":   "BTC on-chain signal — MVRV approaching bottom zone",
            "message": "MVRV Z-Score at 0.8. Historically within 2 weeks of cycle bottom."
        },
        {
            "title":   "LISA policy change — check before end of tax year",
            "message": "Potential rule change to LISA withdrawal penalties announced in budget."
        },
    ]

    print(f"Firing {len(test_alerts)} test alert(s)...\n")
    show_alerts(test_alerts)
    print("Test complete.")
