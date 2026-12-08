"""Landscape weather dashboard, after the design mock (white on black, Helvetica Bold, line icons).

Renders 1448x1072 (the Paperwhite 4 screen turned sideways). Current readings come from the
Ambient station, the condition and 5-day forecast from Open-Meteo, active alerts from NWS.

    .venv/bin/python weather_landscape.py            # live data -> out/landscape.png
    .venv/bin/python weather_landscape.py --alert    # also render a sample alert -> out/landscape_alert.png

Icons: Lucide, in assets/icons/ (scripts/export_icons.swift); optionally SF Symbols (see icon_file).
"""
import functools
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config
import weather

W, H = 1448, 1072
M = 44
ICONS = config.ROOT / "assets" / "icons"    # Lucide (ISC), committed
SF = config.ROOT / "assets" / "symbols"      # optional, local only
OUT = config.ROOT / "out" / "landscape.png"

WHITE, SOFT, DIM = 255, 200, 160   # soft/dim grays for secondary text (16-level panel)


# Helvetica on a Mac; common open fonts elsewhere. Or set "fonts": {"regular": path, "bold": path}
# in config.json (a .ttc path can end in "#N" for face N).
FONT_CHOICES = [
    ("/System/Library/Fonts/Helvetica.ttc#0", "/System/Library/Fonts/Helvetica.ttc#1"),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
     "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]


@functools.lru_cache(maxsize=None)
def font_files():
    own = config.load().get("fonts")
    for reg, bold in ([(own["regular"], own["bold"])] if own else []) + FONT_CHOICES:
        if Path(reg.split("#")[0]).exists() and Path(bold.split("#")[0]).exists():
            return reg, bold
    raise SystemExit('No font found: set "fonts": {"regular": ..., "bold": ...} in config.json')


@functools.lru_cache(maxsize=None)
def font(size, bold=True):
    path, _, index = font_files()[1 if bold else 0].partition("#")
    return ImageFont.truetype(path, size, index=int(index or 0))


def condition(code, is_day=1):
    """WMO code -> (label, icon name)."""
    if code in (0, 1):
        return ("Clear" if code == 0 else "Mostly clear", "sun" if is_day else "moon-star")
    if code == 2:
        return ("Partly cloudy", "cloud-sun" if is_day else "cloud-moon")
    if code == 3:
        return ("Cloudy", "cloud")
    if code in (45, 48):
        return ("Fog", "cloud-fog")
    if 51 <= code <= 57:
        return ("Drizzle", "cloud-drizzle")
    if code in (65, 67):
        return ("Heavy rain", "cloud-rain-wind")
    if 61 <= code <= 67:
        return ("Rain", "cloud-rain")
    if 71 <= code <= 77 or code in (85, 86):
        return ("Snow", "cloud-snow")
    if 80 <= code <= 82:
        return ("Sun & showers" if is_day else "Showers", "cloud-sun-rain" if is_day else "cloud-rain")
    if code >= 95:
        return ("Thunder-storms", "cloud-lightning")
    return ("", "cloud")


# Optional: Apple's SF Symbols instead of Lucide ("icons": "sf-symbols" in config.json), for your
# own display only. Export them with scripts/export_symbols.swift; they're never committed.
SF_SYMBOLS = {
    "sun": "sun.max", "moon-star": "moon.stars", "cloud-sun": "cloud.sun", "cloud-moon": "cloud.moon",
    "cloud": "cloud", "cloud-fog": "cloud.fog", "cloud-drizzle": "cloud.drizzle", "cloud-rain": "cloud.rain",
    "cloud-rain-wind": "cloud.heavyrain", "cloud-sun-rain": "cloud.sun.rain", "cloud-snow": "cloud.snow",
    "cloud-lightning": "cloud.bolt.rain", "alert-triangle": "exclamationmark.triangle", "wind": "wind",
}


def icon_file(name):
    if config.load().get("icons") == "sf-symbols":
        sf = SF / f"{SF_SYMBOLS[name]}.png"
        if sf.exists():
            return sf
    return ICONS / f"{name}.png"


def symbol(img, name, cx, cy, box_w, box_h, shade=WHITE):
    """Paste an icon scaled to fit box, centred on (cx, cy)."""
    s = Image.open(icon_file(name)).getchannel("A")
    s = s.crop(s.getbbox())                       # icon sets pad differently; size by the drawing
    k = min(box_w / s.width, box_h / s.height)
    s = s.resize((round(s.width * k), round(s.height * k)), Image.LANCZOS)
    img.paste(shade, (round(cx - s.width / 2), round(cy - s.height / 2)), s)


def fit_lines(d, text, max_w, size, min_size=30):
    """Split text over at most two lines, shrinking the font until it fits max_w."""
    words = text.replace("-", "- ").split()
    while size >= min_size:
        f = font(size)
        if len(words) == 1:
            lines = [text]
        else:
            # best two-line split
            splits = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
            lines = list(min(splits, key=lambda p: max(d.textlength(x, font=f) for x in p)))
        lines = [l.replace("- ", "-") for l in lines]
        if max(d.textlength(l, font=f) for l in lines) <= max_w:
            return lines, f
        size -= 2
    return lines, font(min_size)


def fetch_alert():
    """Headline of the most severe active NWS alert for this point, or None."""
    order = {"Extreme": 0, "Severe": 1, "Moderate": 2, "Minor": 3}
    try:
        r = urllib.request.Request(
            f"https://api.weather.gov/alerts/active?point={config.LAT},{config.LON}",
            headers={"User-Agent": "eink-display weather dashboard", "Accept": "application/geo+json"})
        with urllib.request.urlopen(r, timeout=20) as resp:
            feats = json.load(resp).get("features", [])
    except Exception as e:
        print(f"alert fetch failed: {e}")
        return None
    if not feats:
        return None
    best = min(feats, key=lambda f: order.get(f["properties"].get("severity"), 9))
    return best["properties"]["event"]


def render(fc, st, now, alert=None):
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)

    # Header: place and date
    for y in (44, 240, 594):
        d.line([M, y, W - M, y], fill=WHITE, width=2)
    d.text((M, 160), config.PLACE, font=font(96), fill=WHITE, anchor="ls")
    d.text((W - M - 26, 160), now.strftime("%a, %b %-d"), font=font(96), fill=WHITE, anchor="rs")

    # Now: big temperature, detail line, condition (or alert) symbol + label
    cur = fc["current"]
    label, sym = condition(cur["weather_code"], cur.get("is_day", 1))
    if st and st.get("tempf") is not None:
        temp, feels = st["tempf"], st.get("feelsLike", st["tempf"])
        hum, wind, gust = st.get("humidity"), st.get("windspeedmph"), st.get("windgustmph")
    else:
        temp, feels = cur["temperature_2m"], cur.get("apparent_temperature", cur["temperature_2m"])
        hum, wind, gust = cur.get("relative_humidity_2m"), cur.get("wind_speed_10m"), None
    d.text((M, 490), f"{round(temp)}°F", font=font(250), fill=WHITE, anchor="ls")

    bits = [f"Feels {round(feels)}°"]
    if wind is not None:
        bits.append("Calm" if round(wind) == 0 and (gust or 0) < 5 else
                    f"Wind {round(wind)} mph" + (f", gusts {round(gust)}" if gust and gust >= wind + 5 else ""))
    if hum is not None:
        bits.append(f"Humidity {round(hum)}%")
    d.text((M + 6, 560), "  ·  ".join(bits), font=font(36, bold=False), fill=SOFT, anchor="ls")

    if alert:
        label, sym = alert, "alert-triangle"
    symbol(img, sym, 900, 418, 230, 210)
    lines, lf = fit_lines(d, label, W - M - 1070, 50)
    base = 436 if len(lines) == 1 else 410
    for i, line in enumerate(lines):
        d.text((1070, base + i * 58), line, font=lf, fill=WHITE, anchor="ls")

    # 5-day forecast
    daily = fc["daily"]
    pops = daily.get("precipitation_probability_max") or [None] * 5
    for i in range(min(5, len(daily["time"]))):
        cx = 172 + i * 277
        _, dsym = condition(daily["weather_code"][i])
        symbol(img, dsym, cx, 712, 120, 92)
        name = "Today" if i == 0 else datetime.fromisoformat(daily["time"][i]).strftime("%a")
        d.text((cx, 822), name, font=font(38), fill=WHITE, anchor="ms")
        d.text((cx, 904), f"{round(daily['temperature_2m_max'][i])}°", font=font(64), fill=WHITE, anchor="ms")
        d.text((cx, 970), f"{round(daily['temperature_2m_min'][i])}°", font=font(44), fill=SOFT, anchor="ms")
        if pops[i] and pops[i] >= 10:
            kind = "snow" if dsym == "cloud-snow" else "rain"
            d.text((cx, 1030), f"{pops[i]}% {kind}", font=font(32, bold=False), fill=DIM, anchor="ms")
    return img


def save(img, out):
    out.parent.mkdir(exist_ok=True)
    tmp = out.with_suffix(".tmp.png")
    img.save(tmp, optimize=True)
    tmp.replace(out)  # atomic, so the Kindle never downloads a half-written file
    return out


def build(sample_alert=None):
    config.load_env()
    now = datetime.now(config.TZ)
    fc = weather.fetch_forecast()
    try:
        st = weather.fetch_station()
    except Exception as e:
        print(f"station fetch failed: {e}")
        st = None
    paths = [save(render(fc, st, now, fetch_alert()), OUT)]
    if sample_alert:  # same data, so only one Ambient request (1/second limit)
        paths.append(save(render(fc, st, now, sample_alert), OUT.with_name("landscape_alert.png")))
    return paths


if __name__ == "__main__":
    for p in build("Wind Advisory" if "--alert" in sys.argv else None):
        print("wrote", p)
