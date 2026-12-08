"""Compare forecast sources against your Ambient Weather station.

    .venv/bin/python forecast_check.py backtest   # Open-Meteo's archived 1-5 day forecasts vs station
    .venv/bin/python forecast_check.py today      # NWS vs Open-Meteo for the next 5 days
    .venv/bin/python forecast_check.py log        # append today's forecasts from both to logs/forecasts.jsonl
    .venv/bin/python forecast_check.py score      # grade logged forecasts against the station

Run `log` once a day (cron); after a week or two `score` says which source is better here.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import config
from config import LAT, LON, TZ

LOG = config.ROOT / "logs" / "forecasts.jsonl"
NWS_UA = {"User-Agent": "eink-display weather dashboard", "Accept": "application/geo+json"}


def get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "eink-display/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


# ---------------------------------------------------------------- station

def station_daily(days):
    """{date: (high, low)} from the station's 5-minute history; only days with near-full coverage."""
    key = {"apiKey": os.environ["AMBIENT_API_KEY"], "applicationKey": os.environ["AMBIENT_APPLICATION_KEY"]}
    devices = get("https://rt.ambientweather.net/v1/devices?" + urllib.parse.urlencode(key))
    want = os.environ.get("AMBIENT_MAC", "").lower()
    mac = next(d["macAddress"] for d in devices if not want or d["macAddress"].lower() == want)
    recs, end = [], datetime.now(timezone.utc)
    stop = end - timedelta(days=days + 1)
    while end > stop:
        time.sleep(1.2)  # AWN allows 1 request/second
        q = dict(key, endDate=end.strftime("%Y-%m-%dT%H:%M:%S.000Z"), limit=288)
        batch = get(f"https://rt.ambientweather.net/v1/devices/{mac}?" + urllib.parse.urlencode(q))
        if not batch:
            break
        recs += batch
        end = datetime.fromtimestamp(min(r["dateutc"] for r in batch) / 1000, timezone.utc)
    by_day = defaultdict(list)
    for r in recs:
        if r.get("tempf") is not None:
            t = datetime.fromtimestamp(r["dateutc"] / 1000, TZ)
            by_day[t.date().isoformat()].append(r["tempf"])
    today = datetime.now(TZ).date().isoformat()
    return {d: (max(v), min(v)) for d, v in by_day.items() if len(v) >= 250 and d != today}


# ---------------------------------------------------------------- sources

def openmeteo_forecast(days=5):
    q = urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON,
        "daily": "temperature_2m_max,temperature_2m_min", "temperature_unit": "fahrenheit",
        "timezone": config.TZ_NAME, "forecast_days": days})
    d = get("https://api.open-meteo.com/v1/forecast?" + q)["daily"]
    return {t: (hi, lo) for t, hi, lo in zip(d["time"], d["temperature_2m_max"], d["temperature_2m_min"])}


def nws_forecast():
    """{date: (high, low)} from the NWS point forecast (day period = high, following night = low)."""
    pt = get(f"https://api.weather.gov/points/{LAT},{LON}", NWS_UA)
    periods = get(pt["properties"]["forecast"], NWS_UA)["properties"]["periods"]
    out = defaultdict(lambda: [None, None])
    for p in periods:
        start = datetime.fromisoformat(p["startTime"])
        t = p["temperature"]
        if p.get("temperatureUnit") == "C":
            t = t * 9 / 5 + 32
        if p["isDaytime"]:
            out[start.date().isoformat()][0] = t
        else:
            # Overnight low belongs to the morning it ends on (matches how station lows fall).
            out[(start + timedelta(hours=12)).date().isoformat()][1] = t
    return {d: tuple(v) for d, v in sorted(out.items())}, pt["properties"].get("gridId"), \
        pt["properties"].get("gridX"), pt["properties"].get("gridY")


# ---------------------------------------------------------------- modes

def backtest(days=14):
    stn = station_daily(days)
    hourly = ",".join(["temperature_2m"] + [f"temperature_2m_previous_day{k}" for k in range(1, 6)])
    q = urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON, "hourly": hourly,
        "temperature_unit": "fahrenheit", "timezone": config.TZ_NAME,
        "past_days": days, "forecast_days": 1})
    h = get("https://previous-runs-api.open-meteo.com/v1/forecast?" + q)["hourly"]
    print(f"Station days with full data: {len(stn)}\n")
    print("Open-Meteo forecast made N days ahead, vs your station (°F)")
    print("lead  days  high: bias   MAE | low: bias   MAE")
    for k in range(1, 6):
        col = f"temperature_2m_previous_day{k}"
        daily = defaultdict(list)
        for t, v in zip(h["time"], h[col]):
            if v is not None:
                daily[t[:10]].append(v)
        eh, el = [], []
        for d, (sh, sl) in stn.items():
            v = daily.get(d)
            if v and len(v) == 24:
                eh.append(max(v) - sh)
                el.append(min(v) - sl)
        if eh:
            n = len(eh)
            print(f"{k}d    {n:4d}  {sum(eh)/n:+6.1f} {sum(map(abs, eh))/n:5.1f} |"
                  f" {sum(el)/n:+6.1f} {sum(map(abs, el))/n:5.1f}")
    print("\nbias > 0: forecast warmer than your yard.  MAE: average miss, either direction.")


def today():
    om = openmeteo_forecast(6)
    nws, grid, gx, gy = nws_forecast()
    print(f"NWS grid: {grid} {gx},{gy}\n")
    print("date        Open-Meteo hi/lo     NWS hi/lo     NWS - OM")
    for d in sorted(om)[:6]:
        oh, ol = om[d]
        nh, nl = nws.get(d, (None, None))
        dh = f"{nh - oh:+.0f}" if nh is not None else "  -"
        dl = f"{nl - ol:+.0f}" if nl is not None else "  -"
        print(f"{d}   {oh:5.1f} / {ol:5.1f}    {str(nh or '-'):>4} / {str(nl or '-'):>4}    hi {dh}  lo {dl}")


def log():
    issued = datetime.now(TZ).date().isoformat()
    rec = {"issued": issued, "openmeteo": openmeteo_forecast(6)}
    try:
        rec["nws"] = nws_forecast()[0]
    except Exception as e:
        rec["nws_error"] = str(e)
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"logged forecasts issued {issued}")


def score():
    if not LOG.exists():
        print("no log yet")
        return
    recs = [json.loads(l) for l in LOG.read_text().splitlines() if l.strip()]
    stn = station_daily(30)
    errs = defaultdict(list)  # (source, lead, hi|lo) -> errors
    for r in recs:
        issued = date.fromisoformat(r["issued"])
        for src in ("openmeteo", "nws"):
            for d, (hi, lo) in (r.get(src) or {}).items():
                lead = (date.fromisoformat(d) - issued).days
                if d in stn and 1 <= lead <= 5:
                    sh, sl = stn[d]
                    if hi is not None:
                        errs[(src, lead, "hi")].append(hi - sh)
                    if lo is not None:
                        errs[(src, lead, "lo")].append(lo - sl)
    if not errs:
        print("nothing to score yet (needs forecast days that have passed)")
        return
    print("source      lead   n   high bias  MAE |  low bias  MAE")
    for src in ("openmeteo", "nws"):
        for lead in range(1, 6):
            h, l = errs.get((src, lead, "hi"), []), errs.get((src, lead, "lo"), [])
            if h or l:
                fmt = lambda e: f"{sum(e)/len(e):+6.1f} {sum(map(abs, e))/len(e):5.1f}" if e else "     -     -"
                print(f"{src:10s}  {lead}d   {max(len(h), len(l)):3d}  {fmt(h)}   | {fmt(l)}")


if __name__ == "__main__":
    config.load_env()
    {"backtest": backtest, "today": today, "log": log, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "today"]()
