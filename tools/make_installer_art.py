"""Genera el arte del asistente de instalación en installer/art/ (solo desarrollo; requiere Pillow).

    python tools/make_installer_art.py

Inno Setup 6 usa una imagen grande (bienvenida/final) y una chica (cabecera), con variantes por escala de DPI.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BG = (18, 20, 25)              # #121419 grafito
BG_DEEP = (11, 12, 15)         # #0b0c0f
ACCENT = (232, 116, 59)        # naranja de la luna
BLUE = (74, 144, 226)
TEXT = (230, 232, 236)
MUTED = (139, 146, 158)

# escala % -> (grande, chica), tamaños de Inno Setup 6
LARGE = {100: (164, 314), 125: (192, 386), 150: (246, 459), 175: (273, 556), 200: (328, 628), 225: (355, 700), 250: (410, 797)}
SMALL = {100: (55, 55), 125: (64, 68), 150: (83, 80), 175: (92, 97), 200: (110, 106), 225: (119, 123), 250: (138, 140)}
SS = 4  # supermuestreo


def font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    for name in ("segoeuib.ttf" if bold else "segoeui.ttf", "arialbd.ttf" if bold else "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def moon(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, bg: tuple) -> None:
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ACCENT)
    ox, oy, r2 = cx + r * 0.45, cy - r * 0.29, r * 0.86
    d.ellipse([ox - r2, oy - r2, ox + r2, oy + r2], fill=bg)
    pr = r * 0.16
    px, py = cx + r * 0.65, cy - r * 0.68
    d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=BLUE)


def large(w: int, h: int) -> Image.Image:
    W, H = w * SS, h * SS
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, int(H * 0.012)], fill=ACCENT)           # filete superior fino
    moon(d, W / 2, H * 0.36, W * 0.27, BG)
    d.text((W / 2, H * 0.62), "Obs.Orq", font=font(int(W * 0.16), True), fill=TEXT, anchor="mm")
    sub = ("Observabilidad", "en orquestación de IA")
    for i, line in enumerate(sub):
        d.text((W / 2, H * (0.69 + i * 0.04)), line, font=font(int(W * 0.082)), fill=MUTED, anchor="mm")
    return img.resize((w, h), Image.LANCZOS)


def small(w: int, h: int) -> Image.Image:
    W, H = w * SS, h * SS
    img = Image.new("RGB", (W, H), BG_DEEP)
    d = ImageDraw.Draw(img)
    moon(d, W / 2, H / 2, min(W, H) * 0.27, BG_DEEP)
    return img.resize((w, h), Image.LANCZOS)


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "installer" / "art"
    out.mkdir(parents=True, exist_ok=True)
    for pct, (w, h) in LARGE.items():
        large(w, h).save(out / f"wizard-{pct}.bmp")
    for pct, (w, h) in SMALL.items():
        small(w, h).save(out / f"small-{pct}.bmp")
    print("ok:", out)


if __name__ == "__main__":
    main()
