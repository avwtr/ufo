import csv
from pathlib import Path

from hrs.flares import a_of_eps, eps_for_a, screen


FIXTURE = Path(__file__).parent / "fixtures" / "events.csv"


def test_equation_reference_values():
    assert abs(a_of_eps(0) - 46.0) < 0.2
    assert abs(a_of_eps(10) - 38.0) < 0.5
    # Direct inversion of the supplied equation gives approximately 1.01
    # degrees at 45 degrees of solar depression.
    assert abs(eps_for_a(-45) - 1.0) < 0.2


def test_fixture_has_plausible_and_midday_rows():
    with open(FIXTURE, newline="") as f:
        rows = list(csv.DictReader(f))
    plausible = screen(
        rows[0]["ts_utc"], float(rows[0]["lat"]), float(rows[0]["lon"]),
        float(rows[0]["azimuth"]), float(rows[0]["elevation"])
    )
    midday = screen(
        rows[2]["ts_utc"], float(rows[2]["lat"]), float(rows[2]["lon"]),
        float(rows[2]["azimuth"]), float(rows[2]["elevation"])
    )
    assert plausible["verdict"] == "flare_plausible"
    assert midday["verdict"] == "outside_window_band"
