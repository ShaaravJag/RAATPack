"""Draws the program's icon: version 3's, with a 4, so the two can be told apart in the Dock. And the two pictures of the Windows installer.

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



def side():
    """Beside the last page of the installer. Drawn for a screen at 200%, and Windows makes it smaller where that is needed."""
    picture = Image.new("RGBA", (328, 628), RED)
    draw = ImageDraw.Draw(picture)
    draw.rounded_rectangle([104, 196, 224, 316], radius=28, fill=WHITE)
    text(draw, (164, 256), "RA", 54, RED)
    text(draw, (164, 362), "RAAT-Pack 4", 38, WHITE)
    text(draw, (164, 404), "Rutgers Asphalt", 20, WHITE)
    text(draw, (164, 430), "Pavement Laboratory", 20, WHITE)
    return picture


def corner():
    """At the top right of its other pages, which are white there."""
    picture = Image.new("RGBA", (116, 116), WHITE)
    picture.alpha_composite(icon().crop((90, 90, 934, 934)).resize((104, 104), Image.LANCZOS), (6, 6))
    return picture


if __name__ == "__main__":
    for name, picture in {"setup-side": side(), "setup-corner": corner()}.items():
        picture.convert("RGB").quantize(256, dither=Image.Dither.NONE).save(HERE / "windows" / f"{name}.bmp")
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
