"""HTTP client with per-host rate limiting and retries."""
from __future__ import annotations

import logging
import threading
import time
from urllib.parse import urlparse

import requests

from .settings import settings, sec_user_agent

log = logging.getLogger(__name__)

SEC_HOSTS = {"www.sec.gov", "data.sec.gov", "efts.sec.gov"}
RETRY_STATUS = {429, 500, 502, 503, 504}


class RateLimiter:
    """Allows at most `rate` calls per second (thread safe)."""

    def __init__(self, rate: float):
        self.interval = 1.0 / rate
        self.lock = threading.Lock()
        self.next_time = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            delay = self.next_time - now
            self.next_time = max(now, self.next_time) + self.interval
        if delay > 0:
            time.sleep(delay)


class Client:
    def __init__(self):
        cfg = settings()["http"]
        self.timeout = cfg["timeout_seconds"]
        self.retries = cfg["retries"]
        self.session = requests.Session()
        self.limiters: dict[str, RateLimiter] = {}
        self.sec_rate = cfg["sec_requests_per_second"]
        self.default_rate = cfg["default_requests_per_second"]
        self.lock = threading.Lock()

    def _limiter(self, host: str) -> RateLimiter:
        with self.lock:
            if host not in self.limiters:
                rate = self.sec_rate if host in SEC_HOSTS else self.default_rate
                self.limiters[host] = RateLimiter(rate)
            return self.limiters[host]

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        host = urlparse(url).hostname or ""
        headers = kwargs.pop("headers", {}) or {}
        if host in SEC_HOSTS:
            headers.setdefault("User-Agent", sec_user_agent())
        else:
            headers.setdefault("User-Agent", settings()["http"]["default_user_agent"])
        headers.setdefault("Accept-Encoding", "gzip, deflate")

        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            self._limiter(host).wait()
            try:
                resp = self.session.request(method, url, headers=headers,
                                            timeout=self.timeout, **kwargs)
                if resp.status_code in RETRY_STATUS:
                    raise requests.HTTPError(f"{resp.status_code} for {url}", response=resp)
                return resp
            except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
                last_error = e
                wait = 2 ** attempt
                log.warning("Request failed (%s), retry %d in %ds", e, attempt + 1, wait)
                time.sleep(wait)
        raise RuntimeError(f"Giving up on {url}: {last_error}")

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> requests.Response:
        return self.request("POST", url, **kwargs)


_client: Client | None = None


def client() -> Client:
    global _client
    if _client is None:
        _client = Client()
    return _client
