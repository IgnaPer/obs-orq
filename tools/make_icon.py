"""Genera assets/orqobs.ico: luna creciente naranja con punto azul sobre grafito (solo desarrollo; requiere Pillow).

    python tools/make_icon.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

BG = (24, 28, 36, 255)        # grafito
ACCENT = (232, 116, 59, 255)  # naranja
BLUE = (74, 144, 226, 255)
SIZE = 1024                   # se dibuja grande y se reduce (suaviza bordes)


def render() -> Image.Image:
    """Luna creciente naranja con un punto azul (el observador) sobre grafito."""
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=SIZE // 8, fill=BG)
    c = SIZE / 2
    r = SIZE * 0.31
    cx, cy = c - SIZE * 0.04, c + SIZE * 0.02
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ACCENT)
    # se recorta un disco desplazado para dejar la forma de luna creciente
    ox, oy, r2 = cx + SIZE * 0.14, cy - SIZE * 0.09, r * 0.86
    d.ellipse([ox - r2, oy - r2, ox + r2, oy + r2], fill=BG)
    # punto azul de observación
    px, py, pr = c + SIZE * 0.20, c - SIZE * 0.21, SIZE * 0.05
    d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=BLUE)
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
