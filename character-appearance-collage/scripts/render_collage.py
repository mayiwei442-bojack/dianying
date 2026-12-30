"""Render a character collage from a local JSON manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps


LANCZOS = Image.Resampling.LANCZOS


def open_image(path: Path, mode: str) -> Image.Image:
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert(mode)


def place_photo(tile: dict, base: Path, size: tuple[int, int]) -> Image.Image:
    photo = open_image(base / tile["image"], "RGB")
    if box := tile.get("crop"):
        left, top, right, bottom = box
        if not (0 <= left < right <= photo.width and 0 <= top < bottom <= photo.height):
            raise ValueError(f"Crop outside image: {tile['image']} {box}")
        photo = photo.crop(box)

    anchor = tuple(tile.get("anchor", (0.5, 0.5)))
    if len(anchor) != 2 or any(not 0 <= axis <= 1 for axis in anchor):
        raise ValueError(f"Anchor must contain two numbers between 0 and 1: {tile['image']}")
    return ImageOps.fit(photo, size, method=LANCZOS, centering=anchor).convert("RGBA")


def text_mark(
    text: str, font_path: Path | None, size: int, bounds: tuple[int, int]
) -> Image.Image:
    font = ImageFont.truetype(str(font_path), size) if font_path else ImageFont.load_default(size)
    left, top, right, bottom = font.getbbox(text, stroke_width=1)
    mark = Image.new("RGBA", (max(1, right - left), max(1, bottom - top)))
    ImageDraw.Draw(mark).text(
        (-left, -top), text, font=font, fill="white", stroke_width=1, stroke_fill="#171717"
    )
    mark.thumbnail(bounds, LANCZOS)
    return mark


def compose_mark(
    photo: Image.Image, tile: dict, base: Path, base_width: int, font_path: Path | None
) -> Image.Image:
    # Scale margin and logo width proportionally to this tile's actual width
    # so 3-column compact rows do not get oversized logos, while wide 1-tile rows cap at base_width.
    ref_width = min(photo.width, base_width)
    margin = max(2, round(ref_width * 0.026))
    ratio = tile.get("logo_width", 0.4)
    if not 0 < ratio <= 1:
        raise ValueError(f"Invalid logo_width for {tile['image']}")
    width = min(round(ref_width * ratio), photo.width - 2 * margin)
    height = round(photo.height * 0.27)
    bounds = (max(1, width), max(1, height))

    if tile.get("logo"):
        title = open_image(base / tile["logo"], "RGBA")
        box = title.getchannel("A").getbbox()
        if box is None:
            raise ValueError(f"Logo is fully transparent: {tile['logo']}")
        title = ImageOps.contain(title.crop(box), bounds, LANCZOS)
    else:
        title = text_mark(tile["title"], font_path, round(photo.height * 0.11), bounds)

    marks = [title]
    if label := tile.get("label"):
        label_size = max(7, round(photo.height * 0.042))
        marks.append(text_mark(label, font_path, label_size, bounds))

    side = tile.get("logo_side", "right")
    if side not in {"left", "right"}:
        raise ValueError(f"logo_side must be left or right: {tile['image']}")

    layer = Image.new("RGBA", photo.size)
    group_width = max(mark.width for mark in marks)
    group_x = margin if side == "left" else photo.width - margin - group_width
    y = photo.height - margin
    gap = max(2, round(photo.height * 0.017))
    for mark in reversed(marks):
        y -= mark.height
        x = group_x + (group_width - mark.width) // 2
        layer.alpha_composite(mark, (x, y))
        y -= gap

    alpha = layer.getchannel("A").filter(ImageFilter.GaussianBlur(max(1, photo.height * 0.007)))
    shadow = Image.new("RGBA", photo.size)
    shadow.putalpha(alpha.point(lambda value: round(value * 0.75)))
    photo.alpha_composite(shadow)
    photo.alpha_composite(layer)
    return photo


def layout(
    count: int,
    width: int,
    height: int,
    odd_layout: str = "middle_three",
    compact_row: int | None = None,
    compact_height_ratio: float = 0.80,
) -> list[tuple[int, int, int, int]]:
    """Return (left, top, width, height) for each tile.

    For odd counts >= 3:
      - middle_three (default): places the 3-tile compact row in the middle of the grid
        (e.g. 7 -> 2-3-2, 9 -> 2-3-2-2, 11 -> 2-2-3-2-2, 5 -> 3-2) so opening and finale
        tiles keep full regular dimensions.
      - bottom_three: places the 3-tile compact row on the last row.
      - wide: places a single full-width tile on the last row.
    """
    canvas_width = 2 * width
    if count % 2 == 0:
        return [(i % 2 * width, i // 2 * height, width, height) for i in range(count)]

    if count == 1 or odd_layout == "wide":
        regular = count - 1
        boxes = [(i % 2 * width, i // 2 * height, width, height) for i in range(regular)]
        boxes.append((0, regular // 2 * height, canvas_width, height))
        return boxes

    # Three-tile row (middle_three or bottom_three)
    pair_rows = (count - 3) // 2
    if odd_layout == "bottom_three":
        three_row_idx = pair_rows
    else:
        if compact_row is not None:
            if not 0 <= compact_row <= pair_rows:
                raise ValueError(f"compact_row must be between 0 and {pair_rows}, got {compact_row}")
            three_row_idx = compact_row
        else:
            three_row_idx = pair_rows // 2

    edges = [i * canvas_width // 3 for i in range(4)]
    compact_height = max(1, round(height * compact_height_ratio))
    total_rows = pair_rows + 1
    boxes: list[tuple[int, int, int, int]] = []
    top = 0
    for row_idx in range(total_rows):
        if row_idx == three_row_idx:
            boxes.extend(
                (left, top, right - left, compact_height)
                for left, right in zip(edges, edges[1:])
            )
            top += compact_height
        else:
            boxes.append((0, top, width, height))
            boxes.append((width, top, width, height))
            top += height
    return boxes


def resolve_odd_layout(manifest: dict) -> str:
    if odd_layout := manifest.get("odd_layout"):
        if odd_layout not in {"middle_three", "bottom_three", "wide"}:
            raise ValueError("odd_layout must be middle_three, bottom_three, or wide")
        return odd_layout
    if last_row := manifest.get("last_row"):
        if last_row == "wide":
            return "wide"
        if last_row == "three":
            return "bottom_three"
        raise ValueError("last_row must be wide or three")
    return "middle_three"


def mobile_portrait_layout(
    count: int,
    canvas_width: int = 1440,
    canvas_height: int = 2560,
    compact_row: int | None = None,
    compact_height_ratio: float = 0.80,
) -> list[tuple[int, int, int, int]]:
    """Return full-bleed 9:16 mobile vertical screen boxes filling canvas_width x canvas_height.

    - 1..5 tiles: 1-column vertical stack (all tiles identical size, full width!)
    - Even >= 6 (6, 8, 10, 12...): 2-column vertical grid filling exact canvas_height
    - Odd >= 7 (7, 9, 11, 13...): 2-column grid with a single 3-tile compact row in the middle
      (e.g. 9 -> 2-3-2-2, 11 -> 2-2-3-2-2, 13 -> 2-2-3-2-2-2) filling exact canvas_height.
    """
    if count <= 5:
        ys = [round(i * canvas_height / count) for i in range(count + 1)]
        return [(0, ys[i], canvas_width, ys[i + 1] - ys[i]) for i in range(count)]

    if count % 2 == 0:
        n_rows = count // 2
        xs = [0, canvas_width // 2, canvas_width]
        ys = [round(i * canvas_height / n_rows) for i in range(n_rows + 1)]
        boxes: list[tuple[int, int, int, int]] = []
        for r in range(n_rows):
            for c in range(2):
                boxes.append((xs[c], ys[r], xs[c + 1] - xs[c], ys[r + 1] - ys[r]))
        return boxes

    # Odd >= 7: middle-three compact row inside exact canvas_height
    pair_rows = (count - 3) // 2
    if compact_row is not None:
        if not 0 <= compact_row <= pair_rows:
            raise ValueError(f"compact_row must be between 0 and {pair_rows}, got {compact_row}")
        three_row_idx = compact_row
    else:
        three_row_idx = pair_rows // 2

    total_rows = pair_rows + 1
    weights = [compact_height_ratio if r == three_row_idx else 1.0 for r in range(total_rows)]
    total_w = sum(weights)
    cum = 0.0
    ys = [0]
    for w_val in weights:
        cum += w_val
        ys.append(round(cum * canvas_height / total_w))
    ys[-1] = canvas_height

    edges2 = [0, canvas_width // 2, canvas_width]
    edges3 = [round(i * canvas_width / 3) for i in range(4)]
    boxes = []
    for r in range(total_rows):
        h = ys[r + 1] - ys[r]
        if r == three_row_idx:
            for c in range(3):
                boxes.append((edges3[c], ys[r], edges3[c + 1] - edges3[c], h))
        else:
            for c in range(2):
                boxes.append((edges2[c], ys[r], edges2[c + 1] - edges2[c], h))
    return boxes


def render(manifest_path: Path) -> Image.Image:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    tiles = manifest["tiles"]
    if not tiles:
        raise ValueError("At least one tile is required")
    layout_mode = manifest.get("layout_mode", "grid")
    compact_row = manifest.get("compact_row")
    compact_height_ratio = float(manifest.get("compact_height_ratio", 0.80))
    if not 0.4 <= compact_height_ratio <= 1.2:
        raise ValueError("compact_height_ratio must be between 0.4 and 1.2")

    if layout_mode == "mobile_portrait":
        canvas_w = int(manifest.get("canvas_width", 1440))
        canvas_h = int(manifest.get("canvas_height", 2560))
        boxes = mobile_portrait_layout(len(tiles), canvas_w, canvas_h, compact_row, compact_height_ratio)
        canvas = Image.new("RGB", (canvas_w, canvas_h))
        ref_base_width = canvas_w
    else:
        width, height = manifest.get("tile_width", 1200), manifest.get("tile_height", 600)
        if width < 64 or height < 64:
            raise ValueError("Tile dimensions must be at least 64 px")
        odd_layout = resolve_odd_layout(manifest)
        boxes = layout(len(tiles), width, height, odd_layout, compact_row, compact_height_ratio)
        canvas = Image.new("RGB", (2 * width, boxes[-1][1] + boxes[-1][3]))
        ref_base_width = width

    base = manifest_path.parent
    font = base / manifest["font"] if manifest.get("font") else None
    for tile, (left, top, w, h) in zip(tiles, boxes, strict=True):
        if not (tile.get("title") or tile.get("logo")):
            raise ValueError(f"Each tile needs a title or logo: {tile['image']}")
        photo = place_photo(tile, base, (w, h))
        canvas.paste(compose_mark(photo, tile, base, ref_base_width, font).convert("RGB"), (left, top))
    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview", type=Path, help="Optional separate JPEG preview")
    parser.add_argument("--preview-edge", type=int, default=1800)
    args = parser.parse_args()
    if args.preview and (args.preview_edge < 1 or args.output.resolve() == args.preview.resolve()):
        parser.error("Preview requires a positive edge length and a separate output path")
    try:
        canvas = render(args.manifest)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(args.output)
        if args.preview:
            canvas.thumbnail((args.preview_edge, args.preview_edge), LANCZOS)
            args.preview.parent.mkdir(parents=True, exist_ok=True)
            canvas.save(args.preview, format="JPEG", quality=94, optimize=True)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Unable to render collage: {error}\n")


if __name__ == "__main__":
    main()
