"""Shared HTTP helpers for the co-scientist MCP servers.

Every request goes to a public API with a generic client name. No personal
details are sent. Optional API keys are read from the environment only.
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import httpx

def _load_env() -> None:
    """Read optional API keys from <repo>/.env (KEY=value lines). Real environment wins."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


_load_env()

USER_AGENT = "coscientist-mcp/0.1"
_client = httpx.Client(
    timeout=40.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
)

# NCBI allows 3 requests/second without a key, 10 with one.
_ncbi_lock = threading.Lock()
_ncbi_last = 0.0


def ncbi_params(params: dict[str, Any]) -> dict[str, Any]:
    out = dict(params)
    out["tool"] = "coscientist-mcp"
    key = os.environ.get("NCBI_API_KEY")
    if key:
        out["api_key"] = key
    return out


def ncbi_get(path: str, params: dict[str, Any]) -> httpx.Response:
    global _ncbi_last
    gap = 0.11 if os.environ.get("NCBI_API_KEY") else 0.4
    with _ncbi_lock:
        wait = gap - (time.monotonic() - _ncbi_last)
        if wait > 0:
            time.sleep(wait)
        resp = _client.get(
            f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/{path}",
            params=ncbi_params(params),
        )
        _ncbi_last = time.monotonic()
    resp.raise_for_status()
    return resp


def get(url: str, params: dict[str, Any] | None = None, **kw: Any) -> httpx.Response:
    resp = _client.get(url, params=params, **kw)
    resp.raise_for_status()
    return resp


def not_configured(service: str, keys: list[str], how: str) -> str:
    return out(
        {
            "error": f"{service} is NOT CONFIGURED: set {', '.join(keys)} in "
            "/home/gillenlu/coscientist/.env",
            "how": how,
            "note": "This is a setup gap, not evidence of absence. Tell the user.",
        }
    )


def post_json(url: str, payload: dict[str, Any]) -> httpx.Response:
    resp = _client.post(url, json=payload)
    resp.raise_for_status()
    return resp


def out(obj: Any, limit: int = 60000) -> str:
    """Serialize a result for the model, truncating very large payloads."""
    text = json.dumps(obj, indent=1, ensure_ascii=False, default=str)
    if len(text) > limit:
        text = text[:limit] + f"\n... [truncated, {len(text) - limit} more characters]"
    return text


def fail(source: str, exc: Exception) -> str:
    """Report a failed lookup as a failure, never as an empty result."""
    return out(
        {
            "error": f"{source} lookup FAILED: {type(exc).__name__}: {exc}",
            "note": "This is a tool failure, not evidence of absence. Do not "
            "report it as 'nothing found'.",
        }
    )
