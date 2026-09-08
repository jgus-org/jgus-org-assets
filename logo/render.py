from __future__ import annotations

import argparse
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen, replayRecording
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont


HEIGHT = 300
BASELINE = 208
FONT_SIZE = 190
OVERLAP_EM = 0.225
SEPARATOR_PX = 4
FILL = "#111820"
DOT_FILL = "#202080"
WHITE = "#ffffff"
AVATAR_SIZE = 512
AVATAR_INSET = 32
CHARS = ("j", "g", "u", "s")
AVATAR_PNG_SIZES = (64, 128, 256, 512, 1024)
WORDMARK_PNG_WIDTHS = (256, 512, 1024, 2048)


@dataclass(frozen=True)
class Bounds:
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def width(self) -> float:
        return self.x_max - self.x_min

    @property
    def height(self) -> float:
        return self.y_max - self.y_min

    def union(self, other: Bounds) -> Bounds:
        return Bounds(
            min(self.x_min, other.x_min),
            min(self.y_min, other.y_min),
            max(self.x_max, other.x_max),
            max(self.y_max, other.y_max),
        )


@dataclass(frozen=True)
class Contour:
    path: str
    bounds: Bounds


@dataclass(frozen=True)
class Glyph:
    advance: float
    contours: tuple[Contour, ...]


@dataclass(frozen=True)
class PlacedPath:
    path: str
    x: float
    fill: str
    bounds: Bounds
    font_scale: float


def contour_recordings(
    font: TTFont, glyph_name: str
) -> list[list[tuple[str, tuple[object, ...]]]]:
    pen = DecomposingRecordingPen(font.getGlyphSet())
    font.getGlyphSet()[glyph_name].draw(pen)
    contours: list[list[tuple[str, tuple[object, ...]]]] = []
    current: list[tuple[str, tuple[object, ...]]] = []
    for command in pen.value:
        if command[0] == "moveTo":
            if current:
                raise ValueError(f"glyph {glyph_name} contains an unfinished contour")
            current = [command]
        elif command[0] in {"closePath", "endPath"}:
            if not current:
                raise ValueError(
                    f"glyph {glyph_name} contains a contour terminator without a start"
                )
            current.append(command)
            contours.append(current)
            current = []
        else:
            if not current:
                raise ValueError(
                    f"glyph {glyph_name} contains a drawing command outside a contour"
                )
            current.append(command)
    if current:
        raise ValueError(f"glyph {glyph_name} contains an unfinished contour")
    return contours


def make_glyph(font: TTFont, glyph_name: str) -> Glyph:
    glyph_set = font.getGlyphSet()
    contours = []
    for recording in contour_recordings(font, glyph_name):
        bounds_pen = BoundsPen(glyph_set)
        replayRecording(recording, bounds_pen)
        if bounds_pen.bounds is None:
            continue
        svg_pen = SVGPathPen(glyph_set)
        replayRecording(recording, svg_pen)
        x_min, y_min, x_max, y_max = bounds_pen.bounds
        contours.append(
            Contour(svg_pen.getCommands(), Bounds(x_min, y_min, x_max, y_max))
        )
    advance = font["hmtx"].metrics[glyph_name][0]
    return Glyph(advance, tuple(contours))


def dot_contours(glyph: Glyph) -> set[int]:
    indexed = sorted(enumerate(glyph.contours), key=lambda item: item[1].bounds.y_min)
    groups: list[list[tuple[int, Contour]]] = []
    group_max = -math.inf
    for item in indexed:
        if not groups or item[1].bounds.y_min > group_max:
            groups.append([item])
            group_max = item[1].bounds.y_max
        else:
            groups[-1].append(item)
            group_max = max(group_max, item[1].bounds.y_max)
    if len(groups) != 2:
        raise ValueError(f"j glyph has {len(groups)} separated ink groups")
    lower, upper = groups
    lower_max = max(contour.bounds.y_max for _, contour in lower)
    upper_min = min(contour.bounds.y_min for _, contour in upper)
    if lower_max >= upper_min:
        raise ValueError("j glyph has no empty gap between the stem and dot")
    return {index for index, _ in upper}


def placed_paths(font: TTFont) -> tuple[list[PlacedPath], Bounds, int]:
    units_per_em = font["head"].unitsPerEm
    scale = FONT_SIZE / units_per_em
    cmap = font.getBestCmap()
    glyphs = {character: make_glyph(font, cmap[ord(character)]) for character in CHARS}
    advances = {character: glyph.advance * scale for character, glyph in glyphs.items()}
    overlap = OVERLAP_EM * FONT_SIZE
    positions = [0.0]
    for character in CHARS[:-1]:
        positions.append(positions[-1] + advances[character] - overlap)
    total_width = positions[-1] + advances[CHARS[-1]]
    canvas_width = math.ceil(total_width + 180)
    start_x = (canvas_width - total_width) / 2
    j_dot = dot_contours(glyphs["j"])
    paths: list[PlacedPath] = []
    for character, position in zip(reversed(CHARS), reversed(positions), strict=True):
        glyph = glyphs[character]
        groups = (
            (
                tuple(
                    contour
                    for index, contour in enumerate(glyph.contours)
                    if index not in j_dot
                ),
                tuple(
                    contour
                    for index, contour in enumerate(glyph.contours)
                    if index in j_dot
                ),
            )
            if character == "j"
            else (glyph.contours,)
        )
        for group_index, group in enumerate(groups):
            if not group:
                raise ValueError(f"glyph {character} has an empty ink group")
            group_bounds = group[0].bounds
            for contour in group[1:]:
                group_bounds = group_bounds.union(contour.bounds)
            x_min = start_x + position + group_bounds.x_min * scale - SEPARATOR_PX
            x_max = start_x + position + group_bounds.x_max * scale + SEPARATOR_PX
            y_min = BASELINE - group_bounds.y_max * scale - SEPARATOR_PX
            y_max = BASELINE - group_bounds.y_min * scale + SEPARATOR_PX
            fill = DOT_FILL if character == "j" and group_index == 1 else FILL
            paths.append(
                PlacedPath(
                    " ".join(contour.path for contour in group),
                    start_x + position,
                    fill,
                    Bounds(x_min, y_min, x_max, y_max),
                    scale,
                )
            )
    bounds = paths[0].bounds
    for path in paths[1:]:
        bounds = bounds.union(path.bounds)
    return paths, bounds, canvas_width


def artwork(
    parent: ET.Element,
    paths: list[PlacedPath],
    scale: float = 1,
    x_offset: float = 0,
    y_offset: float = 0,
) -> None:
    group = ET.SubElement(parent, "g")
    if scale != 1 or x_offset != 0 or y_offset != 0:
        group.set(
            "transform", f"translate({x_offset:.9g} {y_offset:.9g}) scale({scale:.9g})"
        )
    for path_data in paths:
        path = ET.SubElement(group, "path")
        path.set("d", path_data.path)
        path.set(
            "transform",
            f"translate({path_data.x:.9g} {BASELINE:.9g}) scale({path_data.font_scale:.9g} {-path_data.font_scale:.9g})",
        )
        path.set("fill", path_data.fill)
        path.set("stroke", WHITE)
        path.set("stroke-width", f"{SEPARATOR_PX * 2 / path_data.font_scale:.9g}")
        path.set("stroke-linejoin", "round")
        path.set("paint-order", "stroke fill")


def svg_document(
    width: int,
    height: int,
    paths: list[PlacedPath],
    scale: float = 1,
    x_offset: float = 0,
    y_offset: float = 0,
) -> bytes:
    svg = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "viewBox": f"0 0 {width} {height}",
            "width": str(width),
            "height": str(height),
            "role": "img",
            "aria-labelledby": "title",
        },
    )
    title = ET.SubElement(svg, "title", {"id": "title"})
    title.text = "jgus wordmark, with a blue j dot"
    ET.SubElement(svg, "rect", {"width": "100%", "height": "100%", "fill": WHITE})
    artwork(svg, paths, scale, x_offset, y_offset)
    ET.indent(svg)
    return (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        + ET.tostring(svg, encoding="utf-8")
        + b"\n"
    )


def render_png(
    resvg: Path, source: Path, destination: Path, width: int, height: int | None = None
) -> None:
    command = [str(resvg), str(source), str(destination), "--width", str(width)]
    if height is not None:
        command.extend(["--height", str(height)])
    subprocess.run(command, check=True)


def links(name: str, sizes: tuple[int, ...]) -> str:
    items = [f'<a href="logo/{name}.svg">SVG</a>']
    items.extend(f'<a href="logo/{name}-{size}.png">{size}px PNG</a>' for size in sizes)
    return " · ".join(items)


def write_index(output: Path) -> None:
    output.joinpath("index.html").write_text(
        f"""<!doctype html>
<html lang="en">
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>jgus assets</title>
  <style>
    body {{ margin: 2rem; font-family: system-ui, sans-serif; color: #111820; }}
    main {{ max-width: 60rem; margin: auto; }}
    section {{ margin-block: 2rem; }}
    img {{ display: block; max-width: 100%; border: 1px solid #d8dbe2; margin-block: 1rem; }}
    .avatar {{ width: 16rem; }}
  </style>
  <main>
    <h1>jgus assets</h1>
    <section>
      <h2>Avatar</h2>
      <img class="avatar" src="logo/avatar.svg" alt="jgus wordmark">
      <p>{links("avatar", AVATAR_PNG_SIZES)}</p>
    </section>
    <section>
      <h2>Wordmark</h2>
      <img src="logo/wordmark.svg" alt="jgus wordmark">
      <p>{links("wordmark", WORDMARK_PNG_WIDTHS)}</p>
    </section>
  </main>
</html>
""",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resvg", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    logo = args.output / "logo"
    logo.mkdir()
    with TTFont(args.font) as font:
        paths, bounds, wordmark_width = placed_paths(font)
    wordmark = logo / "wordmark.svg"
    wordmark.write_bytes(svg_document(wordmark_width, HEIGHT, paths))
    for width in WORDMARK_PNG_WIDTHS:
        render_png(args.resvg, wordmark, logo / f"wordmark-{width}.png", width)
    available = AVATAR_SIZE - 2 * AVATAR_INSET
    scale = min(available / bounds.width, available / bounds.height)
    x_offset = AVATAR_SIZE / 2 - scale * (bounds.x_min + bounds.x_max) / 2
    y_offset = AVATAR_SIZE / 2 - scale * (bounds.y_min + bounds.y_max) / 2
    avatar = logo / "avatar.svg"
    avatar.write_bytes(
        svg_document(AVATAR_SIZE, AVATAR_SIZE, paths, scale, x_offset, y_offset)
    )
    for size in AVATAR_PNG_SIZES:
        render_png(args.resvg, avatar, logo / f"avatar-{size}.png", size, size)
    write_index(args.output)


if __name__ == "__main__":
    main()
