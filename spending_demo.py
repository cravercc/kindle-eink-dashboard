"""Demo spending screen with made-up numbers, safe to share publicly (e.g. a LinkedIn post).

Nothing here comes from real card data: a typical US household card budget and
familiar merchants.

    .venv/bin/python spending_demo.py      # -> out/spending_demo.png (+ _light)
"""
from datetime import date

from PIL import ImageOps

import spending
from weather_landscape import save

OUT = spending.OUT.with_name("spending_demo.png")

DEMO = {
    "cycle_start": date(2026, 11, 25), "cycle_end": date(2026, 12, 24),
    "day": 12, "days": 30,
    "spent": 1184.37,          # so far this cycle
    "target": 2500,            # monthly card budget
    "complete": True,
    "tracking_since": date(2026, 1, 1),
    "prev_same": 962.18,       # last cycle by the same day
    "history": [("Jun", 2412.55), ("Jul", 2896.10), ("Aug", 2638.42),
                ("Sep", 3104.77), ("Oct", 2571.30), ("Nov", 2789.64)],
    "recent": [("Today", "Good Earth", 87.42), ("Today", "Longway", 6.45),
               ("Thu", "In-N-Out", 48.10), ("Wed", "Amazon", 34.99), ("Wed", "Home Depot", 14.85)],
    "no_spend": 3,
}


if __name__ == "__main__":
    img = spending.render(DEMO)
    save(img, OUT)
    save(ImageOps.invert(img), OUT.with_name("spending_demo_light.png"))
    print("wrote", OUT)
