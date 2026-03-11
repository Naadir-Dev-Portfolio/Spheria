# spheria/ — The Spheria UI layer for ESO
#
# Primary entry point:
#   widget_spheria.py     — main chat widget; auto-launches the orb at startup
#
# Supporting modules:
#   widget_spheria_orb.py — standalone orb window with OrbBackend, TeeStdout (launched by widget_spheria.py)
#   spheria_state.py      — singleton state bridge (any code can set orb state)
#   agent_runner.py       — wraps agent runs with SpheriaState hooks
#   server.py             — optional FastAPI local server for mobile bridge
