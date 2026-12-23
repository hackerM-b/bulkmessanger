"""Generate Apaka Legal Bulk Messenger brand icon (.ico & .png)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def generate_icon() -> Path:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded cobalt-indigo square background
    draw.rounded_rectangle((24, 24, size - 24, size - 24), radius=108, fill=(30, 64, 175, 255))

    # Crisp speech/message card glyph
    bubble = (118, 138, 394, 336)
    draw.rounded_rectangle(bubble, radius=34, outline=(255, 255, 255, 255), width=28)
    draw.polygon([(176, 326), (118, 396), (228, 326)], fill=(255, 255, 255, 255))
    draw.polygon([(180, 312), (144, 360), (206, 312)], fill=(30, 64, 175, 255))

    # Verification checkmark inside bubble
    draw.line([(194, 240), (238, 282), (326, 194)], fill=(147, 197, 253, 255), width=30, joint="curve")

    png_path = ASSETS / "counselreach.png"
    img.resize((256, 256), Image.Resampling.LANCZOS).save(png_path, format="PNG")

    ico_path = ASSETS / "counselreach.ico"
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated icon: {ico_path}")
    return ico_path


if __name__ == "__main__":
    # Remove any legacy sample Excel containing mock names
    old_sample = ASSETS / "sample_contacts.xlsx"
    if old_sample.exists():
        old_sample.unlink()
    generate_icon()
