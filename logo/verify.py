from __future__ import annotations

import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image


AVATAR_SIZES = (64, 128, 256, 512, 1024)
WORDMARK_WIDTHS = (256, 512, 1024, 2048)
WHITE = (255, 255, 255, 255)


def png_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        if image.format != "PNG" or image.mode != "RGBA":
            raise ValueError(f"{path.name} is not an RGBA PNG")
        return image.size


def main() -> None:
    site = Path(sys.argv[1])
    logo = site / "logo"
    for size in AVATAR_SIZES:
        path = logo / f"avatar-{size}.png"
        if png_size(path) != (size, size):
            raise ValueError(f"{path.name} has incorrect dimensions")
    root = ET.parse(logo / "wordmark.svg").getroot()
    width = int(root.get("width", ""))
    height = int(root.get("height", ""))
    for requested_width in WORDMARK_WIDTHS:
        path = logo / f"wordmark-{requested_width}.png"
        if png_size(path) != (requested_width, round(requested_width * height / width)):
            raise ValueError(f"{path.name} has incorrect dimensions")
    for name in ("wordmark.svg", "avatar.svg"):
        svg_root = ET.parse(logo / name).getroot()
        tags = {element.tag.rsplit("}", 1)[-1] for element in svg_root.iter()}
        if tags - {"svg", "title", "rect", "g", "path"}:
            raise ValueError(f"{name} contains elements other than paths and metadata")
        source = (logo / name).read_text(encoding="utf-8")
        if "url(" in source or "@font-face" in source:
            raise ValueError(f"{name} contains a network or font reference")
        fills = {
            path.get("fill")
            for path in svg_root.findall(".//{http://www.w3.org/2000/svg}path")
        }
        if not {"#111820", "#202080"} <= fills:
            raise ValueError(f"{name} does not contain the wordmark colors")
    with Image.open(logo / "avatar-512.png") as avatar:
        pixels = avatar.convert("RGBA")
    if pixels.getpixel((194, 256)) != WHITE:
        raise ValueError("g counter is not white in the rendered PNG")
    if pixels.getpixel((132, 120)) != (32, 32, 128, 255):
        raise ValueError("j dot does not have the expected blue color")
    if pixels.getpixel((130, 300)) != (17, 24, 32, 255):
        raise ValueError("wordmark body does not have the expected color")


if __name__ == "__main__":
    main()
