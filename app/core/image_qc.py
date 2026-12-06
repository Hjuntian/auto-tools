from pathlib import Path

from PIL import Image, ImageStat


def inspect_image(path: Path, role="detail", min_size=800):
    errors = []
    try:
        with Image.open(path) as source:
            source.load()
            image = source.convert("RGB")
            if min(image.size) < min_size: errors.append("low_resolution")
            if abs(image.width / image.height - 3 / 4) > .005: errors.append("aspect_ratio_not_3_4")
            if max(ImageStat.Stat(image).stddev) < 5: errors.append("blank_or_solid_image")
            if role == "main":
                small = image.resize((200, 200))
                pixels = list(getattr(small, "get_flattened_data", small.getdata)())
                is_white = lambda pixel: min(pixel) >= 242
                border = [pixels[y * 200 + x] for y in range(200) for x in range(200) if x < 10 or y < 10 or x >= 190 or y >= 190]
                if sum(map(is_white, border)) / len(border) < .8: errors.append("main_border_not_white")
                occupancy = sum(not is_white(p) for p in pixels) / len(pixels)
                if not .12 <= occupancy <= .9: errors.append("subject_occupancy_invalid")
    except (OSError, ValueError, Image.DecompressionBombError): errors.append("image_decode_failed")
    return errors


def inspect_suite(images):
    errors = [f"missing_{role}" for role in ("main", "scene", "dimension") if role not in images]
    for role, path in images.items():
        errors.extend(f"{role}:{reason}" for reason in inspect_image(Path(path), role))
    return errors
