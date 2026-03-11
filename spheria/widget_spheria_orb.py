#!/usr/bin/env python3
"""
widget_spheria_orb.py — Spheria Orb Window
===========================================
Standalone 3D frosted-glass sphere. Receives all stdout from agents and
Spheria processing via TeeStdout. Launched automatically by widget_spheria.py.

The terminal inside the orb is a smaller rounded dark panel — a "round terminal"
nested inside the sphere, showing command-line output as it streams.

Run standalone (visual testing only):
    python spheria/widget_spheria_orb.py
"""

import os
import sys
import json
import base64
import tempfile
from datetime import datetime
from collections import deque
from pathlib import Path

# ── CRITICAL: must be imported BEFORE QApplication ───────────────────────────
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebChannel import QWebChannel

from PyQt6.QtCore import Qt, QPoint, QUrl, QObject, QEvent, QTimer, QThread, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QAction
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QMenu

# =================== PATHS ===================
_SPHERIA_DIR  = Path(__file__).resolve().parent   # .../SPHERIA 2.0/spheria/
_PROJECT_ROOT = _SPHERIA_DIR.parent               # .../SPHERIA 2.0/
_EXT_ROOT     = _PROJECT_ROOT.parent              # .../extensions/  (widget_core lives here)
_LOG_DIR      = _PROJECT_ROOT / "logs"
_LOG_DIR.mkdir(exist_ok=True)
_ORB_LOG_FILE = _LOG_DIR / "orb_startup.log"

if str(_EXT_ROOT) not in sys.path:
    sys.path.insert(0, str(_EXT_ROOT))

from widget_core import hide_from_taskbar_later

# =================== CONSTANTS ===================
ORB_SIZE        = 600
WINDOW_OPACITY  = 160   # CSS handles the glass transparency; keep Qt window near-opaque
AUDIO_ENABLED   = True  # Set False to disable WASAPI loopback capture and save CPU

# =================== AUDIO / VISUAL TUNING ===================================
# Change any value here and restart Spheria. No other files need editing.

# ── Audio capture ─────────────────────────────────────────────────────────────
AUDIO_CHUNK        = 512    # Samples per buffer. Smaller = lower latency, slightly more CPU.
AUDIO_RMS_SCALE    = 18.0   # Raw RMS → 0–1 gain. Raise if orb feels unresponsive to quiet audio.
AUDIO_BASS_SCALE   = 4.0    # Bass FFT energy → 0–1 after n² normalisation. At 4.0, typical music sits
                            # in the 0.02–0.80 range — no clipping, so ratio detection works properly.
                            # Raise if the orb feels unresponsive; lower if values still clip to 1.0.

# ── Beat detection (runs in JS for best sync) ─────────────────────────────────
BEAT_THRESHOLD     = 1.6    # Bass energy ratio to fire a beat (raise if triggering on speech).
BEAT_COOLDOWN_MS   = 160    # Milliseconds locked after a beat fires (prevents double-firing).
MUSIC_CONF_SCALE   = 6.0    # hi-freq multiplier for music-vs-speech score. Lower = react more to speech.

# ── Volume-based intensity scaling ────────────────────────────────────────────
VOLUME_FULL_SCALE  = 0.35   # Normalised RMS treated as "full volume" — pulse intensity is 100% here.
VOLUME_MIN_GATE    = 0.04   # Below this normalised RMS the orb is treated as near-silence.

# ── Beat visual response ──────────────────────────────────────────────────────
BEAT_PULSE_SCALE   = 0.22   # Max orb scale expansion on a hard kick (0.10 = subtle, 0.35 = huge).
BEAT_PULSE_DECAY   = 0.82   # Per-frame decay (0.90 = long tail, 0.72 = snappy punch).
BASS_SWELL_SCALE   = 0.025  # Continuous bass contribution to orb scale (ambient breathing).
SPARKLE_BEAT_BURST = 6.0    # Sparkle orbit speed multiplier on beat hit.

# ── Audio smoothing ───────────────────────────────────────────────────────────
AUDIO_RMS_LERP     = 0.30   # RMS lerp speed each frame (higher = faster / jitterier).
AUDIO_BASS_LERP    = 0.25   # Bass lerp speed each frame.

# ── Terminal panel ────────────────────────────────────────────────────────────
TERMINAL_INSET_H   = 19     # Left/right inset % — larger = narrower terminal.
TERMINAL_INSET_V   = 26     # Top/bottom inset % — larger = shorter terminal.


def _dbg(msg: str):
    """Best-effort logger that works even when launched without a console."""
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    try:
        with open(_ORB_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    out = getattr(sys, "__stdout__", None)
    if out is not None:
        try:
            out.write(line + "\n")
            out.flush()
        except Exception:
            pass

# =================== POSITION PERSISTENCE ===================
_stem       = Path(__file__).stem
_pos_folder = _SPHERIA_DIR / "widget_positions"
_pos_folder.mkdir(exist_ok=True)
_STATE_FILE = str(_pos_folder / f"{_stem}.json")
_STATE_KEY  = "SpheriaOrb"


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


def _orb_has_saved_state() -> bool:
    st = _load_state()
    return "x" in st and "y" in st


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

# =================== ORB HTML ===================
def _build_orb_html(logo_src: str = "") -> str:
    """Build the orb HTML, optionally embedding a logo image as a data URL."""
    logo_tag = (
        f'<div class="logo-clip"><img id="logoImg" class="logo-img" src="{logo_src}" alt="" /></div>'
        if logo_src else
        ""
    )
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
  <style>
    :root {{
      --energy: 0.12;
      --r: 220; --g: 230; --b: 255;
      --scale: 1;
      --audio: 0;
    }}
    html, body {{
      width: 100%; height: 100%; margin: 0;
      background: transparent !important;
      overflow: hidden;
      font-family: 'Segoe UI', system-ui, sans-serif;
      user-select: none;
    }}
    .stage {{
      width: 100%; height: 100%;
      display: grid; place-items: center;
      background: transparent;
    }}
    .scene {{
      position: relative;
      width: min(100vw, 100vh);
      height: min(100vw, 100vh);
      transform: scale(var(--scale));
      will-change: transform;
      /* Clip to circle — prevents ring/canvas elements creating square corner artifacts */
      clip-path: circle(50% at 50% 50%);
    }}

    /* Sparkle canvas — sits beneath everything */
    #sparkleCanvas {{
      position: absolute; inset: 0;
      width: 100%; height: 100%;
      z-index: 0; pointer-events: none;
    }}

    /* 1. Background atmosphere — large radial glow, always visible at base */
    .atmosphere {{
      position: absolute; inset: 0; border-radius: 50%;
      background: radial-gradient(circle at 50% 50%,
        rgba(var(--r),var(--g),var(--b), 0.14) 0%,
        rgba(var(--r),var(--g),var(--b), 0.05) 55%,
        transparent 75%);
      filter: blur(28px);
      z-index: 1; pointer-events: none;
    }}

    /* 2. Outer ring wrapper — handles the pulse (shrink→expand).
          Pulled in tight: inset 3% puts it just outside the glass sphere (inset 6%). */
    .ring-outer-wrap {{
      position: absolute; inset: 3%;
      animation: ringPulse 9s ease-in-out infinite;
      z-index: 2; pointer-events: none;
    }}
    @keyframes ringPulse {{
      0%   {{ transform: scale(1.00); }}
      50%  {{ transform: scale(0.88); }}
      100% {{ transform: scale(1.00); }}
    }}
    /* Inner border: spins independently + subtle wobble (not a perfect circle) */
    .ring-outer {{
      position: absolute; inset: 0; border-radius: 50%;
      border: 1px solid rgba(var(--r),var(--g),var(--b), calc(0.22 + var(--energy) * 0.22));
      box-shadow:
        0 0 calc(10px + var(--energy) * 14px) rgba(var(--r),var(--g),var(--b), calc(0.10 + var(--energy) * 0.14)),
        inset 0 0 6px rgba(var(--r),var(--g),var(--b), calc(0.05 + var(--energy) * 0.08));
      animation: spinCCW 22s linear infinite, ringWobble 7s ease-in-out infinite alternate;
    }}
    /* Subtle organic wobble — small border-radius shifts so it's not a perfect circle */
    @keyframes ringWobble {{
      0%   {{ border-radius: 50% 50% 50% 50% / 50% 50% 50% 50%; }}
      20%  {{ border-radius: 52% 48% 51% 49% / 49% 51% 48% 52%; }}
      40%  {{ border-radius: 48% 52% 49% 51% / 52% 48% 51% 49%; }}
      60%  {{ border-radius: 51% 49% 52% 48% / 48% 52% 49% 51%; }}
      80%  {{ border-radius: 49% 51% 48% 52% / 51% 49% 52% 48%; }}
      100% {{ border-radius: 52% 48% 50% 50% / 50% 50% 48% 52%; }}
    }}
    /* Second outer ring — tighter, steady spin */
    .ring-outer2 {{
      position: absolute; inset: 5%; border-radius: 50%;
      border: 1px solid rgba(var(--r),var(--g),var(--b), calc(0.14 + var(--energy) * 0.18));
      box-shadow:
        0 0 calc(6px + var(--energy) * 10px) rgba(var(--r),var(--g),var(--b), calc(0.07 + var(--energy) * 0.10));
      animation: spinCW 35s linear infinite;
      z-index: 2; pointer-events: none;
    }}

    /* 3. Frosted glass sphere */
    .glass-orb {{
      position: absolute; inset: 6%; border-radius: 50%;
      background: radial-gradient(circle at 50% 50%,
        rgba(255,255,255,0.08), rgba(255,255,255,0.02) 80%);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid rgba(255,255,255,0.18);
      box-shadow:
        inset 0 0 70px rgba(var(--r),var(--g),var(--b), calc(0.12 + var(--energy) * 0.24)),
        inset 0 0 30px rgba(255,255,255, calc(0.03 + var(--energy) * 0.06)),
        0 0 calc(20px + var(--energy) * 40px) rgba(var(--r),var(--g),var(--b), calc(0.06 + var(--energy) * 0.14));
      z-index: 3; cursor: grab;
    }}
    .glass-orb:active {{ cursor: grabbing; }}

    /* 4. Gentle fluid wobble inside the sphere — slow & subtle */
    .glass-fluid {{
      position: absolute; inset: 6%;
      background: radial-gradient(circle at 42% 42%,
        rgba(255,255,255,0.04), rgba(var(--r),var(--g),var(--b), 0.06));
      border: 1px solid rgba(var(--r),var(--g),var(--b), calc(0.16 + var(--energy) * 0.20));
      animation: fluidWobble 16s ease-in-out infinite alternate;
      z-index: 4; pointer-events: none;
    }}
    @keyframes fluidWobble {{
      0%   {{ border-radius: 58% 42% 50% 50% / 50% 50% 58% 42%; }}
      33%  {{ border-radius: 47% 53% 44% 56% / 54% 46% 51% 49%; }}
      66%  {{ border-radius: 52% 48% 56% 44% / 44% 56% 45% 55%; }}
      100% {{ border-radius: 58% 42% 50% 50% / 50% 50% 58% 42%; }}
    }}

    /* 4b. Sphere inner container — clips moving light to sphere shape */
    .sphere-inner {{
      position: absolute; inset: 6%; border-radius: 50%; overflow: hidden;
      z-index: 5; pointer-events: none;
    }}
    /* Floating inner light — drifts slowly across the sphere interior */
    .inner-light {{
      position: absolute;
      width: 60%; height: 60%;
      top: -8%; left: 4%;
      border-radius: 50%;
      background: radial-gradient(circle,
        rgba(255,255,255, 0.26) 0%,
        rgba(255,255,255, 0.09) 40%,
        transparent 72%);
      filter: blur(20px);
      animation: innerLightDrift 22s ease-in-out infinite alternate;
    }}
    @keyframes innerLightDrift {{
      0%   {{ transform: translate(0%,   0%)   scale(1.00); opacity: 0.75; }}
      25%  {{ transform: translate(30%,  15%)  scale(0.88); opacity: 0.50; }}
      50%  {{ transform: translate(24%,  55%)  scale(1.06); opacity: 0.60; }}
      75%  {{ transform: translate(-10%, 40%)  scale(0.94); opacity: 0.45; }}
      100% {{ transform: translate(0%,   0%)   scale(1.00); opacity: 0.75; }}
    }}
    /* Energy-reactive inner colour bloom — pulses with state */
    .inner-glow {{
      position: absolute; inset: 0; border-radius: 50%;
      background: radial-gradient(circle at 50% 62%,
        rgba(var(--r),var(--g),var(--b), calc(0.10 + var(--energy) * 0.22)) 0%,
        rgba(var(--r),var(--g),var(--b), calc(0.04 + var(--energy) * 0.10)) 45%,
        transparent 72%);
      filter: blur(14px);
      animation: innerGlowPulse 9s ease-in-out infinite alternate;
    }}
    @keyframes innerGlowPulse {{
      0%   {{ opacity: 0.65; transform: scale(0.90); }}
      100% {{ opacity: 1.00; transform: scale(1.08); }}
    }}

    /* 5. Inner concentric rings — expanded outward, more atmospheric */
    .ring-a {{
      position: absolute; inset: 3%; border-radius: 50%;
      border: 1px dashed rgba(var(--r),var(--g),var(--b), calc(0.16 + var(--energy) * 0.18 + var(--audio) * 0.28));
      animation: spinCW 18s linear infinite;
      z-index: 5; pointer-events: none;
    }}
    .ring-b {{
      position: absolute; inset: 8%; border-radius: 50%;
      border: 1px solid rgba(var(--r),var(--g),var(--b), calc(0.13 + var(--energy) * 0.15 + var(--audio) * 0.22));
      box-shadow: 0 0 calc(4px + var(--energy) * 8px + var(--audio) * 14px) rgba(var(--r),var(--g),var(--b), calc(0.07 + var(--energy) * 0.09 + var(--audio) * 0.18));
      animation: spinCCW 28s linear infinite;
      z-index: 5; pointer-events: none;
    }}
    .ring-c {{
      position: absolute; inset: 14%; border-radius: 50%;
      border: 1px dashed rgba(var(--r),var(--g),var(--b), calc(0.09 + var(--energy) * 0.12));
      animation: spinCW 50s linear infinite;
      z-index: 5; pointer-events: none;
    }}

    @keyframes spinCW  {{ from {{ transform: rotate(0deg);   }} to {{ transform: rotate(360deg);  }} }}
    @keyframes spinCCW {{ from {{ transform: rotate(0deg);   }} to {{ transform: rotate(-360deg); }} }}

    /* 6. Logo — PURELY STATIC. No JS touches this element. */
    .logo-clip {{
      position: absolute; inset: 6%; border-radius: 50%;
      overflow: hidden; z-index: 6; pointer-events: none;
    }}
    .logo-img {{
      position: absolute;
      width: 188%; height: 188%;
      top: 50%; left: 50%;
      transform: translate(-50%, -50%);
      object-fit: contain;
      opacity: 0.05;
      mix-blend-mode: screen;
      /* No will-change, no animation — intentionally completely static */
    }}

    /* 7. Glass surface depth — shadows only, no static highlight gradient */
    .spherical-shine {{
      position: absolute; inset: 6%; border-radius: 50%;
      box-shadow:
        inset -24px -24px 60px rgba(0,0,0,0.22),
        inset 0 0 80px rgba(255,255,255,0.04);
      z-index: 7; pointer-events: none;
    }}

    /* 7b. Orbiting specular highlight — makes the orb look like it's slowly rotating.
            Clipped to sphere shape by overflow:hidden on the wrapper.
            Fades out when crossing the "back" (bottom half) — comes back bright on the front. */
    .shine-orbit-wrap {{
      position: absolute; inset: 6%; border-radius: 50%; overflow: hidden;
      z-index: 8; pointer-events: none;
    }}
    .shine-dot {{
      position: absolute;
      width: 56%; height: 56%;
      top: -12%; left: -8%;
      border-radius: 50%;
      background: radial-gradient(circle at 38% 38%,
        rgba(255,255,255, 0.50) 0%,
        rgba(255,255,255, 0.18) 22%,
        rgba(255,255,255, 0.04) 48%,
        transparent 68%);
      filter: blur(6px);
      opacity: 0.55;
      /* Position driven by JS updateShineWander() — no CSS animation */
    }}

    /* 8. Terminal wrapper — positioning only, centred in orb */
    .console-panel-wrap {{
      position: absolute;
      left: {TERMINAL_INSET_H}%; right: {TERMINAL_INSET_H}%;
      top: {TERMINAL_INSET_V}%; bottom: {TERMINAL_INSET_V}%;
      z-index: 10;
      pointer-events: none;
    }}
    /* Ghost-glass inset panel — almost invisible, carved into the orb */
    .console-panel {{
      position: absolute; inset: 0;
      border-radius: 80px;
      background: rgba(6, 10, 22, 0.14);
      backdrop-filter: blur(3px);
      -webkit-backdrop-filter: blur(3px);
      border: 1px solid rgba(0,0,0,0.20);
      border-top-color: rgba(255,255,255,0.07);
      border-left-color: rgba(255,255,255,0.04);
      box-shadow:
        inset 0 2px 14px rgba(0,0,0,0.35),
        inset 0 0 8px rgba(0,0,0,0.20),
        inset 0 0 16px rgba(var(--r),var(--g),var(--b), calc(0.01 + var(--energy) * 0.025 + var(--audio) * 0.035));
      overflow: hidden;
      display: flex; flex-direction: column;
      pointer-events: none;
    }}
    /* Minimal terminal chrome header — barely visible */
    .console-panel-bar {{
      flex-shrink: 0;
      height: 13px;
      background: rgba(255,255,255,0.010);
      border-bottom: 1px solid rgba(0,0,0,0.18);
      position: relative;
    }}
    /* Three traffic-light dots — pure CSS pseudo */
    .console-panel-bar::after {{
      content: '';
      position: absolute;
      top: 50%; left: 20px;
      transform: translateY(-50%);
      width: 4px; height: 4px; border-radius: 50%;
      background: rgba(255,255,255,0.08);
      box-shadow: 8px 0 0 rgba(255,255,255,0.06), 16px 0 0 rgba(255,255,255,0.04);
    }}
    .console {{
      flex: 1; min-height: 0;
      display: flex; flex-direction: column;
      background: transparent;
      overflow: hidden; pointer-events: none;
    }}
    .consoleBody {{
      flex: 1;
      overflow-y: auto;
      font-family: 'Consolas', 'Cascadia Code', 'Segoe UI', monospace;
      font-size: 14px; line-height: 1.55;
      color: rgba(215, 228, 255, 0.90);
      white-space: pre-wrap; word-break: break-word;
      text-align: left; padding: 5px 14px 7px;
      /* Lighter text shadow — readable but not overpowering */
      text-shadow:
        0 1px 2px rgba(0,0,0,0.80),
        0 0 8px rgba(0,0,0,0.55);
      scroll-behavior: smooth;
      user-select: text; cursor: text; pointer-events: auto;
      scrollbar-width: none; -ms-overflow-style: none;
    }}
    .consoleBody::-webkit-scrollbar {{ display: none; }}
  </style>
</head>
<body>
  <div class="stage">
    <div class="scene" id="scene">
      <canvas id="sparkleCanvas"></canvas>
      <div class="atmosphere"></div>
      <div class="ring-outer-wrap"><div class="ring-outer"></div></div>
      <div class="ring-outer2"></div>
      <div class="glass-orb"></div>
      <div class="glass-fluid"></div>
      <div class="sphere-inner">
        <div class="inner-glow"></div>
        <div class="inner-light"></div>
      </div>
      <div class="ring-a"></div>
      <div class="ring-b"></div>
      <div class="ring-c"></div>
      {logo_tag}
      <div class="spherical-shine"></div>
      <div class="shine-orbit-wrap"><div class="shine-dot" id="shineDot"></div></div>
      <div class="console-panel-wrap">
        <div class="console-panel">
          <div class="console-panel-bar"></div>
          <div class="console"><div class="consoleBody" id="consoleBody"></div></div>
        </div>
      </div>
    </div>
  </div>

<script>
/* ── Tuning constants — injected from Python at startup ─────────────────────
   Edit the Python constants at the top of widget_spheria_orb.py and restart. */
var CFG_BEAT_THRESHOLD  = {BEAT_THRESHOLD};
var CFG_BEAT_COOLDOWN   = {BEAT_COOLDOWN_MS};   /* ms */
var CFG_MUSIC_CONF      = {MUSIC_CONF_SCALE};
var CFG_VOL_FULL        = {VOLUME_FULL_SCALE};
var CFG_VOL_GATE        = {VOLUME_MIN_GATE};
var CFG_BEAT_SCALE      = {BEAT_PULSE_SCALE};
var CFG_BEAT_DECAY      = {BEAT_PULSE_DECAY};
var CFG_BASS_SWELL      = {BASS_SWELL_SCALE};
var CFG_SPARKS_BURST    = {SPARKLE_BEAT_BURST};
var CFG_RMS_LERP        = {AUDIO_RMS_LERP};
var CFG_BASS_LERP       = {AUDIO_BASS_LERP};

/* ══════════════════════════════════════════════════════════════════
   Module-level globals — always accessible from runJavaScript()
   ══════════════════════════════════════════════════════════════════ */
var _orbLines = [];
var _ORB_MAX  = 80;

function orbPushLine(s) {{
  var body = document.getElementById("consoleBody");
  if (!body) return;
  var parts = String(s == null ? "" : s).split("\\n");
  var atBottom = (body.scrollHeight - body.scrollTop) <= (body.clientHeight + 40);
  for (var i = 0; i < parts.length; i++) {{
    var p = parts[i];
    if (p.length > 0 && p.charCodeAt(p.length - 1) === 13) p = p.slice(0, -1);
    if (!p) continue;
    _orbLines.push(p);
    if (_orbLines.length > _ORB_MAX) _orbLines.shift();
  }}
  body.textContent = _orbLines.join("\\n");
  if (atBottom) body.scrollTop = body.scrollHeight;
}}

function orbClear() {{
  _orbLines.length = 0;
  var body = document.getElementById("consoleBody");
  if (body) body.textContent = "";
}}

/* ── Audio reactivity — called from Python AudioCaptureThread at ~RATE/CHUNK fps ──
   hi_ratio: raw 0–1 high-freq energy fraction (0=speech, 1=music with cymbals/air).
   Beat detection runs JS-side so it fires in the same animation frame. */
var _audioRms      = 0.0;
var _audioBass     = 0.0;
var _audioHiRatio  = 0.0;   /* music-vs-speech indicator sent from Python */
var _audioSeq      = 0;     /* increments each time Python sends new data */
function updateAudio(rms, bass, hiRatio) {{
  _audioRms     = rms;
  _audioBass    = bass;
  _audioHiRatio = hiRatio;
  _audioSeq++;
}}

/* ── Animation loop & QWebChannel (IIFE keeps these private) ── */
(function () {{

  /* ── Helper functions ── */
  function springStep(x, v, tgt, k, c, dt) {{
    var a = -k * (x - tgt) - c * v;
    v += a * dt; x += v * dt;
    return [x, v];
  }}
  function lerp(a, b, t) {{ return a + (b - a) * t; }}

  /* ── State definitions — muted energy values ── */
  var states = {{
    idle:      {{ r:220, g:230, b:255, energy:0.12 }},
    listening: {{ r:0,   g:210, b:230, energy:0.28 }},
    thinking:  {{ r:255, g:160, b:20,  energy:0.42 }},
    searching: {{ r:175, g:40,  b:240, energy:0.52 }},
    speaking:  {{ r:255, g:75,  b:20,  energy:0.65 }},
    success:   {{ r:20,  g:210, b:100, energy:0.45 }},
    error:     {{ r:255, g:20,  b:50,  energy:0.72 }},
    sleeping:  {{ r:70,  g:70,  b:85,  energy:0.02 }},
  }};

  var state   = "idle";
  var currC   = {{ r:220, g:230, b:255 }};
  var energyT = states.idle.energy;
  var energy  = energyT;
  var energyV = 0;
  var last    = performance.now();

  /* Smoothed audio values — lerped toward the globals each tick */
  var _smoothRms  = 0.0;
  var _smoothBass = 0.0;

  /* ── JS-side beat detection ──────────────────────────────────────────────
     Runs only when Python sends a fresh audio chunk (_audioSeq changes).
     This fires in the SAME animation frame the data arrives, giving the
     best possible latency (no extra Qt/WebEngine IPC round-trip for the beat). */
  var _beatPulse    = 0.0;
  var _beatCooldownMs = 0;    /* ms remaining in lockout */
  var _beatLastMs   = 0;      /* performance.now() at last beat check */
  var _bassHist     = [];
  var _BASS_HIST_MAX = 60;    /* ~1 s of bass history at ~60 fps of data */
  var _lastSeq      = -1;

  function _checkBeat(now) {{
    if (_audioSeq === _lastSeq) return;   /* no new data yet */
    var dt = now - _beatLastMs;
    _beatLastMs = now;
    _lastSeq = _audioSeq;

    /* Accumulate bass history */
    _bassHist.push(_audioBass);
    if (_bassHist.length > _BASS_HIST_MAX) _bassHist.shift();

    /* Decrement cooldown */
    if (_beatCooldownMs > 0) {{ _beatCooldownMs -= dt; return; }}
    if (_bassHist.length < 4) return;

    /* Rolling average over 1-s window */
    var avg = 0.0;
    for (var i = 0; i < _bassHist.length; i++) avg += _bassHist[i];
    avg /= _bassHist.length;
    if (avg < 1e-6) return;

    var ratio = _audioBass / avg;
    if (ratio > CFG_BEAT_THRESHOLD) {{
      /* Volume scaling: proportional to loudness, 0 below gate */
      var vol = (_audioRms <= CFG_VOL_GATE) ? 0.0
        : Math.min(1.0, _audioRms / Math.max(0.001, CFG_VOL_FULL));
      /* Music confidence: suppresses beats from speech but floors at 0.5 so
         bass-heavy music (no cymbals) still reacts well */
      var musicScale = Math.max(0.5, Math.min(1.0, _audioHiRatio * CFG_MUSIC_CONF));
      var strength = Math.min(1.0, (ratio - 1.0) / 2.5) * vol * musicScale;
      if (strength > 0.02) {{
        _beatPulse      = Math.max(_beatPulse, strength);
        _beatCooldownMs = CFG_BEAT_COOLDOWN;
      }}
    }}
  }}

  /* ── Sparkle particle system ── */
  var canvas = document.getElementById("sparkleCanvas");
  var W = 1, H = 1, cx = 0, cy = 0, R = 1;
  var ctx = canvas ? canvas.getContext("2d") : null;

  function resizeCanvas() {{
    var scene = document.getElementById("scene");
    if (!scene || !canvas) return;
    W = scene.offsetWidth  || 600;
    H = scene.offsetHeight || 600;
    canvas.width  = W;
    canvas.height = H;
    cx = W * 0.5;
    cy = H * 0.5;
    R  = Math.min(W, H) * 0.44;  /* orb radius ≈ inset 5% on each side */
  }}

  /* Initialise after a brief delay to ensure layout is complete */
  setTimeout(resizeCanvas, 120);
  window.addEventListener("resize", resizeCanvas);

  /* Build sparkle pool — mix of inner and atmospheric particles */
  var NUM_SPARKS = 72;
  var sparks = [];
  for (var i = 0; i < NUM_SPARKS; i++) {{
    /* Inner sparks: 0.25–0.75 R. Outer/atmospheric: 0.82–1.18 R */
    var inner = (Math.random() < 0.45);
    var r_frac = inner
      ? (0.25 + Math.random() * 0.50)
      : (0.82 + Math.random() * 0.36);
    sparks.push({{
      r_frac:        r_frac,
      angle:         Math.random() * Math.PI * 2,
      orbit_speed:   (Math.random() < 0.5 ? 1 : -1) * (0.003 + Math.random() * 0.010),
      twinkle_speed: 1.0 + Math.random() * 2.2,
      twinkle_phase: Math.random() * Math.PI * 2,
      size:          0.6 + Math.random() * 1.8,
      base_alpha:    inner
        ? (0.08 + Math.random() * 0.22)
        : (0.18 + Math.random() * 0.48),
    }});
  }}

  function drawSparkles(now, energy, r, g, b, audioAmt, beatPulse) {{
    if (!ctx || W <= 1) return;
    ctx.clearRect(0, 0, W, H);
    var t = now * 0.001;
    /* Brightness: ambient + state energy + gentle audio swell + beat flash */
    var energyBoost = 0.35 + energy * 0.65 + audioAmt * 0.50 + beatPulse * 0.90;
    for (var i = 0; i < sparks.length; i++) {{
      var sp = sparks[i];
      /* Speed: base orbit + state energy + subtle continuous audio + sharp beat burst */
      sp.angle += sp.orbit_speed * (1 + energy * 0.35 + audioAmt * 0.80 + beatPulse * CFG_SPARKS_BURST);
      var dist = sp.r_frac * R;
      var px   = cx + Math.cos(sp.angle) * dist;
      var py   = cy + Math.sin(sp.angle) * dist;

      /* Twinkle: smooth sine wave per particle */
      var tw    = 0.5 + 0.5 * Math.sin(t * sp.twinkle_speed + sp.twinkle_phase);
      var alpha = sp.base_alpha * (0.25 + 0.75 * tw) * energyBoost;
      alpha = Math.min(alpha, 0.92);

      /* Glow radius pulses with twinkle */
      var sz  = sp.size * (0.65 + 0.35 * tw);
      var gR  = sz * 3.5;

      /* Draw radial-gradient glow dot */
      var grad = ctx.createRadialGradient(px, py, 0, px, py, gR);
      grad.addColorStop(0,   "rgba(" + r + "," + g + "," + b + "," + alpha.toFixed(3) + ")");
      grad.addColorStop(0.35,"rgba(" + r + "," + g + "," + b + "," + (alpha * 0.45).toFixed(3) + ")");
      grad.addColorStop(1,   "rgba(" + r + "," + g + "," + b + ",0)");
      ctx.beginPath();
      ctx.arc(px, py, gR, 0, Math.PI * 2);
      ctx.fillStyle = grad;
      ctx.fill();
    }}
  }}

  /* ── Ring shine dot — small oval that occasionally orbits the outer ring ── */
  var _shineCycleDur  = 22.0;  /* seconds between appearances */
  var _shineVisDur    =  4.5;  /* seconds the dot stays visible */
  var _shineSpeed     = (2 * Math.PI) / 18.0;  /* orbit: 18 s per revolution */
  var _shineStartOff  = Math.random() * _shineCycleDur;  /* randomise first appearance */

  function drawRingShine(now, r, g, b) {{
    if (!ctx || W <= 1) return;

    var t     = now * 0.001;
    /* Phase within the appearance cycle (0–1). Offset so first dot doesn't appear on launch */
    var phase = ((t + _shineStartOff) % _shineCycleDur) / _shineCycleDur;
    var visFrac = _shineVisDur / _shineCycleDur;
    if (phase > visFrac) return;  /* not in the visible window */

    /* Bell-curve alpha: 0 → 1 → 0 across the visible window */
    var innerFrac = phase / visFrac;
    var dotAlpha  = Math.sin(innerFrac * Math.PI);
    if (dotAlpha < 0.02) return;

    /* Orbit angle — advances continuously (not gated by visibility window) */
    var angle = t * _shineSpeed;

    /* Radius: right on the outer ring edge (ring-outer-wrap has inset 3% → outer edge at 97% of scene_half,
       but pulse animation shrinks to 88%. We target ~93% to sit on/just inside the ring most of the time.) */
    var dotRadius = Math.min(cx, cy) * 0.93;  /* 93 % of scene half — tight to the ring */

    var dx = cx + Math.cos(angle) * dotRadius;
    var dy = cy + Math.sin(angle) * dotRadius;

    /* Tangent angle so the oval points along the direction of travel */
    var tang = angle + Math.PI * 0.5;

    ctx.save();
    ctx.translate(dx, dy);
    ctx.rotate(tang);
    ctx.scale(2.8, 1);  /* stretch into an oval along the travel direction */

    var bright = (dotAlpha * 0.92).toFixed(3);
    var mid    = (dotAlpha * 0.55).toFixed(3);
    var gR = 5;
    var g2 = ctx.createRadialGradient(0, 0, 0, 0, 0, gR);
    g2.addColorStop(0,   "rgba(255,255,255," + bright + ")");
    g2.addColorStop(0.35,"rgba(" + r + "," + g + "," + b + "," + mid + ")");
    g2.addColorStop(1,   "rgba(" + r + "," + g + "," + b + ",0)");
    ctx.beginPath();
    ctx.arc(0, 0, gR, 0, Math.PI * 2);
    ctx.fillStyle = g2;
    ctx.fill();
    ctx.restore();
  }}

  /* ── Specular highlight wander — JS-driven non-repeating path ── */
  /* Three slow sines per axis with mutually-irrational periods so the path
     never settles into a loop. Stays in the upper-front hemisphere. */
  var _shineDotEl = null;
  function updateShineWander(t) {{
    if (!_shineDotEl) _shineDotEl = document.getElementById("shineDot");
    if (!_shineDotEl) return;
    /* X: centre ~22%, wanders ±26% — left-to-right across upper sphere */
    var wx = 22
      + Math.sin(t / 38.7) * 14
      + Math.sin(t / 61.3) *  9
      + Math.sin(t / 89.1) *  5;
    /* Y: centre ~5%, wanders ±20% — stays in upper half, occasionally dips centre */
    var wy = 5
      + Math.sin(t / 42.9) * 12
      + Math.sin(t / 71.3) *  7
      + Math.sin(t / 97.7) *  4;
    _shineDotEl.style.transform = "translate(" + wx.toFixed(2) + "%, " + wy.toFixed(2) + "%)";
  }}

  /* ── QWebChannel ── */
  function initChannel() {{
    if (typeof QWebChannel === "undefined") return;
    new QWebChannel(qt.webChannelTransport, function(channel) {{
      var backend = channel.objects.backend;
      backend.stateChanged.connect(function(s) {{
        state   = String(s).toLowerCase();
        if (states[state]) energyT = states[state].energy;
      }});
      backend.consoleLine.connect(orbPushLine);
      backend.clearSignal.connect(orbClear);
      backend.ready();
    }});
  }}

  /* ── Main animation loop ── */
  function tick(now) {{
    var dt = Math.min(0.033, (now - last) / 1000);
    last = now;

    /* Energy spring — softer spring constants for smoother transitions */
    var sp  = springStep(energy, energyV, energyT, 22, 8, dt);
    energy  = Math.max(0, Math.min(1, sp[0]));
    energyV = sp[1];

    /* Color lerp toward target state */
    var tgtC = states[state] || states.idle;
    var cf   = 1 - Math.exp(-4 * dt);
    currC.r  = lerp(currC.r, tgtC.r, cf);
    currC.g  = lerp(currC.g, tgtC.g, cf);
    currC.b  = lerp(currC.b, tgtC.b, cf);

    var rr = Math.round(currC.r);
    var gg = Math.round(currC.g);
    var bb = Math.round(currC.b);
    var ds = document.documentElement.style;
    ds.setProperty("--r",      rr);
    ds.setProperty("--g",      gg);
    ds.setProperty("--b",      bb);
    ds.setProperty("--energy", energy.toFixed(4));

    /* Audio smoothing — _audioBass is now properly FFT-normalised (not clipped) */
    _smoothRms  = lerp(_smoothRms,  _audioRms,                             CFG_RMS_LERP);
    _smoothBass = lerp(_smoothBass, Math.min(1.0, _audioBass * 20.0),      CFG_BASS_LERP);
    ds.setProperty("--audio", _smoothRms.toFixed(4));

    /* ── Beat detection — JS-side, fires in same frame as new audio data ── */
    _checkBeat(now);
    _beatPulse *= CFG_BEAT_DECAY;   /* smooth decay each animation frame */

    /* Orb breathe: gentle ambient sine + continuous bass swell + beat kick */
    var t      = now * 0.001;
    var breath = 1.0
      + Math.sin(t * (1.1 + energy * 1.2)) * (0.004 + energy * 0.007)
      + _smoothBass * CFG_BASS_SWELL
      + _beatPulse  * CFG_BEAT_SCALE;
    ds.setProperty("--scale", breath.toFixed(4));

    /* NOTE: Logo is intentionally NOT animated here.
       The logo-img element is purely static CSS. */

    /* Draw sparkle particles, ring shine dot, and specular wander */
    drawSparkles(now, energy, rr, gg, bb, _smoothRms, _beatPulse);
    drawRingShine(now, rr, gg, bb);
    updateShineWander(t);

    requestAnimationFrame(tick);
  }}

  initChannel();
  requestAnimationFrame(tick);
}}());
</script>
</body>
</html>
"""


# =================== AUDIO CAPTURE (WASAPI loopback → JS visualiser) ===================
class AudioCaptureThread(QThread):
    """
    Captures audio from the Windows default output device via WASAPI loopback.
    Emits (rms, bass_energy, high_energy) tuples at ~30 fps for the orb to visualise.

    Requires: pip install pyaudiowpatch numpy
    Silently no-ops if either dependency is missing or loopback device not found.
    """
    audio_data = pyqtSignal(float, float, float)   # rms_n, bass_n, hi_ratio  (all 0.0–1.0)

    def run(self):
        try:
            import pyaudiowpatch as pyaudio
            import numpy as np
        except ImportError as _ie:
            _dbg(f"AudioCapture: import failed — {_ie}")
            return

        _dbg("AudioCapture: starting")
        p = pyaudio.PyAudio()
        try:
            loopback = None

            # ── Method 1: pyaudiowpatch direct helper (cleanest) ──────────────
            if hasattr(p, "get_default_wasapi_loopback"):
                try:
                    loopback = p.get_default_wasapi_loopback()
                    _dbg(f"AudioCapture: helper → '{loopback.get('name')}'")
                except Exception as _e1:
                    _dbg(f"AudioCapture: helper failed — {_e1}")

            # ── Method 2: enumerate WASAPI host API ───────────────────────────
            if loopback is None:
                try:
                    wasapi_info     = p.get_host_api_info_by_type(pyaudio.paWASAPI)
                    default_out_idx = wasapi_info.get("defaultOutputDevice", -1)
                    if default_out_idx >= 0:
                        default_out = p.get_device_info_by_index(default_out_idx)
                        for i in range(p.get_device_count()):
                            dev = p.get_device_info_by_index(i)
                            if (dev.get("name") == default_out.get("name")
                                    and dev.get("isLoopbackDevice")):
                                loopback = dev
                                _dbg(f"AudioCapture: enum → '{dev.get('name')}'")
                                break
                except Exception as _e2:
                    _dbg(f"AudioCapture: WASAPI enum failed — {_e2}")

            # ── Method 3: first available loopback ────────────────────────────
            if loopback is None:
                for i in range(p.get_device_count()):
                    dev = p.get_device_info_by_index(i)
                    if dev.get("isLoopbackDevice") and dev.get("maxInputChannels", 0) > 0:
                        loopback = dev
                        _dbg(f"AudioCapture: fallback → '{dev.get('name')}'")
                        break

            if loopback is None:
                _dbg("AudioCapture: no loopback device found — audio viz disabled")
                return

            CHUNK = AUDIO_CHUNK
            RATE  = int(loopback.get("defaultSampleRate", 44100))
            CHANS = max(1, min(2, int(loopback.get("maxInputChannels", 2))))

            stream = p.open(
                format=pyaudio.paFloat32,
                channels=CHANS,
                rate=RATE,
                input=True,
                input_device_index=int(loopback["index"]),
                frames_per_buffer=CHUNK,
            )
            _dbg(f"AudioCapture: streaming {RATE}Hz {CHANS}ch")

            while not self.isInterruptionRequested():
                try:
                    # stream.read blocks for CHUNK/RATE seconds naturally — no sleep needed.
                    # With AUDIO_CHUNK=512 @ 44100 Hz that's ~11.6 ms per chunk (~86 fps).
                    raw = stream.read(CHUNK, exception_on_overflow=False)
                except Exception:
                    break

                samples = np.frombuffer(raw, dtype=np.float32)

                # ── Stereo → mono mixdown (must happen before FFT) ─────────────
                # WASAPI loopback is almost always stereo (CHANS=2). Without this,
                # the FFT runs on interleaved [L0,R0,L1,R1,...] samples, treating
                # them as a mono signal at 2× the real sample rate — bass bin
                # positions and magnitudes are completely wrong.
                if CHANS == 2 and len(samples) >= 2:
                    samples = (samples[0::2] + samples[1::2]) * 0.5

                # ── Overall RMS (ambient loudness) ───────────────────────────
                rms   = float(np.sqrt(np.mean(samples ** 2) + 1e-12))
                rms_n = min(1.0, rms * AUDIO_RMS_SCALE)

                # ── FFT — full spectrum for bass and music-vs-speech heuristic ─
                n   = min(len(samples), 1024)
                fft = np.abs(np.fft.rfft(samples[:n]))
                nb  = len(fft)

                # Bass band (0–300 Hz) — sent to JS for beat detection.
                # Divide by n² to normalise the FFT scale (numpy rfft is unnormalised;
                # a tone of amplitude A gives magnitude A·n/2 per bin, so energy ∝ n²).
                # Without this, bass_n clips to 1.0 for all real audio and beats are invisible.
                bass_bins   = max(1, int(nb * 300 / max(RATE // 2, 1)))
                bass_energy = float(np.mean(fft[:bass_bins] ** 2) + 1e-12) / float(n * n)
                bass_n      = min(1.0, float(np.sqrt(bass_energy)) * AUDIO_BASS_SCALE)

                # High-frequency ratio (4 kHz+) — music-vs-speech indicator.
                # Speech sits in 100 Hz–3 kHz. Music extends above 4 kHz
                # (cymbals, hi-hats, reverb, air). JS scales this into a
                # music confidence score and applies it to beat strength.
                hi_bin = max(1, int(nb * 4000 / max(RATE // 2, 1)))
                if hi_bin < nb:
                    hi_e     = float(np.mean(fft[hi_bin:] ** 2) + 1e-12)
                    tot_e    = float(np.mean(fft        ** 2) + 1e-12)
                    hi_ratio = min(1.0, hi_e / tot_e)
                else:
                    hi_ratio = 0.0

                # Beat detection is JS-side — Python just ships raw measurements.
                # arg order: rms_n, bass_n, hi_ratio  (JS updateAudio matches)
                self.audio_data.emit(rms_n, bass_n, hi_ratio)

            stream.stop_stream()
            stream.close()

        except Exception as e:
            _dbg(f"AudioCapture error: {e}")
        finally:
            p.terminate()


# =================== BACKEND (Python ↔ JS bridge) ===================
class OrbBackend(QObject):
    stateChanged = pyqtSignal(str)
    consoleLine  = pyqtSignal(str)
    clearSignal  = pyqtSignal()

    @pyqtSlot()
    def ready(self):
        pass   # QWebChannel wired; consoleLine / clearSignal now active in JS

    def emit_state(self, s: str):
        self.stateChanged.emit(str(s))

    def emit_clear(self):
        self.clearSignal.emit()


# =================== TEE STDOUT (pipe Python stdout → orb terminal) ===================
class TeeStdout:
    """Intercepts sys.stdout/stderr and forwards each complete line to push_fn.

    push_fn is SpheriaOrbWindow.push_line — a thread-safe deque append.
    The deque is drained on the main thread by a 50 ms QTimer, completely
    bypassing any signal/channel complexity.
    """

    def __init__(self, push_fn, also_to=None):
        self.push_fn = push_fn
        self.also_to = also_to
        self._buf    = ""

    def write(self, s):
        if s is None:
            return
        if self.also_to is not None:
            try:
                self.also_to.write(s)
            except Exception:
                pass
        self._buf += str(s)
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            line = line.rstrip("\r")
            if line:
                self.push_fn(line)

    def flush(self):
        if self.also_to is not None:
            try:
                self.also_to.flush()
            except Exception:
                pass
        if self._buf.strip():
            self.push_fn(self._buf.strip())
        self._buf = ""

    def isatty(self):
        return False

    def fileno(self):
        raise OSError("TeeStdout is not a real file")


# =================== WEB HELPERS ===================
class _TransparentPage(QWebEnginePage):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackgroundColor(QColor(0, 0, 0, 0))


class _TransparentView(QWebEngineView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("background: transparent;")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)


# =================== ORB WINDOW ===================
class SpheriaOrbWindow(QWidget):
    """
    Standalone 3D frosted-glass sphere window.
    Exposes push_line(), set_state(), clear(), init_stdout().
    orbClicked is emitted when the user clicks without dragging — the chat
    widget connects to this to activate itself and focus the input field.
    """
    orbClicked = pyqtSignal()   # emitted on tap/click (no drag)

    def __init__(self):
        super().__init__()
        _dbg("Orb init start")
        self.setWindowTitle("Spheria Orb")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnBottomHint
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.setWindowOpacity(WINDOW_OPACITY / 255.0)

        app = QApplication.instance()
        if app:
            app.setStyleSheet(TOOLTIP_STYLE)

        # Drag state (widget_core pattern — 4px threshold)
        self._dragging      = False
        self._drag_pending  = False
        self._drag_origin   = QPoint()
        self._drag_off      = QPoint()
        self._drag_threshold = 4

        # ── Pending-lines deque + flush timer ────────────────────────────────
        # push_line() is called from any thread — deque.append is atomic in
        # CPython. The QTimer fires only on the main thread and drains the
        # deque via runJavaScript once the page has loaded.
        self._pending: deque = deque()
        self._page_ready     = False

        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(40)   # drain every 40 ms
        self._flush_timer.timeout.connect(self._flush_pending)
        self._flush_timer.start()

        # Audio capture — only started when AUDIO_ENABLED; set False to save CPU
        if AUDIO_ENABLED:
            self._audio_thread = AudioCaptureThread(self)
            self._audio_thread.audio_data.connect(self._on_audio_data)
            self._audio_thread.start()
        else:
            self._audio_thread = None
            _dbg("AudioCapture: disabled by AUDIO_ENABLED=False")

        # WebEngine setup — MUST store self._page to prevent Python GC from
        # collecting the page wrapper and silently disconnecting loadFinished.
        self.backend = OrbBackend()
        self.view    = _TransparentView(self)
        self._page   = _TransparentPage(self.view)
        self.view.setPage(self._page)

        self.channel = QWebChannel(self._page)
        self.channel.registerObject("backend", self.backend)
        self._page.setWebChannel(self.channel)
        self._page.loadFinished.connect(self._on_page_loaded)

        # Load splash logo as base64 data URL
        logo_src = ""
        logo_path = _SPHERIA_DIR / "splash_logo.png"
        if logo_path.exists():
            try:
                with open(logo_path, "rb") as _f:
                    _b64 = base64.b64encode(_f.read()).decode()
                logo_src = f"data:image/png;base64,{_b64}"
            except Exception:
                pass

        # Write HTML to temp file (QWebChannel requires file:// URL)
        fd, self._html_tmp = tempfile.mkstemp(suffix=".html", prefix="spheria_orb_")
        os.close(fd)
        with open(self._html_tmp, "w", encoding="utf-8") as f:
            f.write(_build_orb_html(logo_src))
        self.view.load(QUrl.fromLocalFile(self._html_tmp))

        # Install event filter so drag works through the webview
        self.view.installEventFilter(self)
        for child in self.view.children():
            child.installEventFilter(self)

        # Layout — webview fills the full window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.view)

        # Restore position or use default
        st = _load_state()
        self.resize(ORB_SIZE, ORB_SIZE)
        if "x" in st and "y" in st:
            self.move(int(st["x"]), int(st["y"]))
        self._ensure_on_screen()

        # Internal stdout state
        self._real_stdout = None
        self._real_stderr = None

        # WIDGETS.md: taskbar hiding must be last
        hide_from_taskbar_later(self)
        _dbg("Orb init complete")

    def _ensure_on_screen(self):
        """If saved coordinates are stale/off-screen, center the orb on the primary display."""
        app = QApplication.instance()
        if app is None:
            return
        frame = self.frameGeometry()
        for screen in app.screens():
            inter = frame.intersected(screen.availableGeometry())
            if inter.width() >= 120 and inter.height() >= 120:
                return
        scr = app.primaryScreen().availableGeometry()
        self.move(
            scr.center().x() - self.width() // 2,
            scr.center().y() - self.height() // 2,
        )
        self._persist_pos()
        _dbg("Orb was off-screen; moved to primary screen center")

    # ── Page load ────────────────────────────────────────────────────────────

    @pyqtSlot(bool)
    def _on_page_loaded(self, ok: bool):
        """Page HTML + JS parsed. Mark ready so the flush timer can run JS."""
        self._page_ready = True
        _dbg(f"loadFinished ok={ok} _page_ready=True")

    # ── Line flush (main-thread timer) ────────────────────────────────────────

    @pyqtSlot()
    def _flush_pending(self):
        """Drain _pending deque → runJavaScript. Called every 40 ms on main thread."""
        if not self._page_ready or not self._pending:
            return
        page = self._page
        while self._pending:
            try:
                line = self._pending.popleft()
            except IndexError:
                break
            if line == "\x00CLEAR\x00":
                page.runJavaScript("orbClear();")
            else:
                page.runJavaScript(f"orbPushLine({json.dumps(line)});")

    @pyqtSlot(float, float, float)
    def _on_audio_data(self, rms_n: float, bass_n: float, hi_ratio: float):
        """Forward audio measurements to JS so the orb can react in real time."""
        if self._page_ready:
            self._page.runJavaScript(
                f"updateAudio({rms_n:.4f},{bass_n:.4f},{hi_ratio:.4f});"
            )

    # ── Public API ───────────────────────────────────────────────────────────

    def push_line(self, line: str):
        """Thread-safe. Appends to deque; flush timer drains on main thread."""
        self._pending.append(str(line))

    def set_state(self, state: str):
        """Set orb visual state: idle / thinking / searching / success / error / sleeping."""
        self.backend.emit_state(state)

    def clear(self):
        """Clear the orb terminal."""
        self._pending.clear()
        if self._page_ready:
            self._page.runJavaScript("orbClear();")
        else:
            # schedule it: push a sentinel that clears when flushed
            self._pending.appendleft("\x00CLEAR\x00")

    def init_stdout(self, also_to=None):
        """Redirect sys.stdout + sys.stderr → orb terminal via TeeStdout."""
        self._real_stdout = sys.stdout
        self._real_stderr = sys.stderr
        sys.stdout = TeeStdout(self.push_line, also_to=also_to or sys.__stdout__)
        sys.stderr = TeeStdout(self.push_line, also_to=also_to or sys.__stderr__)

    # ── Context menu ────────────────────────────────────────────────────────

    def _show_context_menu(self, global_pos):
        m = QMenu(self)
        m.setStyleSheet(CONTEXT_MENU_STYLE)
        a = QAction("Close Orb", self)
        a.triggered.connect(self.close)
        m.addAction(a)
        m.exec(global_pos)

    # ── Persistence ─────────────────────────────────────────────────────────

    def _persist_pos(self):
        tl = self.frameGeometry().topLeft()
        _save_state({"x": int(tl.x()), "y": int(tl.y())})

    # ── WIDGETS.md: stay on bottom ───────────────────────────────────────────

    def showEvent(self, e):
        super().showEvent(e)
        try:
            import ctypes
            import ctypes.wintypes as wt
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowPos(
                wt.HWND(hwnd), wt.HWND(1), 0, 0, 0, 0,
                0x0002 | 0x0001 | 0x0010   # SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
        except Exception:
            pass

    def closeEvent(self, e):
        self._flush_timer.stop()
        if self._audio_thread is not None:
            self._audio_thread.requestInterruption()
            self._audio_thread.wait(500)
        self._persist_pos()
        try:
            if self._real_stdout is not None:
                sys.stdout = self._real_stdout
                sys.stderr = self._real_stderr
        except Exception:
            pass
        try:
            if os.path.exists(self._html_tmp):
                os.remove(self._html_tmp)
        except Exception:
            pass
        super().closeEvent(e)

    # ── Drag via event filter (webview captures all mouse events) ────────────

    def eventFilter(self, obj, ev):
        t = ev.type()

        if t == QEvent.Type.MouseButtonPress:
            if ev.button() == Qt.MouseButton.RightButton:
                self._show_context_menu(ev.globalPosition().toPoint())
                return True
            if ev.button() == Qt.MouseButton.LeftButton:
                self._drag_pending = True
                self._drag_origin  = ev.globalPosition().toPoint()
                self._drag_off     = self.mapFromGlobal(ev.globalPosition().toPoint())

        elif t == QEvent.Type.MouseMove:
            gpt = ev.globalPosition().toPoint()
            if self._drag_pending and not self._dragging:
                delta = gpt - self._drag_origin
                if abs(delta.x()) >= self._drag_threshold or abs(delta.y()) >= self._drag_threshold:
                    self._dragging     = True
                    self._drag_pending = False
            if self._dragging:
                self.move(gpt - self._drag_off)
                return True

        elif t == QEvent.Type.MouseButtonDblClick:
            if ev.button() == Qt.MouseButton.LeftButton:
                # Double-click: clear the orb terminal (mirrors logo double-click in chat widget)
                self._dragging     = False
                self._drag_pending = False
                self.clear()
                return True

        elif t == QEvent.Type.MouseButtonRelease:
            if ev.button() == Qt.MouseButton.LeftButton:
                was_dragging   = self._dragging
                self._dragging = False
                self._drag_pending = False
                if was_dragging:
                    self._persist_pos()
                    return True
                else:
                    # Single click (no drag) — notify chat widget to focus input
                    self.orbClicked.emit()

        return super().eventFilter(obj, ev)


# =================== ENTRY POINT ===================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = SpheriaOrbWindow()
    if not _orb_has_saved_state():
        scr = app.primaryScreen().availableGeometry()
        w.move(scr.center().x() - w.width() // 2, scr.center().y() - w.height() // 2)
    w.show()
    sys.exit(app.exec())
