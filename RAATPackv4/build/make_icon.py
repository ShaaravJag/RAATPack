"""Draws the program's icon: version 3's, with a 4, so the two can be told apart in the Dock.

    python make_icon.py          # on a Mac, after a change to the drawing. The icons are kept in the project.
"""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
RED, WHITE = (0xCC, 0x00, 0x33, 255), (255, 255, 255, 255)
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def text(draw, middle, words, size, color):
    """Centered on the letters themselves. The line of a font has room above and below that they do not use."""
    font = ImageFont.truetype(BOLD, size)
    x0, y0, x1, y1 = draw.textbbox((0, 0), words, font=font)
    draw.text((middle[0] - (x0 + x1) / 2, middle[1] - (y0 + y1) / 2), words, font=font, fill=color)


def icon():
    image = Image.new("RGBA", (1024, 1024))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([100, 100, 924, 924], radius=200, fill=RED)
    text(draw, (512, 440), "RA", 360, WHITE)
    draw.rounded_rectangle([392, 640, 632, 840], radius=60, fill=WHITE)
    text(draw, (512, 740), "4", 180, RED)
    return image


if __name__ == "__main__":
    image = icon()
    image.save(HERE / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])       # for Windows
    with tempfile.TemporaryDirectory() as folder:
        icons = Path(folder) / "icon.iconset"
        icons.mkdir()
        for size in (16, 32, 128, 256, 512):
            image.resize((size, size), Image.LANCZOS).save(icons / f"icon_{size}x{size}.png")
            image.resize((2 * size, 2 * size), Image.LANCZOS).save(icons / f"icon_{size}x{size}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", str(icons), "-o", str(HERE / "icon.icns")], check=True)
    print("icon.icns and icon.ico are made")
