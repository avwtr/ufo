"""Shared configuration, persistence, budgeting, and network primitives."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

try:
    import tomllib
except ImportError:  # pragma: no cover - Python 3.10 compatibility
    import tomli as tomllib


ROOT = Path(__file__).resolve().parent.parent


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    with open(path or ROOT / "config.toml", "rb") as f:
        return tomllib.load(f)


CONFIG = load_config()
_journal_lock = threading.Lock()


class BudgetExceeded(RuntimeError):
    """Raised before a network operation would exhaust the configured budget."""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def db() -> sqlite3.Connection:
    path = Path(CONFIG["paths"]["db"])
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    with open(ROOT / "schema.sql", encoding="utf-8") as f:
        conn.executescript(f.read())
    return conn


class Ledger:
    """Thread-safe, durable network budget ledger."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def charge(
        self,
        kind: str,
        key: str,
        nbytes: int = 0,
        note: str = "",
    ) -> float:
        budget = CONFIG["budget"]
        usd = (
            budget["usd_per_1k_req"] / 1000.0 if kind == "request" else 0.0
        ) + nbytes / 1_000_000_000 * budget["usd_per_gb"]
        with self._lock, db() as conn:
            spent = conn.execute(
                "SELECT COALESCE(SUM(usd), 0) FROM ledger"
            ).fetchone()[0]
            if budget["hard_stop"] and spent + usd >= budget["max_usd"]:
                raise BudgetExceeded(
                    f"budget exhausted: ${spent + usd:.6f} >= "
                    f"${budget['max_usd']:.6f}"
                )
            conn.execute(
                "INSERT INTO ledger(ts,kind,key,bytes,usd,note) VALUES(?,?,?,?,?,?)",
                (_utcnow(), kind, key, nbytes, usd, note),
            )
        return usd


def journal(message: str) -> None:
    path = Path(CONFIG["paths"]["journal"])
    with _journal_lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{_utcnow()} {message}\n")


def session() -> requests.Session:
    sess = requests.Session()
    sess.headers["User-Agent"] = CONFIG["net"]["user_agent"]
    return sess


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get(
    sess: requests.Session,
    url: str,
    ledger: Ledger,
    dest: str | Path | None = None,
    expect: str | None = None,
    tag: str = "",
) -> tuple[str, int]:
    """Fetch text or an atomic, optionally hash-verified binary.

    A successful text fetch returns ``(decoded_text, byte_count)``. Binary
    fetches and all failures return a status string in the first position.
    """
    retries = int(CONFIG["net"]["retries"])
    cap = int(CONFIG["limits"]["max_bytes_per_file"])
    temp = Path(f"{dest}.part") if dest is not None else None
    last_status = "error:RuntimeError"

    for attempt in range(retries + 1):
        response = None
        try:
            ledger.charge("request", tag or url, note=f"attempt={attempt + 1}")
            response = sess.get(
                url, stream=True, timeout=CONFIG["net"]["timeout_s"]
            )
            if response.status_code == 404:
                return "404", 0
            response.raise_for_status()

            chunks: list[bytes] = []
            nbytes = 0
            if temp is not None:
                temp.parent.mkdir(parents=True, exist_ok=True)
                out = open(temp, "wb")
            else:
                out = None
            try:
                for chunk in response.iter_content(chunk_size=1024 * 128):
                    if not chunk:
                        continue
                    nbytes += len(chunk)
                    if nbytes > cap:
                        raise ValueError("response exceeds byte cap")
                    if out is None:
                        chunks.append(chunk)
                    else:
                        out.write(chunk)
            finally:
                if out is not None:
                    out.close()

            ledger.charge("bytes", tag or url, nbytes, "response")
            if temp is None:
                return b"".join(chunks).decode(
                    response.encoding or "utf-8", errors="replace"
                ), nbytes

            actual = sha256_file(temp)
            if expect and actual.lower() != expect.lower():
                temp.unlink(missing_ok=True)
                return "hash_mismatch", nbytes
            os.replace(temp, Path(dest))
            return "ok", nbytes
        except BudgetExceeded:
            if temp is not None:
                temp.unlink(missing_ok=True)
            raise
        except Exception as exc:
            if temp is not None:
                temp.unlink(missing_ok=True)
            last_status = f"error:{type(exc).__name__}"
            if attempt == retries:
                return last_status, 0
        finally:
            if response is not None:
                response.close()
    return last_status, 0
