from __future__ import annotations

import logging
import time
from typing import Any
from urllib.parse import urljoin

import requests

from .config import VpsConfig

log = logging.getLogger(__name__)


class VpsApiError(RuntimeError):
    pass


class VpsApiClient:
    def __init__(self, config: VpsConfig, session: requests.Session | None = None):
        if not config.base_url:
            raise ValueError("VPS_BASE_URL is required")
        if not config.device_token:
            raise ValueError("VPS_DEVICE_TOKEN is required")
        self.config = config
        self.base_url = config.base_url.rstrip("/") + "/"
        self.session = session or requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {config.device_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    def _url(self, path: str) -> str:
        return urljoin(self.base_url, path.lstrip("/"))

    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        url = self._url(path)
        attempts = max(int(self.config.request_max_attempts), 1)
        delay = max(float(self.config.retry_backoff_base_seconds), 0.1)
        last_exc: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                log.debug("VPS request %s %s attempt=%s", method.upper(), path, attempt)
                resp = self.session.request(method, url, timeout=self.config.request_timeout, **kwargs)
                if resp.status_code >= 500:
                    raise VpsApiError(f"VPS server error {resp.status_code}: {resp.text[:300]}")
                if resp.status_code >= 400:
                    raise VpsApiError(f"VPS client error {resp.status_code}: {resp.text[:300]}")
                return resp
            except (requests.RequestException, VpsApiError) as exc:
                last_exc = exc
                log.warning("VPS request failed: method=%s path=%s attempt=%s/%s error=%s", method.upper(), path, attempt, attempts, exc)
                if attempt >= attempts:
                    break
                time.sleep(delay)
                delay *= 2
        raise VpsApiError(f"VPS request failed after {attempts} attempts: {last_exc}") from last_exc

    def fetch_config(self) -> dict[str, Any]:
        resp = self._request("GET", "/api/v1/device/config")
        data = resp.json()
        return data if isinstance(data, dict) else {"search_queries": data}

    def check_health(self) -> bool:
        try:
            self._request("GET", "/health")
        except VpsApiError as exc:
            log.warning("VPS health check failed: %s", exc)
            return False
        return True

    def send_events_batch(self, events: list[dict[str, Any]]) -> None:
        self._request("POST", "/api/v1/events/batch", json={"events": events})

    def send_heartbeat(self) -> None:
        self._request("POST", "/api/v1/device/heartbeat", json={"observed_at": LocalClock.now()})


class LocalClock:
    @staticmethod
    def now() -> str:
        from datetime import datetime, timezone

        return datetime.now(timezone.utc).isoformat()
