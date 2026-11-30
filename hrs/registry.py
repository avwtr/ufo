"""Small durable registry helpers."""
from __future__ import annotations

from typing import Any

from .util import db


DOC_COLUMNS = (
    "id", "title", "agency", "type", "date_event", "date_released",
    "source_url", "mirror_url", "sha256_expected", "sha256_actual", "path",
    "size_bytes", "status", "retrieved",
)


def existing_ids() -> set[str]:
    with db() as conn:
        return {row[0] for row in conn.execute("SELECT id FROM doc")}


def put_doc(record: dict[str, Any]) -> None:
    values = [record.get(column) for column in DOC_COLUMNS]
    marks = ",".join("?" for _ in DOC_COLUMNS)
    with db() as conn:
        conn.execute(
            f"INSERT OR REPLACE INTO doc({','.join(DOC_COLUMNS)}) "
            f"VALUES({marks})",
            values,
        )
