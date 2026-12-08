"""Display settings for the Kindle dashboard, kept in display.json next to this file.

    light_off / light_on   front light off between these times (the dashboard keeps updating);
                           at light_on it returns to the level last set with the corner taps
    usb_side               which side the Kindle's USB port faces when it stands sideways
                           ("right" or "left"); sets the image rotation and the tap corners
    layout                 "landscape" (the new design) or "portrait" (the original dashboard)
    demo                   true: the spending screen shows made-up numbers (spending_demo.py)

The Kindle asks GET /mode every minute and gets back e.g. "day right" or "night right".
Brightness (bottom corners) and black/white theme (top-left corner) are set on the Kindle
itself by tapping, and it remembers them. Edit display.json to change anything; it's re-read on every request.

    .venv/bin/python light.py      # show settings and current mode
"""
import json
from datetime import datetime
from pathlib import Path

from config import TZ

FILE = Path(__file__).parent / "display.json"
DEFAULT = {"light_off": "21:00", "light_on": "06:00", "usb_side": "right", "layout": "landscape", "demo": False}


def load():
    if not FILE.exists():
        FILE.write_text(json.dumps(DEFAULT, indent=2) + "\n")
    cfg = dict(DEFAULT)
    try:
        cfg.update(json.loads(FILE.read_text()))
    except Exception as e:
        print(f"display.json problem, using defaults: {e}", flush=True)
    return cfg


def is_night(cfg, now=None):
    t = (now or datetime.now(TZ)).strftime("%H:%M")
    off, on = cfg["light_off"], cfg["light_on"]
    return (t >= off or t < on) if off > on else (off <= t < on)


def mode():
    cfg = load()
    side = "left" if cfg.get("usb_side") == "left" else "right"
    return f"{'night' if is_night(cfg) else 'day'} {side}"


if __name__ == "__main__":
    print(json.dumps(load(), indent=2))
    print("now:", mode())
