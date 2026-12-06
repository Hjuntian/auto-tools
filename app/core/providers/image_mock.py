from pathlib import Path

from PIL import Image, ImageDraw
from app.core.image_layout import OUTPUT_SIZE


class MockImageProvider:
    cache_key = "mock-v3-portrait"
    is_mock = True

    def generate(self, product, role, source: Path | None, output: Path, prompt):
        image = Image.new("RGB", OUTPUT_SIZE, "white" if role == "main" else "#e9e3d8")
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((410, 460, 1320, 1870), 74, fill="#2b6e79", outline="#174651", width=14)
        draw.rectangle((510, 600, 1220, 1440), fill="#79aab2")
        draw.ellipse((760, 1550, 970, 1760), fill="#c5dedb")
        if role != "main": draw.line((100, 1980, 1628, 1980), fill="#b0a99f", width=14)
        output.parent.mkdir(parents=True, exist_ok=True)
        image.save(output, "JPEG", quality=95)
        return output
