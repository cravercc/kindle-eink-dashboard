"""Weather dashboard for the Kindle Paperwhite 4 (1072x1448, 8-bit grayscale).

Current readings come from your Ambient Weather station (AWN API) when keys are set;
sky condition and the 5-day forecast come from Open-Meteo (free, no key).

Location comes from config.json (see config.py); keys go in .env (never commit it):
    AMBIENT_API_KEY=...
    AMBIENT_APPLICATION_KEY=...
    AMBIENT_MAC=...            # optional: pick one station if the account has several

Usage:
    .venv/bin/python weather.py            # render once to out/weather.png
"""
import json
import math
import os
import urllib.parse
import urllib.request
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

import config
from config import ROOT, PLACE, LAT, LON, TZ, load_env  # noqa: F401  (re-exported)

OUT = ROOT / "out" / "weather.png"
W, H = 1072, 1448

FONT = "/System/Library/Fonts/HelveticaNeue.ttc"


# ---------------------------------------------------------------- data

def get_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "eink-display/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def fetch_forecast():
    q = urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max",
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
        "timezone": config.TZ_NAME, "forecast_days": 5,
    })
    return get_json(f"https://api.open-meteo.com/v1/forecast?{q}")


def fetch_station():
    """Latest readings from the Ambient Weather station, or None if not configured/failing."""
    api, app = os.environ.get("AMBIENT_API_KEY"), os.environ.get("AMBIENT_APPLICATION_KEY")
    if not (api and app):
        return None
    q = urllib.parse.urlencode({"apiKey": api, "applicationKey": app})
    devices = get_json(f"https://rt.ambientweather.net/v1/devices?{q}")
    want = os.environ.get("AMBIENT_MAC", "").lower()
    for d in devices:
        if not want or d.get("macAddress", "").lower() == want:
            data = d.get("lastData") or {}
            data["_name"] = (d.get("info") or {}).get("name")
            return data
    return None


# ---------------------------------------------------------------- conditions

def describe(code, is_day=1):
    """WMO weather code -> (label, icon kind)."""
    if code == 0:
        return ("Clear", "sun" if is_day else "moon")
    if code == 1:
        return ("Mostly clear", "sun" if is_day else "moon")
    if code == 2:
        return ("Partly cloudy", "partly")
    if code == 3:
        return ("Cloudy", "cloud")
    if code in (45, 48):
        return ("Fog", "fog")
    if 51 <= code <= 57:
        return ("Drizzle", "rain")
    if 61 <= code <= 67:
        return ("Rain", "rain")
    if 71 <= code <= 77:
        return ("Snow", "snow")
    if 80 <= code <= 82:
        return ("Showers", "rain")
    if code in (85, 86):
        return ("Snow showers", "snow")
    if code >= 95:
        return ("Thunderstorms", "thunder")
    return ("—", "cloud")


# ---------------------------------------------------------------- drawing

def font(size, bold=False):
    return ImageFont.truetype(FONT, size, index=1 if bold else 0)


def cloud(d, cx, cy, s, fill=255, outline=0, w=6):
    """Cloud centred at (cx, cy), roughly 2s wide."""
    parts = [(-0.55, 0.10, 0.45), (0.0, -0.20, 0.60), (0.55, 0.10, 0.45)]
    for dx, dy, r in parts:  # outlines first, then fill to merge the bumps
        x, y, rr = cx + dx * s, cy + dy * s, r * s
        d.ellipse([x - rr - w, y - rr - w, x + rr + w, y + rr + w], fill=outline)
    d.rectangle([cx - 0.55 * s, cy + 0.10 * s - w, cx + 0.55 * s, cy + 0.55 * s + w], fill=outline)
    for dx, dy, r in parts:
        x, y, rr = cx + dx * s, cy + dy * s, r * s
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=fill)
    d.rectangle([cx - 0.55 * s, cy + 0.10 * s, cx + 0.55 * s, cy + 0.55 * s], fill=fill)


def sun(d, cx, cy, s, w=6):
    r = s * 0.42
    for i in range(8):
        a = i * math.pi / 4
        d.line([cx + math.cos(a) * r * 1.35, cy + math.sin(a) * r * 1.35,
                cx + math.cos(a) * r * 1.85, cy + math.sin(a) * r * 1.85], fill=0, width=w)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=0, width=w)


def icon(img, kind, cx, cy, s):
    d = ImageDraw.Draw(img)
    w = max(3, int(s / 14))
    if kind == "sun":
        sun(d, cx, cy, s, w)
    elif kind == "moon":
        r = s * 0.5
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=0)
        o = r * 0.55
        d.ellipse([cx - r + o, cy - r - o * 0.3, cx + r + o, cy + r - o * 0.3], fill=255)
    elif kind == "partly":
        sun(d, cx + s * 0.25, cy - s * 0.25, s * 0.8, w)
        cloud(d, cx - s * 0.1, cy + s * 0.15, s * 0.75, w=w)
    elif kind == "cloud":
        cloud(d, cx, cy, s * 0.9, w=w)
    elif kind == "fog":
        cloud(d, cx, cy - s * 0.2, s * 0.75, w=w)
        for i, k in enumerate((0.45, 0.65, 0.85)):
            off = s * 0.15 * (i % 2)
            d.line([cx - s * 0.7 + off, cy + s * k, cx + s * 0.7 - off, cy + s * k], fill=0, width=w)
    elif kind in ("rain", "snow", "thunder"):
        cloud(d, cx, cy - s * 0.25, s * 0.8, w=w)
        for i in range(3):
            x = cx + (i - 1) * s * 0.42
            if kind == "rain":
                d.line([x + s * 0.08, cy + s * 0.45, x - s * 0.08, cy + s * 0.8], fill=0, width=w)
            elif kind == "snow":
                rr = s * 0.07
                for y in (cy + s * 0.5, cy + s * 0.8):
                    d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=0)
        if kind == "thunder":
            pts = [(cx + s * 0.05, cy + s * 0.35), (cx - s * 0.2, cy + s * 0.7),
                   (cx + s * 0.02, cy + s * 0.7), (cx - s * 0.12, cy + s * 1.0),
                   (cx + s * 0.25, cy + s * 0.58), (cx + s * 0.03, cy + s * 0.58)]
            d.polygon(pts, fill=0)


def text_w(d, s, f):
    return d.textlength(s, font=f)


def render(fc, st, now):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    M = 64

    # Header
    d.text((M, 50), PLACE, font=font(56, True), fill=0)
    date = now.strftime("%A, %B %-d")
    d.text((W - M - text_w(d, date, font(40)), 62), date, font=font(40), fill=40)
    d.line([M, 140, W - M, 140], fill=0, width=4)

    # Current conditions
    cur = fc["current"]
    label, kind = describe(cur["weather_code"], cur.get("is_day", 1))
    if st and st.get("tempf") is not None:
        temp = st["tempf"]
        feels = st.get("feelsLike", temp)
        hum = st.get("humidity")
        wind = st.get("windspeedmph")
        gust = st.get("windgustmph")
        rain = st.get("dailyrainin")
        source = "Your Ambient Weather station"
    else:
        temp = cur["temperature_2m"]
        feels = cur.get("apparent_temperature", temp)
        hum = cur.get("relative_humidity_2m")
        wind = cur.get("wind_speed_10m")
        gust = rain = None
        source = "Open-Meteo (station not connected)"

    icon(img, kind, M + 190, 390, 180)
    big = f"{round(temp)}°"
    fb = font(300, True)
    d.text((W - M - text_w(d, big, fb), 190), big, font=fb, fill=0)
    d.text((M + 30, 590), label, font=font(64, True), fill=0)

    details = [f"Feels like {round(feels)}°"]
    if hum is not None:
        details.append(f"Humidity {round(hum)}%")
    if wind is not None:
        details.append(f"Wind {round(wind)} mph" + (f", gusts {round(gust)}" if gust else ""))
    if rain:
        details.append(f'Rain today {rain:.2f}"')
    fd = font(40)
    y = 690
    for i in range(0, len(details), 2):
        row = "     ".join(details[i:i + 2])
        d.text((M + 30, y), row, font=fd, fill=30)
        y += 58

    # Forecast
    top = 830
    d.line([M, top, W - M, top], fill=0, width=4)
    d.text((M, top + 20), "5-DAY FORECAST", font=font(34, True), fill=60)
    daily = fc["daily"]
    row_h = 92
    y0 = top + 80
    for i in range(min(5, len(daily["time"]))):
        y = y0 + i * row_h
        day = datetime.fromisoformat(daily["time"][i])
        name = "Today" if i == 0 else day.strftime("%a")
        lab, kd = describe(daily["weather_code"][i])
        hi, lo = round(daily["temperature_2m_max"][i]), round(daily["temperature_2m_min"][i])
        pop = daily.get("precipitation_probability_max", [None] * 5)[i]
        cy = y + row_h / 2
        d.text((M, cy - 26), name, font=font(48, True), fill=0)
        icon(img, kd, M + 245, cy - 4, 44)
        d.text((M + 320, cy - 22), lab, font=font(40), fill=20)
        if pop and pop >= 10:
            p = f"{pop}%"
            d.text((W - M - 330 - text_w(d, p, font(34)), cy - 18), p, font=font(34), fill=90)
        hl = f"{hi}° / {lo}°"
        d.text((W - M - text_w(d, hl, font(48, True)), cy - 26), hl, font=font(48, True), fill=0)
        if i < 4:
            d.line([M, y + row_h, W - M, y + row_h], fill=200, width=2)

    # Footer
    foot = f"Updated {now.strftime('%-I:%M %p')}  ·  {source}"
    d.text(((W - text_w(d, foot, font(30))) / 2, H - 62), foot, font=font(30), fill=90)
    return img


def build():
    load_env()
    now = datetime.now(TZ)
    fc = fetch_forecast()
    try:
        st = fetch_station()
    except Exception as e:  # station problems shouldn't blank the display
        print(f"station fetch failed: {e}")
        st = None
    img = render(fc, st, now)
    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".tmp.png")
    img.save(tmp, optimize=True)
    tmp.replace(OUT)  # atomic, so the Kindle never downloads a half-written file
    return OUT, st is not None


if __name__ == "__main__":
    path, has_station = build()
    print(f"wrote {path} (station: {'yes' if has_station else 'no'})")
