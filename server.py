"""Re-render the dashboard every 15 minutes and serve it to the Kindle on the home network.

Serves only these, on the home network:
    GET /weather.png               the dashboard, rotated for the Kindle (1072x1448), white on black
    GET /spending.png              card spending this billing cycle (the Kindle's top-right corner)
    ...?theme=light                either one black on white (the Kindle's top-left corner toggles)
    GET /mode                      "day right" / "night left" etc. (see light.py / display.json)

Access key: with KINDLE_KEY=<random string> in .env, every path must start with /<key>/
(e.g. http://mini:8787/<key>/weather.png in the Kindle's server_url) and anything else gets
404, so other devices on the Wi-Fi can't read the spending screen. Requests from the mini
itself (the watchdog) don't need it. Make a key with:
    python3 -c 'import secrets; print(secrets.token_urlsafe(16))'

Usage:
    .venv/bin/python server.py              # port 8787
"""
import hmac
import os
import threading
import time
import traceback
from datetime import datetime

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image, ImageOps

import card
import config
import light
import spending
import weather
import weather_landscape as L

PORT = 8787
INTERVAL = 15 * 60
OUTDIR = config.ROOT / "out"
SCREENS = {  # what the Kindle can ask for -> {theme: file}
    "/weather.png": {"dark": OUTDIR / "kindle.png", "light": OUTDIR / "kindle_light.png"},
    "/spending.png": {"dark": OUTDIR / "kindle_spending.png", "light": OUTDIR / "kindle_spending_light.png"},
}
KINDLE = SCREENS["/weather.png"]


def for_kindle(img, side):
    """Landscape 1448x1072 -> the panel's portrait 1072x1448, upright when stood on its side."""
    return img.transpose(Image.ROTATE_270 if side == "right" else Image.ROTATE_90)


def render_once():
    cfg = light.load()
    side = cfg["usb_side"]
    if cfg["layout"] == "portrait":                # original design: black on white
        path, station = weather.build()
        img = Image.open(path)
        L.save(img, KINDLE["light"])
        L.save(ImageOps.invert(img), KINDLE["dark"])
    else:
        config.load_env()
        now = datetime.now(config.TZ)
        fc = weather.fetch_forecast()
        try:
            st = weather.fetch_station()
        except Exception as e:
            print(f"station fetch failed: {e}", flush=True)
            st = None
        img = L.render(fc, st, now, L.fetch_alert())
        L.save(img, L.OUT)                         # landscape previews for the Mac
        L.save(ImageOps.invert(img), L.OUT.with_name("landscape_light.png"))
        img = for_kindle(img, side)
        L.save(img, KINDLE["dark"])
        L.save(ImageOps.invert(img), KINDLE["light"])
        station = st is not None
    return station


def render_spending():
    """Sync the card emails (if Gmail access is set up) and draw the spending screen."""
    config.load_env()
    side = light.load()["usb_side"]
    if os.environ.get("GMAIL_TOKEN") or os.environ.get("GMAIL_APP_PASSWORD"):
        try:
            n = card.sync()
            if n:
                print(f"{datetime.now():%H:%M:%S} card: {n} new emails", flush=True)
        except Exception as e:
            print(f"card sync failed: {e}", flush=True)
    try:
        if light.load().get("demo"):          # made-up numbers for photos (demo.py on/off)
            import spending_demo
            img = spending.render(spending_demo.DEMO)
        else:
            img = spending.render(card.summary())
    except Exception as e:
        print(f"spending screen: {e}", flush=True)
        img = spending.placeholder("Card emails not connected yet")
    img = for_kindle(img, side)
    files = SCREENS["/spending.png"]
    L.save(img, files["dark"])
    L.save(ImageOps.invert(img), files["light"])


def render_loop():
    while True:
        try:
            station = render_once()
            print(f"{datetime.now():%H:%M:%S} rendered (station: {station})", flush=True)
        except Exception:
            traceback.print_exc()  # keep serving the last good image
        try:
            render_spending()
        except Exception:
            traceback.print_exc()
        # Wake on the quarter hour so renders line up with the Kindle's fetches.
        time.sleep(INTERVAL - (time.time() % INTERVAL) + 5)


class Handler(BaseHTTPRequestHandler):
    def send(self, body, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        """Request path without the access key, or None if the key is required and wrong."""
        path = self.path.split("?")[0]
        key = os.environ.get("KINDLE_KEY", "")
        if not key:
            return path
        first, _, rest = path.lstrip("/").partition("/")   # "/<key>/weather.png" -> "<key>", "weather.png"
        if hmac.compare_digest(first.encode(), key.encode()):
            return "/" + rest
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return path                                # the mini's own watchdog
        return None

    def do_GET(self):
        path = self.route()
        if path == "/mode":
            return self.send(f"{light.mode()}\n".encode(), "text/plain")
        if path in SCREENS:
            f = SCREENS[path]["light" if "theme=light" in self.path else "dark"]
            if f.exists():
                return self.send(f.read_bytes(), "image/png")
        self.send_error(404)

    def log_message(self, fmt, *args):
        if "/mode" in getattr(self, "path", ""):
            return  # polled every minute; keep the log readable
        line = fmt % args
        key = os.environ.get("KINDLE_KEY")
        if key:
            line = line.replace(key, "<key>")         # keep the key out of the log
        print(f"{datetime.now():%H:%M:%S} {self.client_address[0]} {line}", flush=True)


if __name__ == "__main__":
    config.load_env()                                # KINDLE_KEY, before the first request
    threading.Thread(target=render_loop, daemon=True).start()
    print(f"serving /weather.png, /spending.png and /mode on port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
