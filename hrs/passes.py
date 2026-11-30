"""Optional local-TLE Starlink pass screening."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from .util import db


def _load(tle_dir, load, EarthSatellite):
    satellites = []
    for path in sorted(Path(tle_dir).glob("*")):
        if not path.is_file():
            continue
        lines = [
            line.strip() for line in path.read_text(
                encoding="utf-8", errors="ignore"
            ).splitlines() if line.strip()
        ]
        for index in range(len(lines) - 2):
            if (
                "STARLINK" in lines[index].upper()
                and lines[index + 1].startswith("1 ")
                and lines[index + 2].startswith("2 ")
            ):
                satellites.append(EarthSatellite(
                    lines[index + 1], lines[index + 2], lines[index], load.timescale()
                ))
    return satellites


def run(tle_dir):
    try:
        from skyfield.api import EarthSatellite, load, wgs84
    except ImportError:
        print("no_tle")
        return [{"verdict": "no_tle"}]

    satellites = _load(tle_dir, load, EarthSatellite)
    if not satellites:
        print("no_tle")
        return [{"verdict": "no_tle"}]

    with db() as conn:
        events = conn.execute(
            "SELECT id,date_utc,lat,lon FROM event "
            "WHERE status='unresolved' AND date_utc IS NOT NULL "
            "AND lat IS NOT NULL AND lon IS NOT NULL"
        ).fetchall()
    ts = load.timescale()
    results = []
    for event in events:
        center = __import__("datetime").datetime.fromisoformat(
            event["date_utc"].replace("Z", "+00:00")
        )
        moments = [
            center + timedelta(seconds=step)
            for step in range(-600, 601, 10)
        ]
        times = ts.from_datetimes(moments)
        observer = wgs84.latlon(event["lat"], event["lon"])
        best = None
        for satellite in satellites:
            alt, _, distance = (satellite - observer).at(times).altaz()
            index = int(distance.km.argmin())
            candidate = {
                "event_id": event["id"],
                "satellite": satellite.name,
                "time_utc": moments[index].isoformat(),
                "range_km": float(distance.km[index]),
                "elevation": float(alt.degrees[index]),
                "verdict": "pass_candidate",
            }
            if best is None or candidate["range_km"] < best["range_km"]:
                best = candidate
        results.append(best or {"event_id": event["id"], "verdict": "no_tle"})
    print(f"{len(results)} events screened")
    return results
