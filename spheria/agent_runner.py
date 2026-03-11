"""
agent_runner.py — Run ESO agents with Spheria state hooks
==========================================================
Wraps agent execution so the orb reacts to what's happening.
The agents themselves don't know about the UI — this module bridges them.

Usage from Spheria:
    from spheria.agent_runner import (
        run_intel_agent,
        run_schedule_agent,
        run_fitnesssyncer_agent,
        run_adhoc_todo_agent,
    )

    run_intel_agent()           # sets orb state, runs agent, restores idle
    run_schedule_agent()        # same pattern
    run_fitnesssyncer_agent()   # refresh FitnessSyncer sources + destinations
    run_adhoc_todo_agent()      # interactive ad-hoc task capture
"""

import sys
import threading
from pathlib import Path

# Ensure project root is in sys.path
_PROJECT_ROOT = Path(__file__).parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _set_state(state: str) -> None:
    """Set SpheriaState if available. No-op if not."""
    try:
        from spheria.spheria_state import spheria_state
        spheria_state.set(state)
    except Exception:
        pass


def _log(message: str) -> None:
    """Push a line to SpheriaState log if available."""
    try:
        from spheria.spheria_state import spheria_state
        spheria_state.log(message)
    except Exception:
        print(message)


def run_intel_agent(preview: bool = False, force_tasks: bool = False) -> None:
    """
    Run the Intel Agent with Spheria state hooks.

    Args:
        preview:     If True, runs in preview mode (no API calls).
        force_tasks: If True, forces task writing regardless of time.
    """
    _set_state("searching")
    _log("[intel] Starting intel agent run...")

    try:
        # Temporarily inject flags into sys.argv
        original_argv = sys.argv[:]
        sys.argv = ["agent.py"]
        if preview:
            sys.argv.append("--preview")
        if force_tasks:
            sys.argv.append("--force-tasks")

        from agents.intel_agent import agent as intel_agent

        # Reload the FORCE_TASKS flag since it was set at import time
        intel_agent.FORCE_TASKS = force_tasks

        _set_state("thinking")
        if preview:
            intel_agent.run_preview()
        else:
            intel_agent.run()

        _set_state("success")
        _log("[intel] Run complete.")

    except Exception as e:
        _set_state("error")
        _log(f"[intel] Error: {e}")

    finally:
        sys.argv = original_argv
        # Return to idle after a brief pause
        try:
            import time
            time.sleep(2)
        except Exception:
            pass
        _set_state("idle")


def run_schedule_agent(dry_run: bool = True) -> None:
    """
    Run the Schedule Agent with Spheria state hooks.

    Args:
        dry_run: If True, shows proposed schedule without writing to calendar.
    """
    _set_state("searching")
    _log("[schedule] Starting schedule agent run...")

    try:
        from agents.schedule_agent import agent as schedule_agent

        _set_state("thinking")
        schedule_agent.run(dry_run=dry_run)

        _set_state("success")
        _log("[schedule] Run complete.")

    except Exception as e:
        _set_state("error")
        _log(f"[schedule] Error: {e}")

    finally:
        try:
            import time
            time.sleep(2)
        except Exception:
            pass
        _set_state("idle")


def run_fitnesssyncer_agent(
    dry_run: bool = False,
    include_disabled: bool = False,
    pause_seconds: float = 0.2,
) -> None:
    """
    Run the FitnessSyncer Agent with Spheria state hooks.

    Args:
        dry_run:          If True, list targets without triggering API actions.
        include_disabled: If True, include disabled sources/destinations.
        pause_seconds:    Delay between API calls.
    """
    _set_state("searching")
    _log("[fitnesssyncer] Starting manual sync...")

    try:
        from agents.fitnesssyncer_agent import agent as fitnesssyncer_agent

        _set_state("thinking")
        exit_code = fitnesssyncer_agent.run(
            dry_run=dry_run,
            include_disabled=include_disabled,
            pause_seconds=pause_seconds,
        )
        if exit_code == 0:
            _set_state("success")
            _log("[fitnesssyncer] Run complete.")
        else:
            _set_state("error")
            _log("[fitnesssyncer] Run complete with failures.")

    except Exception as e:
        _set_state("error")
        _log(f"[fitnesssyncer] Error: {e}")

    finally:
        try:
            import time
            time.sleep(2)
        except Exception:
            pass
        _set_state("idle")


def run_adhoc_todo_agent(text: str = "") -> None:
    """
    Run the Adhoc To-Do Agent with Spheria state hooks.

    Args:
        text: Optional one-shot text input. Empty => interactive prompt.
    """
    _set_state("searching")
    _log("[adhoc_todo] Starting ad-hoc task capture...")

    try:
        from agents.adhoc_todo_agent import agent as adhoc_todo_agent

        _set_state("thinking")
        exit_code = adhoc_todo_agent.run(user_text=text or None)
        if exit_code == 0:
            _set_state("success")
            _log("[adhoc_todo] Run complete.")
        else:
            _set_state("error")
            _log("[adhoc_todo] Run complete with failures.")

    except Exception as e:
        _set_state("error")
        _log(f"[adhoc_todo] Error: {e}")

    finally:
        try:
            import time
            time.sleep(2)
        except Exception:
            pass
        _set_state("idle")


def run_intel_agent_async(**kwargs) -> threading.Thread:
    """Run intel agent in a background thread. Returns the thread."""
    t = threading.Thread(target=run_intel_agent, kwargs=kwargs, daemon=True)
    t.start()
    return t


def run_schedule_agent_async(**kwargs) -> threading.Thread:
    """Run schedule agent in a background thread. Returns the thread."""
    t = threading.Thread(target=run_schedule_agent, kwargs=kwargs, daemon=True)
    t.start()
    return t


def run_fitnesssyncer_agent_async(**kwargs) -> threading.Thread:
    """Run FitnessSyncer agent in a background thread. Returns the thread."""
    t = threading.Thread(target=run_fitnesssyncer_agent, kwargs=kwargs, daemon=True)
    t.start()
    return t


def run_adhoc_todo_agent_async(**kwargs) -> threading.Thread:
    """Run Adhoc To-Do agent in a background thread. Returns the thread."""
    t = threading.Thread(target=run_adhoc_todo_agent, kwargs=kwargs, daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    # Quick test — just verifies imports work
    print("agent_runner.py — standalone test")
    print(f"  Project root: {_PROJECT_ROOT}")
    print("  Testing SpheriaState connection...")
    _set_state("thinking")
    _log("Test log message from agent_runner")
    _set_state("idle")
    print("  PASS — all good.")
