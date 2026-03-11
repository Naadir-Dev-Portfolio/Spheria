"""
google_home_tts.py
==================
Cast text-to-speech audio to a Google Home / Chromecast speaker.

Design goals:
- Callable as a reusable tool function by other agents.
- Safe standalone mode with a hardcoded sample sentence.
- Temporary cast assets are always cleaned up.
- Optional caller-controlled persistence for replay/debugging.
"""

from __future__ import annotations

import asyncio
import contextlib
import http.server
import os
from pathlib import Path
import shutil
import socket
import socketserver
import tempfile
import threading
import time
from functools import partial


DEFAULT_SPEAKER_NAME = "Studio speaker"
DEFAULT_VOLUME = 0.3
DEFAULT_PORT = 8099
DEFAULT_TEXT = (
    "This is a Chromecast text to speech tool test from SPHERIA 2.0."
)
DISCOVERY_ATTEMPTS = 4
DISCOVERY_RETRY_DELAY_SECONDS = 2.0

# Voice engine toggles:
# - Set EDGE_TTS_ENABLED / GTTS_ENABLED to control which synthesizer(s) are allowed.
# - If both are True: Edge TTS is tried first, then gTTS fallback on failure.
# - If EDGE_TTS_ENABLED is False and GTTS_ENABLED is True: gTTS is used directly.
# - If GTTS_ENABLED is False and Edge TTS fails: speech is skipped silently (no cast attempt).
# - If both are False: speech is skipped silently.
EDGE_TTS_ENABLED = True
GTTS_ENABLED = True

# Edge TTS voice profile (used only when EDGE_TTS_ENABLED is True)
EDGE_TTS_VOICE = "en-GB-SoniaNeural"
EDGE_TTS_RATE = "-7%"
EDGE_TTS_VOLUME = "+3%"
EDGE_TTS_PITCH = "-1Hz"
START_CHIME_ENABLED = True
END_CHIME_ENABLED = True
START_CHIME_DELAY_SECONDS = 0.0
END_CHIME_DELAY_SECONDS = 0.2
START_CHIME_MAX_WAIT_SECONDS = 2.0
END_CHIME_MAX_WAIT_SECONDS = 20

SOUNDS_DIR = Path(__file__).with_name("sounds")
OPEN_CHIME_SOURCE = SOUNDS_DIR / "open.mp3"
END_CHIME_SOURCE = SOUNDS_DIR / "end.mp3"
BRIEFING_MP3_PATH = SOUNDS_DIR / "briefing.mp3"
BRIEFING_BACKUP_ENABLED = True

# Standalone test mode:
# - "text": synthesize and cast DEFAULT_TEXT
# - "last_briefing_mp3": cast SOUNDS_DIR/briefing.mp3 from the latest intel run
STANDALONE_TEST_SOURCE = "last_briefing_mp3"


def _news_format_plain(text: str) -> str:
    """Apply light formatting for clearer spoken cadence."""
    text = text.strip().replace("\r\n", "\n")
    text = text.replace("\n\n", "\n\n...\n\n")
    text = text.replace(". ", ".\n")
    return text


async def _edge_tts_save(text: str, mp3_path: str):
    import edge_tts

    tts = edge_tts.Communicate(
        text=_news_format_plain(text),
        voice=EDGE_TTS_VOICE,
        rate=EDGE_TTS_RATE,
        volume=EDGE_TTS_VOLUME,
        pitch=EDGE_TTS_PITCH,
    )
    await tts.save(mp3_path)


def _synthesize_edge_tts(text: str, mp3_path: str):
    """Try synthesizing with Edge TTS. Returns (ok, error_msg)."""
    try:
        asyncio.run(_edge_tts_save(text, mp3_path))
        return True, None
    except RuntimeError:
        # Fallback for environments that already have an active event loop.
        try:
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(_edge_tts_save(text, mp3_path))
            finally:
                loop.close()
            return True, None
        except Exception as e:
            return False, str(e)
    except Exception as e:
        return False, str(e)


def _synthesize_gtts(text: str, mp3_path: str):
    """Try synthesizing with gTTS. Returns (ok, error_msg)."""
    try:
        from gtts import gTTS

        gTTS(text).save(mp3_path)
        return True, None
    except Exception as e:
        return False, str(e)


def _get_local_ip() -> str:
    """Return the LAN IP used for outbound traffic."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    finally:
        s.close()


class _ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def _start_temp_http_server(directory: str, port: int):
    """Serve a directory over HTTP in a daemon thread."""
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=directory)
    httpd = _ReusableTCPServer(("", port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd


def _play_clip_and_wait(mc, media_url: str, content_type: str = "audio/mpeg", max_wait_seconds: int = 20):
    """
    Play a clip and wait for it to complete.
    This guards against initial None/UNKNOWN statuses that can otherwise cause
    immediate early-exit and clip interruption.
    """
    mc.play_media(media_url, content_type)
    mc.block_until_active()

    started = False
    start = time.time()
    while time.time() - start < 6:
        mc.update_status()
        state = getattr(mc.status, "player_state", None)
        if state in ("PLAYING", "BUFFERING"):
            started = True
            break
        time.sleep(0.2)

    if not started:
        # Give the device a brief chance to output short cues even when status
        # reporting is inconsistent.
        time.sleep(1.0)
        return

    start = time.time()
    while time.time() - start < max_wait_seconds:
        mc.update_status()
        state = getattr(mc.status, "player_state", None)
        if state in (None, "IDLE", "UNKNOWN"):
            break
        time.sleep(0.2)


def _play_main_brief_and_wait(
    mc,
    media_url: str,
    content_type: str = "audio/mpeg",
    start_timeout_seconds: int = 30,
    max_wait_seconds: int = 120,
):
    """
    Play the main TTS brief and report whether it started and finished cleanly.
    Uses a small debounce for IDLE/UNKNOWN to avoid false "finished" detections.
    """
    mc.play_media(media_url, content_type)
    mc.block_until_active()

    started = False
    start = time.time()
    while time.time() - start < start_timeout_seconds:
        mc.update_status()
        state = getattr(mc.status, "player_state", None)
        if state in ("PLAYING", "BUFFERING"):
            started = True
            break
        time.sleep(0.5)

    if not started:
        return False, False

    started_at = time.time()
    idle_streak = 0
    start = time.time()
    while time.time() - start < max_wait_seconds:
        mc.update_status()
        state = getattr(mc.status, "player_state", None)

        if state in ("PLAYING", "BUFFERING", "PAUSED"):
            idle_streak = 0
        elif state in (None, "IDLE", "UNKNOWN"):
            # Ignore initial state noise right after playback starts.
            if time.time() - started_at < 2.0:
                time.sleep(0.5)
                continue
            idle_streak += 1
            if idle_streak >= 3:
                return True, True
        else:
            idle_streak = 0

        time.sleep(0.5)

    # Timed out waiting for completion, but playback did start.
    return True, False


def _clamp_volume(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _estimate_tts_duration_seconds(text: str) -> int:
    """
    Rough speech-length estimate to avoid timing out long brief playback.
    Assumes ~155 words per minute with extra buffer for pauses/chimes.
    """
    words = len((text or "").split())
    if words <= 0:
        return 120
    seconds = int((words / 155.0) * 60.0)
    buffered = seconds + 45
    return max(120, min(900, buffered))


def _rollover_saved_mp3(current_path: Path, previous_path: Path, backups_dir: Path):
    """
    Preserve an existing saved mp3 before overwriting it.
    - Copies to <name>_previous.mp3
    - Optionally writes a timestamped backup in sounds/backups/
    """
    if not current_path.exists():
        return

    with contextlib.suppress(Exception):
        shutil.copy2(str(current_path), str(previous_path))

    if BRIEFING_BACKUP_ENABLED:
        with contextlib.suppress(Exception):
            backups_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            backup_path = backups_dir / f"{current_path.stem}_{stamp}.mp3"
            shutil.copy2(str(current_path), str(backup_path))


def _normalize_speaker_name(name: str) -> str:
    return (name or "").strip().lower()


def _discover_speaker_with_retries(pychromecast, speaker_name: str):
    """
    Retry Chromecast discovery to reduce intermittent mDNS misses.
    Returns (cast, browser, discovered_names).
    """
    target = _normalize_speaker_name(speaker_name)
    discovered_names: list[str] = []

    for attempt in range(1, max(1, int(DISCOVERY_ATTEMPTS)) + 1):
        chromecasts, browser = pychromecast.get_chromecasts()
        names = sorted({cc.name for cc in chromecasts if getattr(cc, "name", "")})
        if names:
            discovered_names = names

        cast = next((cc for cc in chromecasts if cc.name == speaker_name), None)
        if not cast:
            cast = next(
                (cc for cc in chromecasts if _normalize_speaker_name(getattr(cc, "name", "")) == target),
                None,
            )
        if cast:
            return cast, browser, discovered_names

        with contextlib.suppress(Exception):
            pychromecast.discovery.stop_discovery(browser)
        if attempt < DISCOVERY_ATTEMPTS:
            time.sleep(max(0.1, float(DISCOVERY_RETRY_DELAY_SECONDS)))

    return None, None, discovered_names


def _cast_prepared_mp3(
    tts_mp3_path: str,
    speaker_name: str = DEFAULT_SPEAKER_NAME,
    volume: float = DEFAULT_VOLUME,
    port: int = DEFAULT_PORT,
    wait_for_finish_seconds: int = 120,
) -> dict:
    """
    Cast an already-generated MP3 file to Chromecast.
    Expects tts_mp3_path to exist on local disk.
    """
    if not os.path.exists(tts_mp3_path):
        return {"ok": False, "speaker": speaker_name, "url": "", "error": f"Missing audio file: {tts_mp3_path}"}

    browser = None
    httpd = None
    tmp_dir = tempfile.mkdtemp(prefix="gcast_tts_")
    url = ""

    try:
        try:
            import pychromecast
        except Exception as import_err:
            return {
                "ok": False,
                "speaker": speaker_name,
                "url": "",
                "error": f"Missing dependency: {import_err}",
            }

        staged_tts_path = os.path.join(tmp_dir, "tts.mp3")
        open_chime_path = os.path.join(tmp_dir, "open.mp3")
        end_chime_path = os.path.join(tmp_dir, "end.mp3")
        shutil.copy2(tts_mp3_path, staged_tts_path)

        open_chime_ready = False
        end_chime_ready = False
        with contextlib.suppress(Exception):
            if START_CHIME_ENABLED and OPEN_CHIME_SOURCE.exists():
                shutil.copy2(str(OPEN_CHIME_SOURCE), open_chime_path)
                open_chime_ready = True
        with contextlib.suppress(Exception):
            if END_CHIME_ENABLED and END_CHIME_SOURCE.exists():
                shutil.copy2(str(END_CHIME_SOURCE), end_chime_path)
                end_chime_ready = True

        httpd = _start_temp_http_server(tmp_dir, port)
        local_ip = _get_local_ip()
        url = f"http://{local_ip}:{port}/tts.mp3"
        open_chime_url = f"http://{local_ip}:{port}/open.mp3" if open_chime_ready else ""
        end_chime_url = f"http://{local_ip}:{port}/end.mp3" if end_chime_ready else ""

        cast, browser, discovered_names = _discover_speaker_with_retries(
            pychromecast,
            speaker_name=speaker_name,
        )
        if not cast:
            names = ", ".join(discovered_names) if discovered_names else "none discovered"
            return {
                "ok": False,
                "speaker": speaker_name,
                "url": url,
                "error": (
                    f"Speaker '{speaker_name}' not found after {DISCOVERY_ATTEMPTS} scan(s). "
                    f"Discovered: {names}"
                ),
            }

        cast.wait()
        main_volume = _clamp_volume(volume)
        with contextlib.suppress(Exception):
            cast.set_volume(main_volume)

        mc = cast.media_controller
        with contextlib.suppress(Exception):
            mc.stop()

        if START_CHIME_ENABLED and open_chime_ready:
            with contextlib.suppress(Exception):
                _play_clip_and_wait(
                    mc,
                    open_chime_url,
                    "audio/mpeg",
                    max_wait_seconds=START_CHIME_MAX_WAIT_SECONDS,
                )
                time.sleep(max(0.0, float(START_CHIME_DELAY_SECONDS)))

        brief_started, brief_finished = _play_main_brief_and_wait(
            mc,
            url,
            "audio/mpeg",
            start_timeout_seconds=30,
            max_wait_seconds=wait_for_finish_seconds,
        )

        if not brief_started:
            return {
                "ok": False,
                "speaker": speaker_name,
                "url": url,
                "error": "Chromecast accepted the brief URL but playback never reached PLAYING/BUFFERING.",
            }

        if END_CHIME_ENABLED and end_chime_ready and brief_started and brief_finished:
            with contextlib.suppress(Exception):
                time.sleep(max(0.0, float(END_CHIME_DELAY_SECONDS)))
                _play_clip_and_wait(
                    mc,
                    end_chime_url,
                    "audio/mpeg",
                    max_wait_seconds=END_CHIME_MAX_WAIT_SECONDS,
                )

        return {"ok": True, "speaker": speaker_name, "url": url, "error": None}
    except Exception as e:
        return {"ok": False, "speaker": speaker_name, "url": url, "error": str(e)}
    finally:
        if browser is not None:
            with contextlib.suppress(Exception):
                import pychromecast

                pychromecast.discovery.stop_discovery(browser)
        if httpd is not None:
            with contextlib.suppress(Exception):
                httpd.shutdown()
                httpd.server_close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def speak_text(
    text: str,
    speaker_name: str = DEFAULT_SPEAKER_NAME,
    volume: float = DEFAULT_VOLUME,
    port: int = DEFAULT_PORT,
    wait_for_finish_seconds: int = 120,
    save_mp3_name: str | None = None,
) -> dict:
    """
    Convert text to speech and cast it to a Google Home/Chromecast speaker.

    Returns:
        {
          "ok": bool,
          "speaker": str,
          "url": str,
          "error": str | None
        }
    """
    text = (text or "").strip()
    if not text:
        return {"ok": False, "speaker": speaker_name, "url": "", "error": "Empty text input"}
    if not EDGE_TTS_ENABLED and not GTTS_ENABLED:
        return {"ok": True, "speaker": speaker_name, "url": "", "error": None}

    tmp_dir = tempfile.mkdtemp(prefix="gcast_tts_")

    try:
        mp3_path = os.path.join(tmp_dir, "tts.mp3")
        synth_errors = []
        synthesized = False

        if EDGE_TTS_ENABLED:
            ok, err = _synthesize_edge_tts(text, mp3_path)
            if ok:
                synthesized = True
            else:
                synth_errors.append(f"edge_tts: {err}")
        if not synthesized and GTTS_ENABLED:
            ok, err = _synthesize_gtts(text, mp3_path)
            if ok:
                synthesized = True
            else:
                synth_errors.append(f"gtts: {err}")

        if not synthesized:
            # Edge-only mode should fail silently when Edge synthesis fails.
            if EDGE_TTS_ENABLED and not GTTS_ENABLED:
                return {"ok": True, "speaker": speaker_name, "url": "", "error": None}
            return {
                "ok": False,
                "speaker": speaker_name,
                "url": "",
                "error": "TTS generation failed: " + " | ".join(synth_errors),
            }

        # Optional persistence: caller chooses the saved filename stem.
        if save_mp3_name:
            safe_stem = "".join(ch for ch in save_mp3_name.strip() if ch.isalnum() or ch in ("_", "-"))
            if not safe_stem:
                return {
                    "ok": False,
                    "speaker": speaker_name,
                    "url": "",
                    "error": f"Invalid save_mp3_name: {save_mp3_name!r}",
                }
            current_path = SOUNDS_DIR / f"{safe_stem}.mp3"
            previous_path = SOUNDS_DIR / f"{safe_stem}_previous.mp3"
            backups_dir = SOUNDS_DIR / "backups"
            with contextlib.suppress(Exception):
                SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
                _rollover_saved_mp3(current_path, previous_path, backups_dir)
                shutil.copy2(mp3_path, str(current_path))

        effective_wait_for_finish_seconds = max(
            int(wait_for_finish_seconds),
            _estimate_tts_duration_seconds(text),
        )

        return _cast_prepared_mp3(
            tts_mp3_path=mp3_path,
            speaker_name=speaker_name,
            volume=volume,
            port=port,
            wait_for_finish_seconds=effective_wait_for_finish_seconds,
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def cast_last_briefing_mp3(
    speaker_name: str = DEFAULT_SPEAKER_NAME,
    volume: float = DEFAULT_VOLUME,
    port: int = DEFAULT_PORT,
    wait_for_finish_seconds: int = 120,
) -> dict:
    """Cast the most recently saved briefing MP3 from sounds/briefing.mp3."""
    if not BRIEFING_MP3_PATH.exists():
        return {
            "ok": False,
            "speaker": speaker_name,
            "url": "",
            "error": f"No saved briefing found at: {BRIEFING_MP3_PATH}",
        }
    return _cast_prepared_mp3(
        tts_mp3_path=str(BRIEFING_MP3_PATH),
        speaker_name=speaker_name,
        volume=volume,
        port=port,
        wait_for_finish_seconds=wait_for_finish_seconds,
    )


if __name__ == "__main__":
    print("Chromecast TTS standalone mode")
    print(f"Speaker: {DEFAULT_SPEAKER_NAME}")
    print(f"Mode: {STANDALONE_TEST_SOURCE}")

    if STANDALONE_TEST_SOURCE == "last_briefing_mp3":
        print(f"Saved briefing path: {BRIEFING_MP3_PATH}")
        result = cast_last_briefing_mp3(speaker_name=DEFAULT_SPEAKER_NAME)
    else:
        print(f"Sample text: {DEFAULT_TEXT}")
        result = speak_text(DEFAULT_TEXT, speaker_name=DEFAULT_SPEAKER_NAME)

    if result["ok"]:
        print("Cast complete.")
    else:
        print(f"Cast failed: {result['error']}")
