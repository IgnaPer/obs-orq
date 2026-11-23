"""Genera assets/orqobs.ico: estrella de 8 rayos naranja sobre grafito (solo desarrollo; requiere Pillow).

    python tools/make_icon.py
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

BG = (24, 28, 36, 255)        # grafito
ACCENT = (232, 116, 59, 255)  # naranja
SIZE = 1024                   # se dibuja grande y se reduce (suaviza bordes)


def ray(draw: ImageDraw.ImageDraw, cx: float, cy: float, angle: float, length: float, width: float) -> None:
    """Rayo afilado: base ancha en el centro, punta fina."""
    ux, uy = math.cos(angle), math.sin(angle)
    px, py = -uy, ux
    tip = (cx + ux * length, cy + uy * length)
    b1 = (cx + px * width, cy + py * width)
    b2 = (cx - px * width, cy - py * width)
    draw.polygon([b1, tip, b2], fill=ACCENT)


def render() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=SIZE // 8, fill=BG)
    c = SIZE / 2
    for i in range(8):
        long_ray = i % 2 == 0
        ray(d, c, c, math.radians(i * 45 - 90), SIZE * (0.38 if long_ray else 0.30), SIZE * (0.055 if long_ray else 0.045))
    r = SIZE * 0.06
    d.ellipse([c - r, c - r, c + r, c + r], fill=ACCENT)
    return img


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "assets"
    out.mkdir(exist_ok=True)
    img = render()
    sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    img.save(out / "orqobs.ico", sizes=sizes)
    img.resize((256, 256), Image.LANCZOS).save(out / "orqobs.png")
    print("ok:", out / "orqobs.ico")


if __name__ == "__main__":
    main()
