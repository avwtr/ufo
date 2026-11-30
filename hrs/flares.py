"""Flare-window screen from AARO Information Paper (Dec 2024), eq. 1.
a(eps) = pi/2 - eps - asin(Re/(Re+h) * sin(pi/2-eps)) + acos(Re/(Re+h))
Invert for eps given sun altitude a, then compare to reported geometry."""
import csv, math
from astropy.coordinates import EarthLocation, AltAz, get_sun
from astropy.time import Time
import astropy.units as u

RE, H = 6371.0, 550.0

def a_of_eps(eps_deg):
    e = math.radians(eps_deg)
    return math.degrees(
        math.pi / 2 - e
        - math.asin(RE / (RE + H) * math.sin(math.pi / 2 - e))
        + math.acos(RE / (RE + H)))

def eps_for_a(a_deg, lo=0.0, hi=60.0, tol=1e-4):
    # The equation returns solar depression as a positive angle, while
    # astropy reports below-horizon altitude as negative.
    a_deg = abs(a_deg)
    for _ in range(80):
        mid = (lo + hi) / 2
        if a_of_eps(mid) > a_deg:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return (lo + hi) / 2

def screen(ts_utc, lat, lon, az, el, tol_az=25.0, max_el=12.0):
    t = Time(ts_utc, scale="utc")
    loc = EarthLocation(lat=lat * u.deg, lon=lon * u.deg, height=0 * u.m)
    sun = get_sun(t).transform_to(AltAz(obstime=t, location=loc))
    sa, saz = sun.alt.deg, sun.az.deg
    if not (-46.5 <= sa <= -37.5):
        return dict(sun_alt=sa, window=False, verdict="outside_window_band")
    eps = eps_for_a(sa)
    daz = abs((az - saz + 180) % 360 - 180)
    hit = (daz <= tol_az) and (el <= max_el)
    return dict(sun_alt=sa, sun_az=saz, look_angle=eps, daz=daz, window=True,
                verdict="flare_plausible" if hit else "window_but_geometry_mismatch")

def run(csv_in, csv_out):
    n = ok = 0
    with open(csv_in) as f, open(csv_out, "w", newline="") as g:
        w = None
        for row in csv.DictReader(f):
            r = screen(row["ts_utc"], float(row["lat"]), float(row["lon"]),
                       float(row["azimuth"]), float(row["elevation"]))
            row.update(r)
            if w is None:
                w = csv.DictWriter(g, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
            n += 1
            ok += r["verdict"] == "flare_plausible"
    print(f"{n} screened, {ok} flare-plausible")
