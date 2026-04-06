"""
Follow Up Boss API client.
Handles authentication, rate limiting, and pagination.
"""

import time
import base64
import requests
from typing import Any, Generator

import os
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("FUB_BASE_URL", "https://api.followupboss.com/v1")
API_KEY = os.getenv("FUB_API_KEY", "")

# 120 req/min = 0.5s between requests
REQUEST_DELAY = 0.5
PAGE_SIZE = 100


def _auth_header() -> dict:
    token = base64.b64encode(f"{API_KEY}:".encode()).decode()
    return {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def get(endpoint: str, params: dict | None = None) -> dict:
    """Single GET request with rate limiting."""
    url = f"{BASE_URL}/{endpoint.lstrip('/')}"
    time.sleep(REQUEST_DELAY)
    resp = requests.get(url, headers=_auth_header(), params=params or {}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def get_paginated(endpoint: str, params: dict | None = None) -> Generator[dict, None, None]:
    """
    Paginate through all results for an endpoint.
    Yields each page's item list one item at a time.
    FUB uses offset-based pagination with `limit` and `offset`.
    """
    params = dict(params or {})
    params["limit"] = PAGE_SIZE
    params["offset"] = 0

    while True:
        data = get(endpoint, params)

        # FUB wraps results in a key matching the resource name
        # e.g. {"people": [...], "total": 500}
        # Find the list key (not "total" or "_metadata")
        items_key = next(
            (k for k in data if isinstance(data[k], list)), None
        )
        if not items_key:
            break

        items = data[items_key]
        for item in items:
            yield item

        total = data.get("total", 0)
        params["offset"] += PAGE_SIZE

        if params["offset"] >= total or not items:
            break


def test_connection() -> dict:
    """
    Verify the API key works.
    Returns {"ok": True, "account": {...}} or raises on failure.
    """
    try:
        data = get("/identity")
        return {"ok": True, "account": data}
    except requests.HTTPError as e:
        if e.response.status_code == 401:
            raise RuntimeError(
                "Authentication failed. Check your FUB_API_KEY in .env.\n"
                "Go to Admin > API in Follow Up Boss to create or copy your key."
            ) from e
        raise
