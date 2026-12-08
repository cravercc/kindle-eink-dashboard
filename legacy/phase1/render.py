"""Render a dashboard PNG sized for an older Kindle Paperwhite.

Phase 1: static placeholder content. Later phases will pass real data in.

Usage:
    .venv/bin/python render.py            # writes both sizes into out/
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# Portrait framebuffer sizes.
SIZES = {
    "pw1-pw2": (758, 1024),   # Paperwhite 1 (2012) / Paperwhite 2 (2013), 212 ppi
    "pw3": (1072, 1448),      # Paperwhite 3 (2015) / Paperwhite 4 (2018), 300 ppi
}

FONT = "/System/Library/Fonts/HelveticaNeue.ttc"
OUT = Path(__file__).parent
EXT = OUT


def font(size, bold=False):
    # HelveticaNeue.ttc: index 0 = regular, 1 = bold
    return ImageFont.truetype(FONT, size, index=1 if bold else 0)


def render(width, height, label="CARD BALANCE", value="$1,234.56",
           sub="Static test image", footer="eink-display - phase 1"):
    s = width / 758  # scale everything off the PW1 width
    img = Image.new("L", (width, height), 255)  # 8-bit grayscale, white
    d = ImageDraw.Draw(img)

    def centered(y, text, f, fill=0):
        w = d.textlength(text, font=f)
        d.text(((width - w) / 2, y), text, font=f, fill=fill)

    m = int(40 * s)
    d.rectangle([m, m, width - m, height - m], outline=0, width=int(4 * s))

    centered(int(260 * s), label, font(int(44 * s), bold=True), fill=60)
    centered(int(360 * s), value, font(int(120 * s), bold=True))
    d.line([int(120 * s), int(540 * s), width - int(120 * s), int(540 * s)],
           fill=120, width=int(3 * s))
    centered(int(580 * s), sub, font(int(36 * s)), fill=40)

    # Gray ramp to check how the panel renders shades.
    steps, top = 8, int(760 * s)
    bw = (width - 2 * int(120 * s)) / steps
    for i in range(steps):
        x0 = int(120 * s + i * bw)
        d.rectangle([x0, top, int(x0 + bw), top + int(60 * s)],
                    fill=int(i * 255 / (steps - 1)), outline=0)

    centered(height - int(110 * s), footer, font(int(26 * s)), fill=90)
    return img


def main():
    OUT.mkdir(exist_ok=True)
    for name, (w, h) in SIZES.items():
        path = OUT / f"dashboard-{name}.png"
        img = render(w, h)
        img.save(path, optimize=True)
        img.save(EXT / path.name, optimize=True)  # copy that goes on the Kindle
        print(f"wrote {path} ({w}x{h})")


if __name__ == "__main__":
    main()
