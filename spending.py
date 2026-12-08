"""Spending screen for the Kindle (top-right tap), same look as the landscape weather screen.

Data comes from card.summary() (the card's alert and statement emails).

    .venv/bin/python spending.py          # real data -> out/spending.png
    .venv/bin/python spending.py mock     # made-up data (spending_demo.py) -> out/spending_mock.png
"""
import sys
from datetime import timedelta

from PIL import Image, ImageDraw

import weather_landscape as L
from weather_landscape import W, H, M, WHITE, SOFT, DIM, font

OUT = L.config.ROOT / "out" / "spending.png"


def money(v):
    return f"${v:,.0f}"


def fit(g, text, f, max_w):
    if g.textlength(text, font=f) <= max_w:
        return text
    while text and g.textlength(text + "…", font=f) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def render(d):
    img = Image.new("L", (W, H), 0)
    g = ImageDraw.Draw(img)
    for y in (44, 240, 640):
        g.line([M, y, W - M, y], fill=WHITE, width=2)

    # Header
    g.text((M, 160), "Spending", font=font(96), fill=WHITE, anchor="ls")
    g.text((W - M - 26, 160), f"Day {d['day']} of {d['days']}", font=font(96), fill=WHITE, anchor="rs")

    # Hero: spent so far this cycle + what it means
    g.text((M, 420), money(d["spent"]), font=font(190), fill=WHITE, anchor="ls")
    complete = d.get("complete", True)
    if complete:
        sub = f"spent since the {d['cycle_start'] - timedelta(days=1):%b %-d} statement"
    else:
        sub = f"spent since {d['tracking_since']:%b %-d} (tracking started)"
    g.text((M + 6, 478), sub, font=font(36, False), fill=SOFT, anchor="ls")

    x = 860
    pace = d["spent"] / d["day"] * d["days"]
    left = (d["target"] - d["spent"]) / max(1, d["days"] - d["day"])
    over = d["spent"] - d["target"] * d["day"] / d["days"]
    if complete:
        g.text((x, 320), f"{money(abs(over))} {'over' if over > 0 else 'under'} budget", font=font(48), fill=WHITE, anchor="ls")
        g.text((x, 380), f"On pace for {money(pace)}", font=font(40, False), fill=SOFT, anchor="ls")
        if d.get("prev_same") is not None:
            third = f"Last cycle by day {d['day']}: {money(d['prev_same'])}"
        else:
            third = f"Target {money(d['target'])}"
        g.text((x, 434), third, font=font(40, False), fill=SOFT, anchor="ls")
        g.text((x, 488), f"{money(max(0, left))}/day to stay under", font=font(40, False), fill=SOFT, anchor="ls")
    else:
        nxt = d["cycle_end"]
        g.text((x, 320), "Partial cycle", font=font(48), fill=WHITE, anchor="ls")
        g.text((x, 380), f"Alerts started {d['tracking_since']:%b %-d};", font=font(40, False), fill=SOFT, anchor="ls")
        g.text((x, 434), f"full numbers after {nxt:%b %-d}", font=font(40, False), fill=SOFT, anchor="ls")
        g.text((x, 488), f"Target {money(d['target'])}", font=font(40, False), fill=SOFT, anchor="ls")

    # Progress bar: spent vs target, with a marker where you "should" be today
    bx0, bx1, by0, by1 = M, W - M, 545, 590
    g.rectangle([bx0, by0, bx1, by1], outline=WHITE, width=3)
    fill_x = bx0 + (bx1 - bx0) * min(1, d["spent"] / d["target"])
    g.rectangle([bx0, by0, fill_x, by1], fill=WHITE)
    if complete:
        mark = bx0 + (bx1 - bx0) * d["day"] / d["days"]
        g.line([mark, by0 - 16, mark, by1 + 16], fill=DIM if mark < fill_x else WHITE, width=6)
        g.text((mark, by1 + 40), "budget for today", font=font(26, False), fill=SOFT, anchor="ms")

    # Statement history bars (+ this cycle: solid = so far, outline = projected)
    g.text((M, 700), f"LAST {len(d['history'])} CYCLES   - - -  TARGET {money(d['target'])}", font=font(30), fill=DIM, anchor="ls")
    hist = d["history"] + [("Now", pace if complete else d["spent"])]
    top, base = 740, 1010
    vmax = max(v for _, v in hist) * 1.08
    bw, gap = 72, 26
    y_of = lambda v: base - (base - top) * v / vmax
    for i, (lab, v) in enumerate(hist):
        x0 = M + i * (bw + gap)
        if lab == "Now":
            g.rectangle([x0, y_of(v), x0 + bw, base], outline=WHITE, width=3)
            g.rectangle([x0, y_of(d["spent"]), x0 + bw, base], fill=WHITE)
        else:
            g.rectangle([x0, y_of(v), x0 + bw, base], fill=SOFT)
        g.text((x0 + bw / 2, base + 36), lab, font=font(28), fill=WHITE, anchor="ms")
    ty = y_of(d["target"])
    chart_r = M + len(hist) * (bw + gap) - gap
    for xx in range(M, round(chart_r), 24):               # dashed target line
        g.line([xx, ty, xx + 12, ty], fill=WHITE, width=3)
    for i, (lab, v) in enumerate(hist):                    # values on top, over the line
        cx, f = M + i * (bw + gap) + bw / 2, font(26)
        box = g.textbbox((cx, y_of(v) - 10), f"{v / 1000:.1f}k", font=f, anchor="ms")
        g.rectangle([box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3], fill=0)
        g.text((cx, y_of(v) - 10), f"{v / 1000:.1f}k", font=f, fill=SOFT, anchor="ms")

    # Recent purchases + no-spend days
    rx = 830
    g.text((rx, 700), "RECENT", font=font(30), fill=DIM, anchor="ls")
    if not d["recent"]:
        g.text((rx, 760), "No purchases yet", font=font(34, False), fill=SOFT, anchor="ls")
    for i, (when, who, amt) in enumerate(d["recent"]):
        y = 760 + i * 52
        amount = f"${amt:,.2f}" if amt >= 0 else f"−${-amt:,.2f}"
        f = font(34)
        aw = g.textlength(amount, font=f)
        g.text((rx, y), when, font=font(32, False), fill=DIM, anchor="ls")
        g.text((rx + 110, y), fit(g, who, f, W - M - aw - 24 - (rx + 110)), font=f, fill=WHITE, anchor="ls")
        g.text((W - M, y), amount, font=f, fill=WHITE, anchor="rs")
    g.text((rx, 1040), f"No-spend days this cycle: {d['no_spend']}", font=font(32), fill=SOFT, anchor="ls")
    return img


def placeholder(message):
    img = Image.new("L", (W, H), 0)
    g = ImageDraw.Draw(img)
    for y in (44, 240):
        g.line([M, y, W - M, y], fill=WHITE, width=2)
    g.text((M, 160), "Spending", font=font(96), fill=WHITE, anchor="ls")
    g.text((W / 2, H / 2 + 60), message, font=font(48), fill=SOFT, anchor="ms")
    return img


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "mock":
        from spending_demo import DEMO      # made-up numbers
        out = L.save(render(DEMO), OUT.with_name("spending_mock.png"))
    else:
        import card
        out = L.save(render(card.summary()), OUT)
    print("wrote", out)
