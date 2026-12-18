from __future__ import annotations

import random
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def make_session() -> requests.Session:
    """A requests session with browser-like headers and a small retry budget."""
    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=3,               # 3s, 6s
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
        raise_on_status=False,          # hand the final response back instead of raising
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
    )
    return session


def polite_sleep(base_seconds: float) -> None:
    """Sleep base..1.5x base seconds so requests don't land on a fixed beat."""
    if base_seconds > 0:
        time.sleep(base_seconds + random.uniform(0, base_seconds / 2))
