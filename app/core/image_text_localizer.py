import re
from pathlib import Path

from PIL import Image, ImageDraw

from app.core.dimension_composer import font
from app.core.image_layout import fit_portrait


def number_tokens(text):
    return re.findall(r"\d+(?:[.,]\d+)?", text)


def measurement_tokens(text):
    units = {"厘米": "cm", "公分": "cm", "см": "cm", "cm": "cm", "毫米": "mm", "мм": "mm", "mm": "mm",
             "公斤": "kg", "千克": "kg", "кг": "kg", "kg": "kg", "克": "g", "г": "g", "g": "g",
             "米": "m", "м": "m", "m": "m"}
    pattern = r"(\d+(?:[.,]\d+)?)\s*(厘米|公分|毫米|公斤|千克|см|мм|кг|cm|mm|kg|克|г|g|米|м|m)(?![a-zа-я])"
    return [(number, units[unit]) for number, unit in re.findall(pattern, text.lower())]


def validate_blocks(result, size):
    for block in result.blocks:
        left, top, right, bottom = block.bbox
        if not (0 <= left < right <= size[0] and 0 <= top < bottom <= size[1]):
            raise ValueError("OCR 文本框超出原图范围")
        if block.action == "translate":
            if number_tokens(block.source) != number_tokens(block.translated):
                raise ValueError("规格译文数字发生变化，已阻止回填")
            if measurement_tokens(block.source) != measurement_tokens(block.translated):
                raise ValueError("规格译文单位发生变化，已阻止回填")
            if not block.translated or re.search(r"[\u3400-\u9fff]", block.translated):
                raise ValueError("规格译文为空或仍含中文")


def render_translations(clean_base: Path, result, output: Path, original_size=None):
    with Image.open(clean_base) as opened:
        image = opened.convert("RGB")
    source_size = original_size or image.size
    validate_blocks(result, source_size)
    sx, sy = image.width / source_size[0], image.height / source_size[1]
    draw = ImageDraw.Draw(image)
    for block in result.blocks:
        left, top, right, bottom = [int(v * (sx if i % 2 == 0 else sy)) for i, v in enumerate(block.bbox)]
        # 已由提供器去字；填底保证原文不会穿透本地俄文文本。
        draw.rectangle((left, top, right, bottom), fill="white")
        if block.action == "drop": continue
        chosen = None
        for size in range(min(64, bottom - top - 4), 9, -1):
            candidate = font(size)
            box = draw.textbbox((0, 0), block.translated, font=candidate)
            if box[2] - box[0] <= right - left - 6 and box[3] - box[1] <= bottom - top - 4:
                chosen = candidate; break
        if chosen is None: raise ValueError("俄文无法在原文本框内清晰排版，请重审文本框")
        draw.text((left + 3, top + 2), block.translated, font=chosen, fill="#173d52", anchor="lt")
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, "JPEG", quality=95)
    fit_portrait(output)
    return output
