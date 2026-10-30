#!/usr/bin/env python3
"""Generate the integration icon PNGs in custom_components/midea_mthermal/brand/ (needs Pillow).

Since Home Assistant 2026.3 a custom integration ships its own brand images in a
`brand/` folder next to manifest.json (icon.png 256x256, icon@2x.png 512x512);
the square icon doubles as the logo, so no logo files are needed.
"""

from __future__ import annotations

import math
import pathlib

from PIL import Image, ImageDraw

S = 1024
BG = (16, 110, 190, 255)
FG = (255, 255, 255, 255)
ACC = (255, 170, 40, 255)
OUT = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "midea_mthermal" / "brand"


def draw_icon() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, S - 1, S - 1), radius=S * 0.22, fill=BG)
    w = int(S * 0.045)
    d.rounded_rectangle((S * 0.14, S * 0.26, S * 0.86, S * 0.80), radius=S * 0.06, outline=FG, width=w)
    cx, cy, r = S * 0.40, S * 0.53, S * 0.17
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=FG, width=w)
    for k in range(3):
        a0 = k * 120 + 15
        d.pieslice((cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72), a0, a0 + 70, fill=FG)
    d.ellipse((cx - r * 0.18, cy - r * 0.18, cx + r * 0.18, cy + r * 0.18), fill=BG)
    for i in range(3):
        xx = S * 0.63 + i * S * 0.085
        # a smooth stroke: stamp overlapping discs along the sine path
        rad = S * 0.0175
        for t in range(0, 401):
            x = xx + math.sin(t / 400 * math.pi * 2) * S * 0.025
            y = S * 0.66 - t / 400 * S * 0.26
            d.ellipse((x - rad, y - rad, x + rad, y + rad), fill=ACC)
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    icon = draw_icon()
    icon.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
    icon.resize((512, 512), Image.LANCZOS).save(OUT / "icon@2x.png")


if __name__ == "__main__":
    main()
