"""
FitnessSyncer Agent
-------------------
Manual trigger for FitnessSyncer:
1) List all cloud sources and refresh them one-by-one
2) Then list all destinations and execute them one-by-one
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.fitnesssyncer.client import FitnessSyncerClient, FitnessSyncerError


def _print_summary(summary: dict) -> None:
    print("\n" + "=" * 58)
    print("  FitnessSyncer manual sync complete")
    print("=" * 58)
    print(
        f"  Sources      : {summary['sources_targeted']} targeted "
        f"(ok={summary['sources_refreshed']}, pending={summary['sources_pending']}, "
        f"failed={len(summary['sources_failed'])})"
    )
    print(
        f"  Destinations : {summary['destinations_targeted']} targeted "
        f"(ok={summary['destinations_executed']}, pending={summary['destinations_pending']}, "
        f"failed={len(summary['destinations_failed'])})"
    )

    if summary["sources_failed"]:
        print("\n  Source failures:")
        for f in summary["sources_failed"]:
            print(f"    - {f.get('name', f.get('id', '?'))}: {f.get('error', '?')}")

    if summary["destinations_failed"]:
        print("\n  Destination failures:")
        for f in summary["destinations_failed"]:
            print(f"    - {f.get('name', f.get('id', '?'))}: {f.get('error', '?')}")

    print("\n  Raw JSON summary:")
    print(json.dumps(summary, indent=2))
    print()


def run(dry_run: bool = False, include_disabled: bool = False, pause_seconds: float = 0.2) -> int:
    print("\n" + "=" * 58)
    print("  FitnessSyncer Agent")
    print(f"  Mode: {'DRY RUN' if dry_run else 'LIVE'}")
    print("=" * 58)
    print("  Step 1/2: Refreshing cloud sources one-by-one...")
    print("  Step 2/2: Executing destinations one-by-one (after sources)...")

    client = FitnessSyncerClient()
    summary = client.run_manual_sync(
        only_enabled=not include_disabled,
        dry_run=dry_run,
        pause_seconds=pause_seconds,
    )
    _print_summary(summary)

    has_failures = bool(summary["sources_failed"] or summary["destinations_failed"])
    return 1 if has_failures else 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run FitnessSyncer manual refresh cycle.")
    p.add_argument("--dry-run", action="store_true", help="List targets but do not call refresh/execute endpoints.")
    p.add_argument(
        "--include-disabled",
        action="store_true",
        help="Include disabled sources/destinations (default: enabled only).",
    )
    p.add_argument(
        "--pause-seconds",
        type=float,
        default=0.2,
        help="Pause between API calls (default: 0.2).",
    )
    return p.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    try:
        raise SystemExit(
            run(
                dry_run=args.dry_run,
                include_disabled=args.include_disabled,
                pause_seconds=args.pause_seconds,
            )
        )
    except FitnessSyncerError as exc:
        print(f"\n[FitnessSyncer] Setup/API error: {exc}")
        print("Run setup if needed: python agents/fitnesssyncer_agent/setup/auth.py")
        raise SystemExit(2)
    except KeyboardInterrupt:
        print("\n[FitnessSyncer] Cancelled.")
        raise SystemExit(130)
