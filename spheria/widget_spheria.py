#!/usr/bin/env python3
"""
widget_spheria.py — Spheria AI Chat Widget  (PRIMARY ENTRY POINT)
==================================================================
Centred layout, top to bottom:

    [  logo  ]           small PNG; double-click = clear everything
    SPHERIA AI
    [• server dot]       click to toggle mobile FastAPI server
    [ Ask Spheria... ]   input; routes to Gemini OR active agent stdin
    [ response here  ]   final Spheria output (typed out)

    + auto-launches widget_spheria_orb.py (the 3D sphere)
      All agent stdout appears in the orb terminal.
      Final responses appear in this widget's output area.

Agents supported via natural language:
  "log my food"          → food agent (interactive: input field becomes agent stdin)
  "run intel agent"      → intel agent (background; stdout → orb)
  "schedule my tasks"    → schedule agent (background; stdout → orb)
  "run fitness sync"     → FitnessSyncer agent (background; manual source/destination refresh)
  "open word" etc.       → function_calls registry (health, finance, other)

Run:
    python spheria/widget_spheria.py
"""

import os
import sys
import json
import re
import difflib
import inspect
import functools
import subprocess
import time
import traceback
from pathlib import Path
from datetime import datetime

# Strips ANSI colour/style escape codes (e.g. from the food agent's terminal output)
_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[mGKHF]")

# ── CRITICAL: WebEngine must be imported BEFORE QApplication ─────────────────
from PyQt6.QtWebEngineWidgets import QWebEngineView as _QWEView  # noqa: F401

from PyQt6.QtCore import (
    Qt, QPoint, QTimer, QThread, pyqtSignal, pyqtSlot, QSize,
)
from PyQt6.QtGui import (
    QFont, QPixmap, QPainter, QColor, QAction,
    QMouseEvent, QCursor,
)
from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QLineEdit, QScrollArea, QApplication, QMenu,
)

# =================== PATHS ===================
_SPHERIA_DIR  = Path(__file__).resolve().parent   # .../SPHERIA 2.0/spheria/
_PROJECT_ROOT = _SPHERIA_DIR.parent               # .../SPHERIA 2.0/
_EXT_ROOT     = _PROJECT_ROOT.parent              # .../extensions/
_GUI_ROOT     = _EXT_ROOT.parent                  # .../gui/
_LOGO_PATH    = _GUI_ROOT / "resources" / "images" / "logo.png"

# Ensure widget_core (in extensions/) is importable
if str(_EXT_ROOT) not in sys.path:
    sys.path.insert(0, str(_EXT_ROOT))

# Ensure agent_tools/ (in SPHERIA 2.0/) is importable
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from widget_core import hide_from_taskbar_later

# =================== CONSTANTS ===================
WINDOW_OPACITY   = 165
DOUBLE_CLICK_MS  = 250   # ms window to distinguish single vs double logo click
LOGO_SIZE        = 48   # px — main widget logo PNG size (change here only)

# =================== POSITION PERSISTENCE ===================
_stem       = Path(__file__).stem
_pos_folder = _SPHERIA_DIR / "widget_positions"
_pos_folder.mkdir(exist_ok=True)
_STATE_FILE = str(_pos_folder / f"{_stem}.json")
_STATE_KEY  = "SpheriaWidget"


def _load_state() -> dict:
    try:
        with open(_STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f).get(_STATE_KEY, {})
    except Exception:
        return {}


def _save_state(partial: dict):
    try:
        data: dict = {}
        try:
            with open(_STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                data = {}
        except Exception:
            pass
        d = data.get(_STATE_KEY, {})
        d.update(partial)
        data[_STATE_KEY] = d
        tmp = _STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, _STATE_FILE)
    except Exception:
        pass


# =================== THEME ===================
CONTEXT_MENU_STYLE = """
    QMenu {
        background-color: #2b2b2b; color: #f0f0f0;
        border: 1px solid #3a3a3a; border-radius: 10px; padding: 6px;
    }
    QMenu::item { background-color: transparent; padding: 6px 12px; border-radius: 6px; }
    QMenu::item:selected { background-color: #3a3a3a; }
"""

TOOLTIP_STYLE = """
QToolTip {
    background-color: #1e1e1e; color: #e6e6e6;
    border: 1px solid #3a3a3a; border-radius: 4px;
    padding: 6px 8px; font-size: 9pt; font-family: 'Segoe UI';
}
"""

INPUT_QSS = """
QLineEdit {
    color: rgba(255,255,255,165);
    background: transparent;
    border: none;
    border-bottom: 1px solid rgba(255,255,255,35);
    padding: 4px 2px;
    font: 17px 'Segoe UI';
}
QLineEdit:focus {
    border-bottom: 1px solid rgba(255,255,255,90);
    color: rgba(255,255,255,210);
}
"""

SCROLLBAR_QSS = """
QScrollArea { background: rgba(0,0,0,2); border: none; }
QScrollBar:vertical { width: 0px; background: transparent; }
QScrollBar::handle:vertical { background: transparent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


# =================== SERVER DOT ===================
class _ServerDot(QLabel):
    """10px painted circle just below the title. Click to toggle mobile server."""
    toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._on = False
        self.setFixedSize(10, 10)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Mobile server: OFF — click to start")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#2ecc71") if self._on else QColor("#6b1a1a"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(0, 0, 10, 10)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._on = not self._on
            self.setToolTip(f"Mobile server: {'ON' if self._on else 'OFF'} — click to toggle")
            self.update()
            self.toggled.emit(self._on)


# =================== THREADS ===================
class ProcReaderThread(QThread):
    """
    Streams subprocess stdout to the orb terminal.

    Uses the underlying binary buffer (read1) instead of readline so that
    input()-style prompts — which have no trailing newline — are captured
    and shown immediately, not held hostage until the next newline arrives.
    """
    line_ready = pyqtSignal(str)
    done       = pyqtSignal()

    def __init__(self, proc):
        super().__init__()
        self.proc = proc

    def run(self):
        # Prefer the raw binary buffer so we bypass TextIOWrapper's internal
        # buffer and can use read1() for prompt-friendly, partial-line reads.
        raw = getattr(self.proc.stdout, "buffer", self.proc.stdout)
        raw_buf = b""
        try:
            while True:
                # read1: blocks until data arrives, then returns whatever
                # bytes are currently available (≤ 4096) in ONE call.
                # This lets input() prompts come through without a newline.
                chunk = raw.read1(4096) if hasattr(raw, "read1") else raw.read(4096)
                if not chunk:          # EOF — subprocess finished
                    break
                raw_buf += chunk

                # Decode UTF-8, keeping any incomplete multi-byte tail for
                # the next iteration so we never corrupt a Unicode character.
                decoded = False
                for trim in range(0, 4):
                    try:
                        text = raw_buf if trim == 0 else raw_buf[:-trim]
                        text = text.decode("utf-8")
                        raw_buf = b"" if trim == 0 else raw_buf[-trim:]
                        decoded = True
                        break
                    except UnicodeDecodeError:
                        continue
                if not decoded:
                    text = raw_buf.decode("utf-8", errors="replace")
                    raw_buf = b""

                # Emit every complete line (newline-terminated).
                while "\n" in text:
                    line, text = text.split("\n", 1)
                    line = line.rstrip("\r")
                    if line:
                        self.line_ready.emit(line)

                # Emit any remaining partial content — this is the input()
                # prompt case: text has content but no trailing newline.
                if text.strip():
                    self.line_ready.emit(text.rstrip("\r"))

        except Exception:
            pass

        # Flush whatever bytes we couldn't decode
        if raw_buf:
            try:
                self.line_ready.emit(raw_buf.decode("utf-8", errors="replace").strip())
            except Exception:
                pass

        try:
            self.proc.wait()
        except Exception:
            pass
        self.done.emit()


class LogTailThread(QThread):
    """
    Tails a log file from a given byte offset and streams new lines to the orb.

    Used when Task Scheduler fires a scheduled agent run while Spheria is open.
    The bat file writes "END    date  time" as its final line — seeing that
    signals a clean run completion.  A 3-minute idle safety fallback handles
    any edge case where the END marker is never written.
    """
    line_ready = pyqtSignal(str)
    done       = pyqtSignal()

    def __init__(self, log_path: Path, start_pos: int, parent=None):
        super().__init__(parent)
        self.log_path  = log_path
        self.start_pos = start_pos
        self._stop     = False

    def stop(self):
        self._stop = True

    def run(self):
        idle_secs = 0
        try:
            with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
                f.seek(self.start_pos)
                while not self._stop:
                    line = f.readline()
                    if line:
                        idle_secs = 0
                        stripped = line.rstrip("\n\r")
                        if stripped:
                            self.line_ready.emit(stripped)
                        # The bat writes "END    date  time" as its final line.
                        if stripped.startswith("END "):
                            time.sleep(0.5)
                            break
                    else:
                        time.sleep(0.2)
                        idle_secs += 0.2
                        # Safety fallback: bail after 60 seconds of silence
                        if idle_secs > 60:
                            break
        except Exception:
            pass
        self.done.emit()


class AIProcessingThread(QThread):
    """
    Calls Gemini with user query + function catalog.
    Emits either:
      - ai_response_signal(text)   — natural language answer / function result
      - error_signal(msg)          — something went wrong
      - executing_signal(fname)    — about to execute a function (for orb state)
      - launch_agent_signal(name, params_json)  — Gemini wants to run an agent
    """
    ai_response_signal  = pyqtSignal(str)
    error_signal        = pyqtSignal(str)
    executing_signal    = pyqtSignal(str)
    launch_agent_signal = pyqtSignal(str, str)   # (agent_name, params_json)

    # Agent function names Gemini may return — handled specially (subprocess, not registry)
    AGENT_NAMES = {
        "run_food_agent",
        "run_adhoc_todo_agent",
        "run_intel_agent",
        "run_schedule_agent",
        "run_fitnesssyncer_agent",
        "run_test_agent",
    }

    def __init__(self, user_query, gemini_model, execute_fn, functions_catalog):
        super().__init__()
        self.user_query       = user_query
        self.gemini_model     = gemini_model
        self.execute_fn       = execute_fn
        self.functions_catalog = functions_catalog

    @staticmethod
    def _strip_fences(txt: str) -> str:
        t = txt.strip()
        if t.startswith("```"):
            lines = t.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[0].strip().lower() == "json":
                lines = lines[1:]
            while lines and lines[-1].strip() == "```":
                lines.pop()
            t = "\n".join(lines).strip()
        return t

    def run(self):
        prompt = f"""You are Spheria, an intelligent desktop AI assistant.

EITHER call a function by returning STRICT JSON ONLY (no markdown, no prose):
{{
  "function_name": "<EXACT_NAME_FROM_LIST>",
  "parameters": {{}}
}}

OR answer naturally when no function fits (plain text reply).

Rules:
- Use function_name EXACTLY as listed. Never invent names.
- Dates must be "YYYY-MM-DD".
- NEVER wrap JSON in code fences.
- If the user wants to run an agent, use the agent launcher names listed.

Available functions and agents:
{self.functions_catalog}

User: {self.user_query}
Return:""".strip()

        try:
            resp = self.gemini_model.generate_content(prompt)
            raw  = (resp.text or "").strip()
        except Exception as e:
            self.error_signal.emit(f"Gemini error: {e}")
            return

        cleaned = self._strip_fences(raw)
        try:
            obj = json.loads(cleaned)
        except Exception:
            # Not JSON — natural language answer
            self.ai_response_signal.emit(raw)
            return

        fname  = obj.get("function_name") or obj.get("name", "")
        params = obj.get("parameters") or {}
        if not isinstance(params, dict):
            params = {}

        if not fname:
            self.ai_response_signal.emit(raw)
            return

        # Agent launch — hand off to main thread
        if fname in self.AGENT_NAMES:
            self.launch_agent_signal.emit(fname, json.dumps(params))
            return

        # Regular function — execute on this thread (no Qt calls allowed)
        self.executing_signal.emit(fname)
        try:
            result = self.execute_fn(fname, **params)
            self.ai_response_signal.emit(str(result))
        except Exception as e:
            self.error_signal.emit(f"Error in '{fname}': {e}")


# =================== MAIN WIDGET ===================
class Spheria_AI_Widget(QWidget):

    GENERAL_ALPHA = 155   # text opacity (out of 255)

    def __init__(self, *, stay_behind: bool = True):
        super().__init__()
        self.setWindowTitle("Spheria AI")

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
        if stay_behind:
            flags |= Qt.WindowType.WindowStaysOnBottomHint
        self.setWindowFlags(flags)

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.setWindowOpacity(WINDOW_OPACITY / 255.0)
        self.setCursor(Qt.CursorShape.SizeAllCursor)

        app = QApplication.instance()
        if app:
            app.setStyleSheet(TOOLTIP_STYLE)

        # Runtime state
        self.gemini_model      = None
        self.function_registry: dict = {}
        self.ai_thread         = None
        self._orb_window       = None
        self._interactive_proc = None
        self._proc_thread      = None
        self._interactive_mode = False
        self._interactive_done_message = "Done."
        self._agent_threads: list = []
        self._bg_agent_active  = False   # True while a background agent subprocess is running
        self._real_stdout      = sys.stdout
        self._real_stderr      = sys.stderr

        # Drag state (WIDGETS.md pattern — 4px threshold)
        self._dragging       = False
        self._drag_pending   = False
        self._drag_origin    = QPoint()
        self._drag_off       = QPoint()
        self._drag_threshold = 4

        # Logo double-click disambiguation
        self._logo_click_n     = 0
        self._logo_click_timer = QTimer(self)
        self._logo_click_timer.setSingleShot(True)
        self._logo_click_timer.setInterval(DOUBLE_CLICK_MS)
        self._logo_click_timer.timeout.connect(self._logo_single_action)

        # Loading dots animation
        self._loading_timer = QTimer(self)
        self._loading_timer.timeout.connect(self._update_loading)
        self._loading_dots  = 0

        # Typing animation
        self._typing_timer = None
        self._typing_text  = ""
        self._typing_index = 0

        # ── Scheduled run watcher ─────────────────────────────────────────────
        # Watches today's intel_agent log file for new content and auto-attaches
        # the orb when Task Scheduler fires a run while Spheria is open.
        # Initialise to current log size so we never replay runs from before launch.
        self._log_tail_thread: LogTailThread | None = None
        _today_log = _PROJECT_ROOT / "logs" / f"intel_agent_{datetime.now().strftime('%Y-%m-%d')}.log"
        self._last_log_size: int = _today_log.stat().st_size if _today_log.exists() else 0
        self._sched_watcher = QTimer(self)
        self._sched_watcher.timeout.connect(self._check_scheduled_run)
        self._sched_watcher.start(5_000)  # poll every 5 seconds

        self._build_ui()
        self._restore_pos()
        self._init_gemini()
        self._init_function_registry()
        self._launch_orb()

        # WIDGETS.md: taskbar hiding must be last
        hide_from_taskbar_later(self)

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setContentsMargins(24, 6, 24, 8)
        main.setSpacing(0)

        # ── Logo (centred; double-click = clear all) ─────────────────────────
        self.logo_label = QLabel(self)
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logo_label.setToolTip("Double-click to clear")

        pm = QPixmap(str(_LOGO_PATH))
        if not pm.isNull():
            self.logo_label.setPixmap(
                pm.scaled(LOGO_SIZE, LOGO_SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
            )
        else:
            # Fallback: red circle matching the screenshot aesthetic
            fb = QPixmap(LOGO_SIZE, LOGO_SIZE)
            fb.fill(Qt.GlobalColor.transparent)
            p = QPainter(fb)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(QColor("#c0392b"))
            p.setPen(Qt.PenStyle.NoPen)
            pad = LOGO_SIZE // 10
            p.drawEllipse(pad, pad, LOGO_SIZE - pad * 2, LOGO_SIZE - pad * 2)
            p.end()
            self.logo_label.setPixmap(fb)

        self.logo_label.setFixedSize(LOGO_SIZE, LOGO_SIZE)
        # Override mouse handler for click disambiguation
        self.logo_label.mousePressEvent = self._on_logo_press
        main.addWidget(self.logo_label, alignment=Qt.AlignmentFlag.AlignHCenter)

        # ── Title ────────────────────────────────────────────────────────────
        title = QLabel("SPHERIA AI", self)
        title.setFont(QFont("Segoe UI", 22, QFont.Weight.Light))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"color: rgba(255,255,255,{self.GENERAL_ALPHA});"
            "background: transparent; letter-spacing: 6px;"
        )
        title.setFixedHeight(32)
        main.addWidget(title, alignment=Qt.AlignmentFlag.AlignHCenter)

        # ── Server dot (just the dot, no text label, centred, with space above) ──
        main.addSpacing(8)   # breathing room above the dot
        dot_row = QHBoxLayout()
        dot_row.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self.server_dot = _ServerDot(self)
        self.server_dot.toggled.connect(self._on_server_toggled)

        dot_row.addWidget(self.server_dot)
        main.addLayout(dot_row)

        # ── Input ────────────────────────────────────────────────────────────
        self.input_edit = QLineEdit(self)
        self.input_edit.setFont(QFont("Segoe UI", 17))
        self.input_edit.setStyleSheet(INPUT_QSS)
        self.input_edit.setPlaceholderText("Ask Spheria...")
        self.input_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.input_edit.setCursor(Qt.CursorShape.IBeamCursor)
        self.input_edit.setFixedHeight(46)
        self.input_edit.returnPressed.connect(self._on_input_return)
        main.addWidget(self.input_edit)

        # ── Output (scrollable) ───────────────────────────────────────────────
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setStyleSheet(SCROLLBAR_QSS)
        self.scroll.viewport().setStyleSheet("background: rgba(0,0,0,2);")

        resp_container = QWidget()
        resp_container.setStyleSheet("background: transparent;")
        resp_layout = QVBoxLayout(resp_container)
        resp_layout.setContentsMargins(2, 4, 2, 4)
        resp_layout.setSpacing(0)

        self.result_label = QLabel("", self)
        self.result_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        self.result_label.setFont(QFont("Segoe UI", 16))
        self.result_label.setStyleSheet(
            f"color: rgba(255,255,255,{self.GENERAL_ALPHA}); background: transparent;"
        )
        self.result_label.setWordWrap(True)
        self.result_label.setCursor(Qt.CursorShape.IBeamCursor)
        self.result_label.hide()
        resp_layout.addWidget(self.result_label)
        resp_layout.addStretch(1)

        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(resp_container)
        self.scroll.setFixedHeight(160)  # taller response area; mouse-wheel scrolls
        main.addWidget(self.scroll)

        # Absorb any remaining vertical space at the bottom (keeps elements packed tight)
        main.addStretch(1)

        # Right-click context menu
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self.resize(920, 280)

    # ── Orb management ───────────────────────────────────────────────────────

    def _launch_orb(self):
        try:
            try:
                from spheria.widget_spheria_orb import SpheriaOrbWindow, _orb_has_saved_state
            except ImportError:
                # Running directly from inside the spheria/ directory
                if str(_SPHERIA_DIR) not in sys.path:
                    sys.path.insert(0, str(_SPHERIA_DIR))
                from widget_spheria_orb import SpheriaOrbWindow, _orb_has_saved_state

            self._orb_window = SpheriaOrbWindow()
            self._orb_window.show()

            # Position orb to the left if no saved position yet
            if not _orb_has_saved_state():
                QTimer.singleShot(60, self._position_orb_relative)

            # Redirect stdout → orb terminal (pass-through to real stdout too)
            self._real_stdout = sys.stdout
            self._real_stderr = sys.stderr
            self._orb_window.init_stdout(also_to=self._real_stdout)

            # Clicking the orb (without dragging) focuses the chat input
            self._orb_window.orbClicked.connect(self._on_orb_clicked)

            # Wire SpheriaState so agents can also drive the orb
            try:
                try:
                    from spheria.spheria_state import spheria_state
                except ImportError:
                    from spheria_state import spheria_state
                spheria_state._orb = self._orb_window
            except Exception:
                pass
        except Exception:
            self._orb_window = None
            err = traceback.format_exc()
            print("[Spheria] Orb launch failed.\n" + err)
            self._show_output(
                "Orb failed to launch. Check SPHERIA 2.0/logs/orb_startup.log for details."
            )

    def _on_orb_clicked(self):
        """Clicking the orb without dragging activates the chat widget and focuses the input."""
        self.activateWindow()
        self.raise_()
        self.input_edit.setFocus()

    def _position_orb_relative(self):
        """Place orb to the left of the chat widget on first launch."""
        if self._orb_window is None:
            return
        orb_w = self._orb_window.width()
        orb_x = max(0, self.x() - orb_w - 20)
        self._orb_window.move(orb_x, self.y())

    @pyqtSlot(str)
    def _push_to_orb(self, line: str):
        # Strip ANSI colour/style codes (food agent uses them for terminal output)
        line = _ANSI_ESCAPE.sub("", line)
        if not line:
            return
        if self._orb_window:
            self._orb_window.push_line(line)
        # Flash orb briefly on error-looking output lines.
        # Reset to "searching" if a background agent is still running, else "idle".
        lower = line.lower()
        if any(kw in lower for kw in ("error", "traceback", "exception", "failed", "errno", "critical")):
            self._set_orb_state("error")
            reset_to = "searching" if self._bg_agent_active else "idle"
            QTimer.singleShot(1800, lambda s=reset_to: self._set_orb_state(s))

        # Detect a hard crash or keyboard interrupt (e.g. user closed the terminal).
        # Stop the log tail immediately and return the orb to idle via error flash.
        if any(kw in lower for kw in ("keyboardinterrupt", "^c")) and self._log_tail_thread is not None:
            self._log_tail_thread.stop()
            self._log_tail_thread = None
            self._set_orb_state("error")
            QTimer.singleShot(2500, lambda: self._on_scheduled_run_done())

    def _set_orb_state(self, state: str):
        if self._orb_window:
            self._orb_window.set_state(state)

    # ── Position persistence ──────────────────────────────────────────────────

    def _restore_pos(self):
        # Only restore position — size is always driven by _build_ui's resize() call
        st = _load_state()
        if "x" in st and "y" in st:
            self.move(int(st["x"]), int(st["y"]))

    def _persist_pos(self):
        tl = self.frameGeometry().topLeft()
        _save_state({"x": int(tl.x()), "y": int(tl.y()),
                     "w": self.width(), "h": self.height()})

    # ── WIDGETS.md drag (4px threshold) ──────────────────────────────────────

    def mousePressEvent(self, e: QMouseEvent):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_pending = True
            self._drag_origin  = e.globalPosition().toPoint()
            self._drag_off     = e.position().toPoint()

    def mouseMoveEvent(self, e: QMouseEvent):
        gpt = e.globalPosition().toPoint()
        if self._drag_pending and not self._dragging:
            delta = gpt - self._drag_origin
            if abs(delta.x()) >= self._drag_threshold or abs(delta.y()) >= self._drag_threshold:
                self._dragging     = True
                self._drag_pending = False
        if self._dragging:
            self.move(gpt - self._drag_off)

    def mouseReleaseEvent(self, e: QMouseEvent):
        if e.button() == Qt.MouseButton.LeftButton:
            if self._dragging:
                self._persist_pos()
            self._dragging     = False
            self._drag_pending = False

    # ── WIDGETS.md: stay on bottom ───────────────────────────────────────────

    def showEvent(self, e):
        super().showEvent(e)
        try:
            import ctypes
            import ctypes.wintypes as wt
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowPos(
                wt.HWND(hwnd), wt.HWND(1), 0, 0, 0, 0,
                0x0002 | 0x0001 | 0x0010   # NOMOVE | NOSIZE | NOACTIVATE
            )
        except Exception:
            pass

    # ── Logo click handling ───────────────────────────────────────────────────

    def _on_logo_press(self, e: QMouseEvent):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self._logo_click_n += 1
        if self._logo_click_n >= 2:
            self._logo_click_timer.stop()
            self._logo_click_n = 0
            self._logo_double_action()
        else:
            self._logo_click_timer.start()

    def _logo_single_action(self):
        # Single click: no-op (reserve for future TTS etc.)
        self._logo_click_n = 0

    def _logo_double_action(self):
        """Double-click logo → clear input, output, and orb terminal."""
        self.input_edit.clear()
        self._clear_output()
        if self._loading_timer.isActive():
            self._loading_timer.stop()
        if self._orb_window:
            self._orb_window.clear()

    # ── Server dot ────────────────────────────────────────────────────────────

    def _on_server_toggled(self, on: bool):
        if on:
            self._start_server()
        else:
            self._stop_server()

    def _start_server(self):
        try:
            try:
                from spheria.server import start_server
            except ImportError:
                from server import start_server
            start_server()
        except Exception as e:
            print(f"[Spheria] Server start failed: {e}")

    def _stop_server(self):
        try:
            try:
                from spheria.server import stop_server
            except ImportError:
                from server import stop_server
            stop_server()
        except Exception as e:
            print(f"[Spheria] Server stop failed: {e}")

    # ── Gemini init ───────────────────────────────────────────────────────────

    def _init_gemini(self):
        try:
            import google.generativeai as genai
            from agent_tools.shared.eso_config import get_creds_dir
            from agent_tools.shared.eso_models import FLASH

            creds_dir   = get_creds_dir()
            gemini_file = os.path.join(creds_dir, "gemini.json")
            with open(gemini_file, "r", encoding="utf-8") as f:
                api_key = json.load(f)["api_key"]

            genai.configure(api_key=api_key)
            self.gemini_model = genai.GenerativeModel(FLASH)
            print("[Spheria] Gemini ready.")
        except Exception as e:
            self.gemini_model = None
            print(f"[Spheria] Gemini init failed: {e}")

    # ── Function registry ─────────────────────────────────────────────────────

    def _init_function_registry(self):
        """Load health / finance / other functions from spheria/function_calls/."""
        self.function_registry = {}

        fn_dir = str(_PROJECT_ROOT / "spheria" / "function_calls")
        if fn_dir not in sys.path:
            sys.path.insert(0, fn_dir)

        # Data paths (best-effort — functions gracefully handle missing files)
        _data_root    = _GUI_ROOT / "data_processing" / "Inspect"
        health_path   = str(_data_root / "health_data.csv")
        finance_path  = str(_data_root / "cleansed_financial_data.csv")

        module_data = {
            "health_functions":  health_path,
            "finance_functions": finance_path,
            "other_functions":   None,
        }

        for mod_name, data_path in module_data.items():
            try:
                import importlib
                mod = importlib.import_module(mod_name)
                for fname, fn in inspect.getmembers(mod, inspect.isfunction):
                    sig = inspect.signature(fn)
                    f   = fn
                    if data_path and "data_path" in sig.parameters:
                        f = functools.partial(fn, data_path)
                    self.function_registry[fname] = f
            except ImportError:
                pass

        print(f"[Spheria] {len(self.function_registry)} functions loaded.")

    def _functions_catalog(self) -> str:
        """Build the function catalog text sent to Gemini."""
        lines = []
        for fname, fn in sorted(self.function_registry.items()):
            f      = fn.func if isinstance(fn, functools.partial) else fn
            sig    = inspect.signature(f)
            # Only show Gemini parameters that have NO default value.
            # Parameters with defaults (e.g. api_key_path, data file paths, model_name)
            # are internal config — Gemini must never attempt to fill them in,
            # as it will invent wrong values and cause file-not-found errors.
            params = [
                p_name
                for p_name, p_obj in sig.parameters.items()
                if p_name not in ("data_path", "self")
                and p_obj.default is inspect.Parameter.empty
            ]
            doc    = ""
            if inspect.getdoc(f):
                doc = (inspect.getdoc(f) or "").splitlines()[0]
            lines.append(f"- {fname}({', '.join(params)}) — {doc}")

        # Agent launchers (handled as subprocesses, not in function_registry)
        lines += [
            "- run_food_agent(date='') — Log food interactively via the Food Agent",
            "- run_adhoc_todo_agent() — Add ad-hoc tasks interactively to Microsoft To-Do",
            "- run_intel_agent() — Run the Intel Agent (news, emails, calendar, tasks)",
            "- run_schedule_agent() — Run the Schedule Agent (auto-schedule To-Do tasks)",
            "- run_fitnesssyncer_agent() — Refresh FitnessSyncer sources, then execute destinations",
            "- run_test_agent() — Run the Test Agent (prints lines to the orb terminal, no API needed)",
        ]
        return "\n".join(lines)

    # ── Input routing ─────────────────────────────────────────────────────────

    def _on_input_return(self):
        txt = self.input_edit.text().strip()
        if not txt:
            return
        self.input_edit.clear()

        # Interactive mode: route text to active agent's stdin
        if self._interactive_mode and self._interactive_proc:
            try:
                self._interactive_proc.stdin.write(txt + "\n")
                self._interactive_proc.stdin.flush()
                self._push_to_orb(f"> {txt}")
            except Exception as e:
                print(f"[Spheria] stdin write error: {e}")
                self._on_interactive_done()
            return

        # Normal mode: Gemini
        self._process_query(txt)

    def _process_query(self, txt: str):
        if not self.gemini_model:
            self._show_output("Gemini not initialised. Check your API key.")
            return

        self._loading_dots = 0
        self._loading_timer.start(500)
        self._show_output("thinking...")
        self._set_orb_state("thinking")

        self.ai_thread = AIProcessingThread(
            user_query=txt,
            gemini_model=self.gemini_model,
            execute_fn=self._execute_function,
            functions_catalog=self._functions_catalog(),
        )
        self.ai_thread.ai_response_signal.connect(self._on_ai_response)
        self.ai_thread.error_signal.connect(self._on_ai_error)
        self.ai_thread.executing_signal.connect(self._on_executing)
        self.ai_thread.launch_agent_signal.connect(self._on_launch_agent)
        self.ai_thread.start()

    # ── AI response handlers ──────────────────────────────────────────────────

    def _on_ai_response(self, text: str):
        self._loading_timer.stop()
        self._set_orb_state("success")
        self._type_out(text)
        QTimer.singleShot(2500, lambda: self._set_orb_state("idle"))

    def _on_ai_error(self, msg: str):
        self._loading_timer.stop()
        self._set_orb_state("error")
        self._show_output(msg)
        QTimer.singleShot(2500, lambda: self._set_orb_state("idle"))

    def _on_executing(self, fname: str):
        """Gemini chose a function — update orb while it runs."""
        self._set_orb_state("searching")
        self._push_to_orb(f"[fn] {fname}")

    def _on_launch_agent(self, agent_name: str, params_json: str):
        """Gemini chose an agent — spawn it as a subprocess."""
        self._loading_timer.stop()
        try:
            params = json.loads(params_json)
        except Exception:
            params = {}

        if agent_name == "run_food_agent":
            self._start_food_agent(params)
        elif agent_name == "run_adhoc_todo_agent":
            self._start_adhoc_todo_agent()
        elif agent_name == "run_intel_agent":
            self._start_background_agent("intel_agent", "Intel Agent")
        elif agent_name == "run_schedule_agent":
            self._start_background_agent("schedule_agent", "Schedule Agent")
        elif agent_name == "run_fitnesssyncer_agent":
            self._start_background_agent("fitnesssyncer_agent", "FitnessSyncer Agent")
        elif agent_name == "run_test_agent":
            self._start_background_agent("test_agent", "Test Agent")

    # ── Agent launchers ───────────────────────────────────────────────────────

    def _start_food_agent(self, params: dict):
        """
        Food agent is interactive: input field routes to its stdin while running.
        Stdout streams to orb terminal. Final output shows in response area.
        """
        cmd = [sys.executable, "-u",
               str(_PROJECT_ROOT / "agents" / "food_agent" / "agent.py"),
               "--quick"]
        date = (params or {}).get("date", "")
        if date:
            cmd += ["--date", str(date)]

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"]  = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        self._interactive_proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=str(_PROJECT_ROOT),
            env=env,
        )
        self._interactive_mode = True
        self._interactive_done_message = "Food logged."
        self.input_edit.setPlaceholderText("Food agent — enter your meal here...")
        self.input_edit.setCursor(Qt.CursorShape.IBeamCursor)
        self._set_orb_state("searching")
        self._show_output("Food agent started — type your meal in the input field.")

        self._proc_thread = ProcReaderThread(self._interactive_proc)
        self._proc_thread.line_ready.connect(self._push_to_orb)
        self._proc_thread.done.connect(self._on_interactive_done)
        self._proc_thread.start()

    def _start_adhoc_todo_agent(self):
        """
        Ad-hoc To-Do agent is interactive: input field routes to its stdin.
        """
        cmd = [
            sys.executable,
            "-u",
            str(_PROJECT_ROOT / "agents" / "adhoc_todo_agent" / "agent.py"),
        ]

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        self._interactive_proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=str(_PROJECT_ROOT),
            env=env,
        )
        self._interactive_mode = True
        self._interactive_done_message = "Adhoc To-Do capture complete."
        self.input_edit.setPlaceholderText("Adhoc To-Do agent - type what to add...")
        self.input_edit.setCursor(Qt.CursorShape.IBeamCursor)
        self._set_orb_state("searching")
        self._show_output("Adhoc To-Do agent started - type your brain dump in the input field.")

        self._proc_thread = ProcReaderThread(self._interactive_proc)
        self._proc_thread.line_ready.connect(self._push_to_orb)
        self._proc_thread.done.connect(self._on_interactive_done)
        self._proc_thread.start()

    def _start_background_agent(self, agent_folder: str, display_name: str):
        """
        Non-interactive agent: runs in background, stdout → orb, done → output area.
        """
        script = _PROJECT_ROOT / "agents" / agent_folder / "agent.py"
        if not script.exists():
            self._show_output(f"Agent not found: {agent_folder}")
            return

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"]  = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        proc = subprocess.Popen(
            [sys.executable, "-u", str(script)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=str(_PROJECT_ROOT),
            env=env,
        )
        self._bg_agent_active = True
        self._set_orb_state("searching")
        self._show_output(f"Running {display_name}…")

        thread = ProcReaderThread(proc)
        thread.line_ready.connect(self._push_to_orb)
        thread.done.connect(lambda dn=display_name: self._on_background_done(dn))
        thread.start()
        self._agent_threads.append(thread)

    def _on_interactive_done(self):
        self._interactive_mode = False
        self._interactive_proc = None
        self._proc_thread      = None
        self.input_edit.setPlaceholderText("Ask Spheria...")
        self._set_orb_state("success")
        self._show_output(self._interactive_done_message)
        QTimer.singleShot(2500, lambda: self._set_orb_state("idle"))

    def _on_background_done(self, display_name: str):
        self._bg_agent_active = False
        self._set_orb_state("success")
        self._show_output(f"{display_name} complete.")
        QTimer.singleShot(2500, lambda: self._set_orb_state("idle"))

    # ── Scheduled run watcher ─────────────────────────────────────────────────

    def _check_scheduled_run(self):
        """
        Called every 5 s.  If today's intel agent log file has grown since we
        last checked — and we're not already tracking a run — auto-attach the
        orb so the output streams in exactly as if the user had triggered it.
        """
        if self._bg_agent_active:
            return  # already tracking a run (manual or scheduled)

        log_path = _PROJECT_ROOT / "logs" / f"intel_agent_{datetime.now().strftime('%Y-%m-%d')}.log"
        if not log_path.exists():
            self._last_log_size = 0
            return

        current_size = log_path.stat().st_size
        if current_size <= self._last_log_size:
            return  # no new content

        # Log has grown — a scheduled run is in progress
        start_pos = self._last_log_size
        self._last_log_size = current_size
        self._start_log_tail(log_path, start_pos)

    def _start_log_tail(self, log_path: Path, start_pos: int):
        """Attach the orb to a running scheduled agent via its log file."""
        self._bg_agent_active = True
        self._set_orb_state("searching")
        self._show_output("Scheduled intel agent running…")
        self._push_to_orb("◉ Scheduled run detected — streaming live output")

        self._log_tail_thread = LogTailThread(log_path, start_pos)
        self._log_tail_thread.line_ready.connect(self._push_to_orb)
        self._log_tail_thread.done.connect(self._on_scheduled_run_done)
        self._log_tail_thread.start()

    def _on_scheduled_run_done(self):
        """Called when the log tail thread sees the END marker (run complete)."""
        self._bg_agent_active = False
        self._set_orb_state("success")
        self._show_output("Scheduled intel agent complete.")
        QTimer.singleShot(2500, lambda: self._set_orb_state("idle"))
        # Sync size tracker so the next poll doesn't re-trigger
        log_path = _PROJECT_ROOT / "logs" / f"intel_agent_{datetime.now().strftime('%Y-%m-%d')}.log"
        if log_path.exists():
            self._last_log_size = log_path.stat().st_size

    # ── Function execution (called on AIProcessingThread) ─────────────────────

    @staticmethod
    def _sanitize(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")

    def _resolve_fn(self, name: str):
        want    = self._sanitize(name)
        mapping = {self._sanitize(k): k for k in self.function_registry}
        if want in mapping:
            return mapping[want]
        cand = difflib.get_close_matches(want, mapping.keys(), n=1, cutoff=0.66)
        return mapping[cand[0]] if cand else None

    def _execute_function(self, function_name: str, **kwargs):
        """Called on AIProcessingThread — ZERO Qt calls allowed here."""
        real = self._resolve_fn(function_name)
        if not real:
            return f"Unknown function: '{function_name}'"

        func = self.function_registry[real]
        try:
            f   = func.func if isinstance(func, functools.partial) else func
            sig = inspect.signature(f)
            args: dict = {}
            for p in sig.parameters:
                if p in ("data_path", "self"):
                    continue
                if p in kwargs:
                    v = kwargs[p]
                    if "date" in p and isinstance(v, str):
                        try:
                            args[p] = datetime.strptime(v, "%Y-%m-%d")
                        except Exception:
                            return f"Invalid date for '{p}'. Use YYYY-MM-DD."
                    else:
                        args[p] = v
            result = func(**args)
            if isinstance(result, list):
                parts = []
                for item in result:
                    if isinstance(item, dict):
                        parts.append(", ".join(f"{k}: {v}" for k, v in item.items()))
                    else:
                        parts.append(str(item))
                return "\n".join(parts)
            if isinstance(result, dict):
                return ", ".join(f"{k}: {v}" for k, v in result.items())
            return str(result)
        except Exception as e:
            return f"Error in '{real}': {e}"

    # ── UI helpers ────────────────────────────────────────────────────────────

    def _show_output(self, text: str):
        if self._typing_timer and self._typing_timer.isActive():
            self._typing_timer.stop()
        self.result_label.setText(text)
        self.result_label.show()

    def _clear_output(self):
        if self._typing_timer and self._typing_timer.isActive():
            self._typing_timer.stop()
        self.result_label.setText("")
        self.result_label.hide()

    def _type_out(self, text: str):
        """Animate the response text character by character."""
        self._typing_text  = text
        self._typing_index = 0
        self.result_label.setText("")
        self.result_label.show()
        if self._typing_timer:
            self._typing_timer.stop()
        self._typing_timer = QTimer(self)
        self._typing_timer.timeout.connect(self._type_tick)
        self._typing_timer.start(3)

    def _type_tick(self):
        if self._typing_index < len(self._typing_text):
            self.result_label.setText(
                self.result_label.text() + self._typing_text[self._typing_index]
            )
            self._typing_index += 1
        else:
            self._typing_timer.stop()

    def _update_loading(self):
        self._loading_dots = (self._loading_dots % 3) + 1
        self.result_label.setText("thinking" + "." * self._loading_dots)
        self.result_label.show()

    # ── Context menu ─────────────────────────────────────────────────────────

    def _show_context_menu(self, pos):
        m = QMenu(self)
        m.setStyleSheet(CONTEXT_MENU_STYLE)
        a = QAction("Close Spheria", self)
        a.triggered.connect(self.close)
        m.addAction(a)
        m.exec(self.mapToGlobal(pos))

    # ── Close ─────────────────────────────────────────────────────────────────

    def closeEvent(self, e):
        self._persist_pos()
        try:
            self._loading_timer.stop()
        except Exception:
            pass
        try:
            if self.ai_thread and self.ai_thread.isRunning():
                self.ai_thread.quit()
                self.ai_thread.wait(1000)
        except Exception:
            pass
        try:
            if self._interactive_proc:
                self._interactive_proc.terminate()
        except Exception:
            pass
        try:
            sys.stdout = self._real_stdout
            sys.stderr = self._real_stderr
        except Exception:
            pass
        try:
            if self._orb_window:
                self._orb_window.close()
        except Exception:
            pass
        super().closeEvent(e)


# =================== ENTRY POINT ===================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("SpheriaAI")

    w = Spheria_AI_Widget()

    # Centre on screen if no saved position
    if "x" not in _load_state():
        scr = app.primaryScreen().availableGeometry()
        w.move(
            scr.center().x() - w.width()  // 2,
            scr.center().y() - w.height() // 2,
        )

    w.show()
    sys.exit(app.exec())

