#!/usr/bin/env python3
"""Capture a minimal OpenRouter preflight probe without recording credentials.

The raw response body is evidence for pre-registered LLM measurements. Request
headers are never written. Response headers are limited to non-credential
routing/tracing fields, and the capture fails closed if the provider key is
echoed in the response body.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Mapping

SCHEMA = "mumei-demo.openrouter-preflight/v0"
SAFE_RESPONSE_HEADERS = ("content-type", "date", "server", "x-request-id", "cf-ray")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write_bytes_once(path: Path, payload: bytes) -> None:
    try:
        with path.open("xb") as fh:
            fh.write(payload)
    except FileExistsError:
        raise FileExistsError(f"refusing to overwrite existing evidence file: {path}") from None


def _safe_headers(headers) -> dict[str, str]:
    out = {}
    for name in SAFE_RESPONSE_HEADERS:
        value = headers.get(name) if hasattr(headers, "get") else None
        if isinstance(value, str):
            out[name] = value
    return out


def _request_body(model: str, openrouter: bool, *, temperature: float = 0) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": 'Reply with JSON only: {"ok": true}.'}],
        "temperature": temperature,
        "seed": 0,
        "max_tokens": 32,
        "response_format": {"type": "json_object"},
    }
    if openrouter:
        body["usage"] = {"include": True}
    return body


def _error_param(raw: bytes) -> str:
    try:
        detail = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return ""
    if not isinstance(detail, dict):
        return ""
    error = detail.get("error")
    param = error.get("param") if isinstance(error, dict) else None
    return param if isinstance(param, str) else ""


def _adapt_compat(body: dict, raw: bytes, dropped: list[str]) -> bool:
    # Mirrors Provider.complete's one-shot legacy-parameter compatibility path.
    param = _error_param(raw)
    if param == "max_tokens" and "max_tokens" not in dropped and "max_tokens" in body:
        body["max_completion_tokens"] = body.pop("max_tokens")
        dropped.append("max_tokens")
        return True
    if param == "temperature" and "temperature" not in dropped and "temperature" in body:
        body.pop("temperature", None)
        dropped.append("temperature")
        return True
    return False


def capture(
    output_dir: Path,
    *,
    base_url: str,
    model: str,
    timeout: int,
    temperature: float = 0,
    environ: Mapping[str, str] | None = None,
    opener: Callable | None = None,
) -> tuple[int, dict]:
    env = os.environ if environ is None else environ
    open_url = opener or urllib.request.urlopen
    key = env.get("LLM_API_KEY") or env.get("OPENAI_API_KEY") or ""
    output_dir.mkdir(parents=True, exist_ok=True)
    body_path = output_dir / "response-body.bin"
    metadata_path = output_dir / "metadata.json"
    if body_path.exists() or metadata_path.exists():
        raise FileExistsError(f"preflight output files already exist in {output_dir}")

    base = base_url.rstrip("/")
    host = urllib.parse.urlsplit(base).hostname or ""
    openrouter = host.endswith("openrouter.ai")
    started = dt.datetime.now(dt.timezone.utc)
    meta = {
        "schema": SCHEMA,
        "captured_at": started.isoformat().replace("+00:00", "Z"),
        "base_url_host": host,
        "model": model,
        "llm_api_key_set": bool(env.get("LLM_API_KEY")),
        "openai_api_key_set": bool(env.get("OPENAI_API_KEY")),
        "status": None,
        "ok": False,
        "response_body_sha256": None,
        "response_body_bytes": 0,
        "llm_response_id": None,
        "llm_request_id": None,
        "response_headers": {},
        "attempts": 0,
        "compatibility_dropped": [],
        "error": None,
    }
    if not key:
        meta["error"] = "no provider key set"
        _write_bytes_once(metadata_path, (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode())
        return 2, meta

    body = _request_body(model, openrouter, temperature=temperature)
    raw = b""
    headers = {}
    compat_dropped: list[str] = []
    transport_error = None
    for _attempt in range(3):
        request = urllib.request.Request(
            f"{base}/chat/completions",
            data=json.dumps(body).encode(),
            method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        meta["attempts"] += 1
        try:
            with open_url(request, timeout=timeout) as response:
                meta["status"] = getattr(response, "status", None)
                headers = getattr(response, "headers", {}) or {}
                raw = response.read()
        except urllib.error.HTTPError as exc:
            meta["status"] = exc.code
            headers = exc.headers or {}
            raw = exc.read()
            if key.encode() not in raw and exc.code == 400 and _adapt_compat(body, raw, compat_dropped):
                continue
        except (OSError, TimeoutError) as exc:
            transport_error = type(exc).__name__
        break

    meta["compatibility_dropped"] = compat_dropped
    if transport_error is not None:
        meta["error"] = transport_error
        _write_bytes_once(metadata_path, (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode())
        return 2, meta

    secret_echoed = key.encode() in raw
    meta["response_headers"] = {
        name: value for name, value in _safe_headers(headers).items() if key not in value
    }
    request_id = meta["response_headers"].get("x-request-id")
    meta["llm_request_id"] = request_id if isinstance(request_id, str) else None
    if not secret_echoed:
        _write_bytes_once(body_path, raw)
        meta["response_body_sha256"] = _sha256(raw)
        meta["response_body_bytes"] = len(raw)
        try:
            doc = json.loads(raw.decode())
        except (json.JSONDecodeError, UnicodeDecodeError):
            doc = None
        if isinstance(doc, dict) and isinstance(doc.get("id"), str):
            meta["llm_response_id"] = doc["id"]
    else:
        meta["error"] = "provider key echoed in response body; raw body withheld"

    meta["ok"] = meta["status"] == 200 and not secret_echoed
    _write_bytes_once(metadata_path, (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode())
    if secret_echoed:
        return 2, meta
    return (0 if meta["status"] == 200 else 1), meta


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="empty directory for metadata.json and response-body.bin")
    parser.add_argument("--base-url", default="https://openrouter.ai/api/v1", help="OpenAI-compatible API base URL")
    parser.add_argument("--model", default="openai/gpt-6-luna", help="model identifier to probe")
    parser.add_argument("--timeout", type=int, default=60, help="HTTP timeout in seconds")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        code, meta = capture(args.output_dir, base_url=args.base_url, model=args.model, timeout=args.timeout)
    except FileExistsError as exc:
        parser.error(str(exc))
    print(json.dumps({"status": meta["status"], "ok": meta["ok"], "output_dir": str(args.output_dir)}, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
