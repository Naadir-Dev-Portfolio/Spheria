#!/usr/bin/env python3
"""
test_agent/agent.py — Orb stdout smoke-test
============================================
Prints numbered lines to stdout so you can confirm the orb terminal
is receiving subprocess output.  No API calls, no credentials needed.

Run directly:
    python agents/test_agent/agent.py

Or say "run test agent" in Spheria.
"""

import sys
import time

LINES = [
    "ESO Test Agent starting...",
    "Line 1 — hello from subprocess stdout",
    "Line 2 — still going...",
    "Line 3 — orb terminal check",
    "Line 4 — flush working?",
    "Line 5 — half way there",
    "Line 6 — looking good (hopefully)",
    "Line 7 — almost done",
    "Line 8 — one more after this",
    "Line 9 — last data line",
    "Test complete. If you see all 10 lines, stdout is wired correctly.",
]

def run():
    for msg in LINES:
        print(msg)
        sys.stdout.flush()   # force unbuffered write through the pipe
        time.sleep(0.4)
    sys.stdout.flush()

if __name__ == "__main__":
    run()
