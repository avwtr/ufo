"""Concurrent, resumable PURSUE corpus harvester."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from .registry import existing_ids, put_doc
from .util import CONFIG, Ledger, get, journal, session, sha256_file


BASE = "https://pursueufotracker.com"
FILES_URL = f"{BASE}/generated/files.json"
MANIFEST_URL = f"{BASE}/generated/verification-manifest.json"


def _items(payload):
    if isinstance(payload, list):
        return payload
    for key in ("files", "documents", "items", "data"):
        value = payload.get(key) if isinstance(payload, dict) else None
        if isinstance(value, list):
            return value
    if isinstance(payload, dict):
        return [
            dict(value, id=key) if isinstance(value, dict) else
            {"id": key, "sha256": value}
            for key, value in payload.items()
        ]
    return []


def _manifest(payload) -> dict[str, str]:
    result = {}
    source = payload
    if isinstance(payload, dict):
        source = payload.get("files", payload.get("documents", payload))
    for item in _items(source):
        ident = item.get("id") or item.get("file_id") or item.get("document_id")
        digest = (
            item.get("sha256") or item.get("hash") or
            item.get("sha256_expected") or item.get("checksum")
        )
        if ident and isinstance(digest, str):
            result[str(ident)] = digest.removeprefix("sha256:")
    return result


def _value(item, *keys, default=None):
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return default


def _kind(item):
    explicit = _value(item, "type", "file_type", "extension")
    if explicit:
        return str(explicit).lower().lstrip(".")
    url = _value(item, "mirror_url", "source_url", "url", default="")
    return Path(urlparse(str(url)).path).suffix.lower().lstrip(".")


def _download_url(detail, mirror=True):
    keys = ("mirror_url", "download_url", "file_url", "url") if mirror else (
        "source_url", "source", "original_url"
    )
    value = _value(detail, *keys)
    if isinstance(value, dict):
        value = _value(value, "url", "href")
    return value


def _fetch_one(summary, expected, ledger):
    ident = str(_value(summary, "id", "file_id", "document_id"))
    record = {
        "id": ident,
        "title": _value(summary, "title", "name", default=""),
        "agency": _value(summary, "agency", "organization", default=""),
        "type": _kind(summary),
        "date_event": _value(summary, "date_event", "event_date", "date"),
        "date_released": _value(summary, "date_released", "release_date"),
        "source_url": _value(summary, "source_url", "source"),
        "mirror_url": _value(summary, "mirror_url", "download_url"),
        "sha256_expected": expected,
        "sha256_actual": None,
        "path": None,
        "size_bytes": 0,
        "status": "error:missing_hash" if not expected else "error:detail",
        "retrieved": datetime.now(timezone.utc).isoformat(),
    }
    try:
        text, _ = get(
            session(), f"{BASE}/generated/api/files/{ident}.json", ledger,
            tag=f"detail:{ident}"
        )
        if text in {"404", "hash_mismatch"} or text.startswith("error:"):
            record["status"] = f"detail:{text}"
            return record
        detail = json.loads(text)
        if isinstance(detail.get("file"), dict):
            detail = detail["file"]
        merged = {**summary, **detail}
        record.update({
            "title": _value(merged, "title", "name", default=""),
            "agency": _value(merged, "agency", "organization", default=""),
            "type": _kind(merged) or record["type"],
            "date_event": _value(merged, "date_event", "event_date", "date"),
            "date_released": _value(merged, "date_released", "release_date"),
        })
        record["mirror_url"] = _download_url(merged, mirror=True)
        record["source_url"] = _download_url(merged, mirror=False)
        if not expected:
            return record
        url = record["mirror_url"] or record["source_url"]
        if not url:
            record["status"] = "error:missing_url"
            return record

        ext = Path(urlparse(url).path).suffix
        if not ext:
            ext = f".{record['type']}" if record["type"] else ""
        agency = str(record["agency"] or "unknown").replace("/", "_")
        dest = Path(CONFIG["paths"]["corpus"]) / agency / f"{ident}{ext}"
        status, nbytes = get(
            session(), url, ledger, dest, expected, tag=f"binary:{ident}"
        )
        if status == "404" and record["source_url"] and url != record["source_url"]:
            status, nbytes = get(
                session(), record["source_url"], ledger, dest, expected,
                tag=f"binary-source:{ident}"
            )
        record.update(status=status, size_bytes=nbytes)
        if status == "ok":
            record["path"] = str(dest)
            record["sha256_actual"] = sha256_file(dest)
        return record
    except Exception as exc:
        record["status"] = f"error:{type(exc).__name__}"
        return record


def run(types=("pdf",), limit=None):
    ledger = Ledger()
    files_text, _ = get(session(), FILES_URL, ledger, tag="files-index")
    manifest_text, _ = get(session(), MANIFEST_URL, ledger, tag="manifest")
    manifest_payload = json.loads(manifest_text)
    files = _items(json.loads(files_text))
    if not files:
        # The documented files.json endpoint currently returns 404; the
        # signed manifest contains the same identifiers and source metadata.
        files = _items(manifest_payload)
    have = _manifest(manifest_payload)
    requested = {kind.lower().lstrip(".") for kind in types}
    selected = [
        item for item in files
        if _kind(item) in requested
    ]
    cap = min(
        int(limit) if limit is not None else CONFIG["limits"]["max_files_per_run"],
        CONFIG["limits"]["max_files_per_run"],
    )
    selected = selected[:cap]
    already = existing_ids()
    selected = [
        item for item in selected
        if str(_value(item, "id", "file_id", "document_id")) not in already
    ]
    if not selected:
        print("0 files fetched")
        return []

    completed = []
    with ThreadPoolExecutor(max_workers=CONFIG["net"]["concurrency"]) as pool:
        futures = {
            pool.submit(
                _fetch_one, item,
                have.get(str(_value(item, "id", "file_id", "document_id"))),
                ledger,
            ): item
            for item in selected
        }
        for number, future in enumerate(as_completed(futures), 1):
            record = future.result()
            put_doc(record)
            completed.append(record)
            if number % 25 == 0:
                journal(f"harvest progress {number}/{len(selected)}")
                print(f"{number}/{len(selected)}")
    ok = sum(record["status"] == "ok" for record in completed)
    print(f"{len(completed)} files processed, {ok} verified")
    return completed
