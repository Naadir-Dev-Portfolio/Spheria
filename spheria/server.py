"""
server.py — Spheria Local FastAPI Server (stub)
================================================
Optional local HTTP server for mobile app connectivity.
Disabled by default — toggled on/off via the ServerDot widget.

Endpoints (all prefixed /api):
  POST /api/query              → send a natural-language query to Spheria
  POST /api/trigger/{agent}   → trigger a named agent (intel, schedule, food, fitnesssyncer, adhoc_todo)
  GET  /api/status             → health check / current orb state
  WS   /api/stream             → WebSocket for streaming orb terminal output

Run standalone (for testing):
    uvicorn spheria.server:app --host 0.0.0.0 --port 8765 --reload

Usage from SpheriaWidget (via ServerDot):
    from spheria.server import start_server, stop_server
    thread = start_server()   # starts in daemon thread
    stop_server()             # graceful shutdown

Dependencies:
    pip install fastapi uvicorn
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

# ── FastAPI (optional dependency) ─────────────────────────────────────────────
try:
    from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
    import uvicorn
    HAVE_FASTAPI = True
except ImportError:
    HAVE_FASTAPI = False

# ── Server config ─────────────────────────────────────────────────────────────

HOST = "0.0.0.0"
PORT = 8765

_server_thread: threading.Thread | None = None
_server_instance = None  # uvicorn.Server instance


# ── Build the FastAPI app ──────────────────────────────────────────────────────

def _build_app():
    if not HAVE_FASTAPI:
        raise ImportError(
            "FastAPI / uvicorn not installed. "
            "Run: pip install fastapi uvicorn"
        )

    app = FastAPI(
        title="Spheria Local Server",
        description="ESO mobile bridge — allows React Native app to query Spheria.",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Pydantic models ───────────────────────────────────────────────────────

    class QueryRequest(BaseModel):
        text: str

    class TriggerRequest(BaseModel):
        dry_run: bool = True       # for schedule agent
        preview: bool = False      # for intel agent
        force_tasks: bool = False  # for intel agent

    # ── Routes ────────────────────────────────────────────────────────────────

    @app.get("/api/status")
    def status():
        """Health check."""
        try:
            from spheria.spheria_state import spheria_state
            current = spheria_state.current_state()
        except Exception:
            current = "unknown"
        return {"status": "ok", "orb_state": current}

    @app.post("/api/query")
    def query(req: QueryRequest):
        """
        Send a natural-language query to Spheria.
        Returns the agent's text response.

        Note: This is a synchronous stub — a full implementation would
        route through the Gemini function-calling pipeline and return
        the result. For now it echoes the query back for integration testing.
        """
        if not req.text.strip():
            raise HTTPException(status_code=400, detail="Empty query.")
        # Stub response — wire to SpheriaWidget._process_query in a future session.
        return {"response": f"[server stub] received: {req.text}"}

    @app.post("/api/trigger/{agent}")
    def trigger(agent: str, req: TriggerRequest = TriggerRequest()):
        """
        Trigger a named agent.
        Supported agents: intel, schedule, food, fitnesssyncer, adhoc_todo
        """
        agents_map = {
            "intel":        _trigger_intel,
            "schedule":     _trigger_schedule,
            "food":         _trigger_food,
            "fitnesssyncer": _trigger_fitnesssyncer,
            "adhoc_todo":   _trigger_adhoc_todo,
        }
        fn = agents_map.get(agent.lower())
        if fn is None:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown agent '{agent}'. Choose from: {list(agents_map)}",
            )
        try:
            result = fn(req)
            return {"status": "triggered", "agent": agent, "detail": result}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.websocket("/api/stream")
    async def stream(ws: WebSocket):
        """
        WebSocket endpoint — streams orb terminal lines to the mobile app.
        Each message is a plain string (one terminal line).
        """
        await ws.accept()
        try:
            from spheria.spheria_state import spheria_state

            def _send(line: str):
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                    loop.call_soon_threadsafe(
                        loop.create_task,
                        ws.send_text(line),
                    )
                except Exception:
                    pass

            spheria_state.on_log(_send)
            # Keep connection alive until client disconnects
            while True:
                try:
                    await ws.receive_text()
                except WebSocketDisconnect:
                    break
        except Exception:
            pass
        finally:
            await ws.close()

    return app


# ── Agent trigger helpers ──────────────────────────────────────────────────────

def _trigger_intel(req):
    from spheria.agent_runner import run_intel_agent_async
    run_intel_agent_async(preview=req.preview, force_tasks=req.force_tasks)
    return "Intel Agent started in background."


def _trigger_schedule(req):
    from spheria.agent_runner import run_schedule_agent_async
    run_schedule_agent_async(dry_run=req.dry_run)
    return "Schedule Agent started in background."


def _trigger_food(req):
    # Food agent is interactive — can't easily pipe via HTTP
    # Return a helpful message pointing to the WebSocket stream
    return "Food Agent requires interactive input. Use the desktop widget."


def _trigger_fitnesssyncer(req):
    from spheria.agent_runner import run_fitnesssyncer_agent_async
    run_fitnesssyncer_agent_async()
    return "FitnessSyncer Agent started in background."


def _trigger_adhoc_todo(req):
    # Adhoc To-Do agent is interactive and expects stdin.
    # Keep HTTP behavior explicit rather than launching headless.
    return "Adhoc To-Do Agent requires interactive input. Use the desktop widget."

# ── Start / Stop (called by ServerDot) ───────────────────────────────────────

def start_server() -> threading.Thread | None:
    """
    Start the FastAPI server in a daemon thread.
    Returns the thread, or None if FastAPI is not installed.
    """
    global _server_thread, _server_instance

    if not HAVE_FASTAPI:
        print("[server] FastAPI/uvicorn not installed — cannot start server")
        print("[server] Install with: pip install fastapi uvicorn")
        return None

    if _server_thread is not None and _server_thread.is_alive():
        print(f"[server] Already running on http://{HOST}:{PORT}")
        return _server_thread

    app = _build_app()
    config = uvicorn.Config(app, host=HOST, port=PORT, log_level="warning")
    _server_instance = uvicorn.Server(config)

    def _run():
        import asyncio
        asyncio.run(_server_instance.serve())

    _server_thread = threading.Thread(target=_run, daemon=True, name="spheria-server")
    _server_thread.start()
    print(f"[server] Started on http://{HOST}:{PORT}")
    return _server_thread


def stop_server():
    """Gracefully stop the running server."""
    global _server_instance
    if _server_instance is not None:
        _server_instance.should_exit = True
        _server_instance = None
        print("[server] Stopped.")
    else:
        print("[server] Not running.")


# ── Expose app for uvicorn CLI (standalone testing) ───────────────────────────

if HAVE_FASTAPI:
    app = _build_app()
else:
    app = None  # type: ignore


# ── Standalone test entry ─────────────────────────────────────────────────────

if __name__ == "__main__":
    if not HAVE_FASTAPI:
        print("FastAPI/uvicorn not installed.")
        print("Run: pip install fastapi uvicorn")
    else:
        print(f"Starting Spheria server on http://{HOST}:{PORT}")
        uvicorn.run(app, host=HOST, port=PORT)

