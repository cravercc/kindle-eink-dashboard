"""Render the README screenshots into docs/images/ from public data only: live weather for the
example location in config.example.json, and the made-up spending in spending_demo.py.

    EINK_CONFIG=/dev/null/none .venv/bin/python scripts/screenshots.py
(EINK_CONFIG pointing nowhere = use config.example.json alone, whatever your config.json says.)
"""
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

if config.FILE.exists():
    sys.exit("Run with EINK_CONFIG pointing at a missing file, so your own config.json isn't used.")

from PIL import ImageOps  # noqa: E402

import spending  # noqa: E402
import spending_demo  # noqa: E402
import weather  # noqa: E402
import weather_landscape as L  # noqa: E402

out = config.ROOT / "docs" / "images"
out.mkdir(parents=True, exist_ok=True)
os.environ.pop("AMBIENT_API_KEY", None)           # never your station: Open-Meteo only
img = L.render(weather.fetch_forecast(), None, datetime.now(config.TZ), L.fetch_alert())
L.save(img, out / "weather.png")
L.save(ImageOps.invert(img), out / "weather_light.png")
img = spending.render(spending_demo.DEMO)
L.save(img, out / "spending.png")
L.save(ImageOps.invert(img), out / "spending_light.png")
print("wrote", *sorted(p.name for p in out.glob("*.png")))
