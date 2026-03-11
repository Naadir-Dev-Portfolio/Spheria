"""
FitnessSyncer API client for Spheria.

Implements:
  - OAuth token exchange/refresh
  - Listing cloud sources and destination tasks
  - Triggering source refreshes and destination execution one-by-one
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from agent_tools.shared.eso_config import get_creds_dir

API_BASE = "https://api.fitnesssyncer.com/api"
OAUTH_TOKEN_URL = f"{API_BASE}/oauth/access_token"
# Per docs, authorization must go through www.fitnesssyncer.com
OAUTH_AUTHORIZE_URL = "https://www.fitnesssyncer.com/api/oauth/authorize"

CREDS_FILE = get_creds_dir() / "fitnesssyncer.json"


class FitnessSyncerError(RuntimeError):
    """Raised for FitnessSyncer API/auth failures."""


@dataclass
class FitnessSyncerConfig:
    client_id: str
    client_secret: str
    redirect_uri: str
    access_token: str = ""
    refresh_token: str = ""
    expires_at: int = 0

    @staticmethod
    def load(path: Path = CREDS_FILE) -> "FitnessSyncerConfig":
        if not path.exists():
            raise FitnessSyncerError(
                f"Missing credentials file: {path}\n"
                "Run: python agents/fitnesssyncer_agent/setup/auth.py"
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        return FitnessSyncerConfig(
            client_id=str(data.get("client_id", "")).strip(),
            client_secret=str(data.get("client_secret", "")).strip(),
            redirect_uri=str(data.get("redirect_uri", "")).strip(),
            access_token=str(data.get("access_token", "")).strip(),
            refresh_token=str(data.get("refresh_token", "")).strip(),
            expires_at=int(data.get("expires_at", 0) or 0),
        )

    def validate_base(self) -> None:
        missing = []
        if not self.client_id:
            missing.append("client_id")
        if not self.client_secret:
            missing.append("client_secret")
        if not self.redirect_uri:
            missing.append("redirect_uri")
        if missing:
            raise FitnessSyncerError(
                f"Missing required credential fields in {CREDS_FILE}: {', '.join(missing)}"
            )

    def save(self, path: Path = CREDS_FILE) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "redirect_uri": self.redirect_uri,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def exchange_code_for_token(
    *,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code: str,
    code_verifier: str = "",
    timeout: int = 30,
) -> dict[str, Any]:
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }
    if code_verifier:
        body["code_verifier"] = code_verifier
    resp = requests.post(OAUTH_TOKEN_URL, data=body, timeout=timeout)
    if not resp.ok:
        raise FitnessSyncerError(
            f"Token exchange failed ({resp.status_code}): {resp.text}"
        )
    data = resp.json()
    if "access_token" not in data or "refresh_token" not in data:
        raise FitnessSyncerError(f"Token exchange response missing fields: {data}")
    return data


def refresh_access_token(
    *,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    refresh_token: str,
    timeout: int = 30,
) -> dict[str, Any]:
    body = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }
    resp = requests.post(OAUTH_TOKEN_URL, data=body, timeout=timeout)
    if not resp.ok:
        raise FitnessSyncerError(
            f"Token refresh failed ({resp.status_code}): {resp.text}"
        )
    data = resp.json()
    if "access_token" not in data or "refresh_token" not in data:
        raise FitnessSyncerError(f"Token refresh response missing fields: {data}")
    return data


def build_authorize_url(
    *,
    client_id: str,
    redirect_uri: str,
    scope: str,
    state: str = "",
    response_type: str = "code",
) -> str:
    from urllib.parse import urlencode

    params = {
        "response_type": response_type,
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
    }
    if state:
        params["state"] = state
    return f"{OAUTH_AUTHORIZE_URL}?{urlencode(params)}"


class FitnessSyncerClient:
    def __init__(self, cfg: FitnessSyncerConfig | None = None, timeout: int = 30):
        self.cfg = cfg or FitnessSyncerConfig.load()
        self.cfg.validate_base()
        self.timeout = timeout

    def _apply_token_response(self, token_payload: dict[str, Any]) -> None:
        now = int(time.time())
        expires_in = int(token_payload.get("expires_in", 0) or 0)
        self.cfg.access_token = str(token_payload.get("access_token", "")).strip()
        self.cfg.refresh_token = str(token_payload.get("refresh_token", "")).strip()
        self.cfg.expires_at = now + expires_in if expires_in > 0 else 0
        self.cfg.save()

    def ensure_access_token(self, force_refresh: bool = False) -> str:
        now = int(time.time())
        not_expired = self.cfg.access_token and (
            self.cfg.expires_at == 0 or self.cfg.expires_at > now + 60
        )
        if not force_refresh and not_expired:
            return self.cfg.access_token
        if not self.cfg.refresh_token:
            raise FitnessSyncerError(
                "No refresh_token available. Run setup auth again to authorize FitnessSyncer."
            )
        payload = refresh_access_token(
            client_id=self.cfg.client_id,
            client_secret=self.cfg.client_secret,
            redirect_uri=self.cfg.redirect_uri,
            refresh_token=self.cfg.refresh_token,
            timeout=self.timeout,
        )
        self._apply_token_response(payload)
        return self.cfg.access_token

    def _request(
        self, method: str, path: str, *, retry_on_401: bool = True
    ) -> requests.Response:
        token = self.ensure_access_token(force_refresh=False)
        url = f"{API_BASE}{path}"
        headers = {"Authorization": f"Bearer {token}"}
        resp = requests.request(method=method, url=url, headers=headers, timeout=self.timeout)
        if resp.status_code == 401 and retry_on_401:
            token = self.ensure_access_token(force_refresh=True)
            headers = {"Authorization": f"Bearer {token}"}
            resp = requests.request(
                method=method, url=url, headers=headers, timeout=self.timeout
            )
        return resp

    @staticmethod
    def _coerce_items(data: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            for k in keys:
                v = data.get(k)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
        return []

    def list_sources(self) -> list[dict[str, Any]]:
        resp = self._request("GET", "/providers/sources")
        if not resp.ok:
            raise FitnessSyncerError(f"Failed to list sources ({resp.status_code}): {resp.text}")
        return self._coerce_items(resp.json(), ("items", "sources"))

    def refresh_source(self, source_id: str) -> dict[str, Any]:
        resp = self._request("POST", f"/providers/sources/{source_id}/refresh")
        if resp.status_code in (200, 202):
            return resp.json() if resp.text else {}
        if resp.status_code == 409:
            return {"status": "already_pending", "raw": resp.text}
        raise FitnessSyncerError(
            f"Failed to refresh source {source_id} ({resp.status_code}): {resp.text}"
        )

    def list_destinations(self) -> list[dict[str, Any]]:
        resp = self._request("GET", "/providers/destinations")
        if not resp.ok:
            raise FitnessSyncerError(
                f"Failed to list destinations ({resp.status_code}): {resp.text}"
            )
        return self._coerce_items(resp.json(), ("items", "destinations"))

    def execute_destination(self, destination_id: str) -> dict[str, Any]:
        resp = self._request("POST", f"/providers/destinations/{destination_id}/execute")
        if resp.status_code in (200, 202):
            return resp.json() if resp.text else {}
        if resp.status_code == 409:
            return {"status": "already_pending", "raw": resp.text}
        raise FitnessSyncerError(
            f"Failed to execute destination {destination_id} ({resp.status_code}): {resp.text}"
        )

    def run_manual_sync(
        self,
        *,
        only_enabled: bool = True,
        dry_run: bool = False,
        pause_seconds: float = 0.2,
    ) -> dict[str, Any]:
        summary: dict[str, Any] = {
            "sources_total": 0,
            "sources_targeted": 0,
            "sources_refreshed": 0,
            "sources_pending": 0,
            "sources_failed": [],
            "destinations_total": 0,
            "destinations_targeted": 0,
            "destinations_executed": 0,
            "destinations_pending": 0,
            "destinations_failed": [],
            "dry_run": dry_run,
        }

        sources = self.list_sources()
        summary["sources_total"] = len(sources)
        source_targets = [
            s for s in sources if (not only_enabled) or bool(s.get("enabled", True))
        ]
        summary["sources_targeted"] = len(source_targets)

        for src in source_targets:
            src_id = str(src.get("id", "")).strip()
            src_name = str(src.get("name", src_id))
            if not src_id:
                summary["sources_failed"].append(
                    {"id": "", "name": src_name, "error": "Missing source id"}
                )
                continue
            if dry_run:
                summary["sources_refreshed"] += 1
                continue
            try:
                out = self.refresh_source(src_id)
                if out.get("status") == "already_pending":
                    summary["sources_pending"] += 1
                else:
                    summary["sources_refreshed"] += 1
            except Exception as exc:
                summary["sources_failed"].append(
                    {"id": src_id, "name": src_name, "error": str(exc)}
                )
            if pause_seconds > 0:
                time.sleep(pause_seconds)

        destinations = self.list_destinations()
        summary["destinations_total"] = len(destinations)
        destination_targets = [
            d for d in destinations if (not only_enabled) or bool(d.get("enabled", True))
        ]
        summary["destinations_targeted"] = len(destination_targets)

        for dst in destination_targets:
            dst_id = str(dst.get("id", "")).strip()
            dst_name = str(dst.get("name", dst_id))
            if not dst_id:
                summary["destinations_failed"].append(
                    {"id": "", "name": dst_name, "error": "Missing destination id"}
                )
                continue
            if dry_run:
                summary["destinations_executed"] += 1
                continue
            try:
                out = self.execute_destination(dst_id)
                if out.get("status") == "already_pending":
                    summary["destinations_pending"] += 1
                else:
                    summary["destinations_executed"] += 1
            except Exception as exc:
                summary["destinations_failed"].append(
                    {"id": dst_id, "name": dst_name, "error": str(exc)}
                )
            if pause_seconds > 0:
                time.sleep(pause_seconds)

        return summary
