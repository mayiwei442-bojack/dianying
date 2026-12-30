"""Build a numbered multi-candidate contact sheet for user frame selection."""

from __future__ import annotations

import argparse
import json
import string
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


LANCZOS = Image.Resampling.LANCZOS


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


def render_sheet(manifest_path: Path) -> Image.Image:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    slots = manifest.get("slots", [])
    if not slots:
        raise ValueError("Manifest must contain at least one slot")

    base = manifest_path.parent
    tw = int(manifest.get("thumb_width", 360))
    th = int(manifest.get("thumb_height", 200))
    label_w = int(manifest.get("label_width", 220))
    max_cols = max(len(s.get("candidates", [])) for s in slots)
    if max_cols < 1:
        raise ValueError("Each slot needs at least one candidate image")

    pad = 6
    cell_w = tw + pad
    cell_h = th + pad
    canvas = Image.new("RGB", (label_w + max_cols * cell_w + pad, len(slots) * cell_h + pad), (20, 22, 26))
    draw = ImageDraw.Draw(canvas)
    title_font = load_font(16)
    tag_font = load_font(15)

    letters = string.ascii_uppercase
    for r_i, slot in enumerate(slots):
        y = pad + r_i * cell_h
        slot_id = str(slot.get("id", f"{r_i + 1:02d}"))
        slot_title = str(slot.get("title", slot_id))
        draw.rectangle([pad, y, label_w - pad, y + th], fill=(32, 36, 44))
        draw.text((pad + 10, y + 14), f"#{slot_id}", fill=(255, 220, 80), font=title_font)
        # Simple wrap for slot title
        lines = []
        cur = ""
        for ch in slot_title:
            if len(cur) >= 16 and ch in " -/:":
                lines.append(cur)
                cur = ""
            else:
                cur += ch
        if cur:
            lines.append(cur)
        for li, line in enumerate(lines[:5]):
            draw.text((pad + 10, y + 42 + li * 22), line.strip(), fill=(235, 238, 245), font=title_font)

        for c_i, cand in enumerate(slot.get("candidates", [])):
            x = label_w + c_i * cell_w
            img_path = base / cand["image"]
            code = f"{slot_id}-{letters[c_i] if c_i < len(letters) else c_i + 1}"
            draw.rectangle([x, y, x + tw, y + th], fill=(12, 13, 16))
            if img_path.exists():
                with Image.open(img_path) as raw:
                    im = ImageOps.exif_transpose(raw).convert("RGB")
                    orig_w, orig_h = im.size
                    im.thumbnail((tw, th), LANCZOS)
                    px = x + (tw - im.width) // 2
                    py = y + (th - im.height) // 2
                    canvas.paste(im, (px, py))
                tag = f"{code} ({orig_w}x{orig_h})"
                if note := cand.get("note"):
                    tag = f"{tag} {note}"
            else:
                tag = f"{code} MISSING"
            bbox = draw.textbbox((x + 6, y + 4), tag, font=tag_font)
            draw.rectangle([x, y, min(x + tw, bbox[2] + 8), bbox[3] + 6], fill=(0, 0, 0))
            draw.text((x + 6, y + 4), tag, fill=(255, 230, 80), font=tag_font)

    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sheet = render_sheet(args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.output, format="JPEG", quality=90, optimize=True)


if __name__ == "__main__":
    main()
