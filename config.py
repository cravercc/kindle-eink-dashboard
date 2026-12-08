"""Settings shared by every part of the dashboard.

Two files next to this one, both kept out of git:
    config.json   your location and card settings; copy config.example.json to start.
                  Anything you leave out falls back to config.example.json.
    .env          secrets: API keys, token paths, the Kindle access key; copy .env.example.

    .venv/bin/python config.py      # print the settings in effect
"""
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
EXAMPLE = ROOT / "config.example.json"
FILE = Path(os.environ.get("EINK_CONFIG") or ROOT / "config.json")   # EINK_CONFIG: another file


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load():
    """Current settings: the example's values, overridden by config.json. Read fresh each call,
    so edits to config.json take effect without restarting the server."""
    cfg = json.loads(EXAMPLE.read_text())
    if FILE.exists():
        _merge(cfg, json.loads(FILE.read_text()))
    return cfg


def load_env():
    """Put .env's KEY=value lines into os.environ (values already set win)."""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


# Location is fixed for the life of the process (restart the server after changing it).
_loc = load()["location"]
PLACE = _loc["name"]
LAT, LON = _loc["lat"], _loc["lon"]
TZ_NAME = _loc["timezone"]
TZ = ZoneInfo(TZ_NAME)


if __name__ == "__main__":
    print(json.dumps(load(), indent=2))
    print("using", FILE.name if FILE.exists() else f"{EXAMPLE.name} only (no {FILE.name} yet)")
