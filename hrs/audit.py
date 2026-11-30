"""Registry defect checks."""
from __future__ import annotations

import csv
import re
from collections import Counter

from .util import db


YEAR = re.compile(r"(?<!\d)(1[89]\d{2}|20\d{2}|21\d{2})(?!\d)")


def _years(value):
    return {int(year) for year in YEAR.findall(value or "")}


def run():
    with db() as conn:
        docs = [dict(row) for row in conn.execute("SELECT * FROM doc")]
        conn.execute("DELETE FROM defect")
        defects = []

        def flag(doc_id, klass, detail, severity="warning"):
            defects.append((doc_id, klass, detail, severity))

        title_counts = Counter(
            doc["title"].strip().casefold()
            for doc in docs if doc["title"] and doc["title"].strip()
        )
        for doc in docs:
            dates = f"{doc['date_event'] or ''} {doc['date_released'] or ''}"
            date_years = _years(dates)
            for year in date_years:
                if year < 1930 or year > 2030:
                    flag(doc["id"], "impossible_year", str(year), "error")
            title_years = _years(doc["title"])
            if title_years and date_years and title_years.isdisjoint(date_years):
                flag(
                    doc["id"], "title_date_mismatch",
                    f"title={sorted(title_years)} dates={sorted(date_years)}"
                )
            slug_years = _years(
                f"{doc['source_url'] or ''} {doc['mirror_url'] or ''}"
            )
            if slug_years and date_years and slug_years.isdisjoint(date_years):
                flag(
                    doc["id"], "slug_date_mismatch",
                    f"slug={sorted(slug_years)} dates={sorted(date_years)}"
                )
            if not doc["date_event"] and not doc["date_released"]:
                flag(doc["id"], "missing_date", "no event or release date")
            agency = (doc["agency"] or "").casefold()
            title = (doc["title"] or "").casefold()
            if (
                ("department of war" in agency and "dod" in title)
                or ("dod" in agency and "department of war" in title)
                or ("department of defense" in agency and "department of war" in title)
            ):
                flag(
                    doc["id"], "agency_label",
                    f"agency={doc['agency']!r} conflicts with title label"
                )
            if doc["status"] != "ok":
                flag(doc["id"], "fetch_failure", doc["status"], "error")
            normalized = (doc["title"] or "").strip().casefold()
            if normalized and title_counts[normalized] > 1:
                flag(
                    doc["id"], "duplicate_title",
                    f"{title_counts[normalized]} rows share this title"
                )

        conn.executemany(
            "INSERT INTO defect(doc_id,class,detail,severity) VALUES(?,?,?,?)",
            defects,
        )
        rows = conn.execute(
            "SELECT id,doc_id,class,detail,severity FROM defect ORDER BY id"
        ).fetchall()

    with open("defects.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(("id", "doc_id", "class", "detail", "severity"))
        writer.writerows(rows)
    print(f"{len(rows)} defects written")
    return len(rows)
