from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.paths import resource_path
from app.core.image_layout import OUTPUT_SIZE


def font(size=30):
    path = resource_path("assets/fonts/DejaVuSans.ttf")
    if not path.exists():
        raise RuntimeError("缺少内置西里尔字体 assets/fonts/DejaVuSans.ttf，请恢复字体资源")
    return ImageFont.truetype(str(path), size)


def compose_dimensions(product, main: Path, output: Path):
    if any(v is None for v in product.dimensions):
        raise ValueError("缺少包装长宽高，不能编造尺寸规格卡")
    card = Image.new("RGB", OUTPUT_SIZE, "#f5f7fa")
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((68, 80, 1660, 270), radius=34, fill="#173d52")
    draw.text((120, 135), "Размеры и характеристики", font=font(70), fill="white")
    with Image.open(main) as source:
        thumbnail = ImageOps.contain(source.convert("RGB"), (1488, 1190))
        card.paste(thumbnail, ((1728 - thumbnail.width) // 2, 340 + (1190 - thumbnail.height) // 2))
    draw.text((100, 1610), "Размеры упаковки", font=font(54), fill="#173d52")
    labels = [("Длина", product.length_cm), ("Ширина", product.width_cm), ("Высота", product.height_cm)]
    for i, (label, value) in enumerate(labels):
        x = 100 + i * 510
        draw.text((x, 1740), label, font=font(42), fill="#576674")
        draw.text((x, 1830), f"{value:g} см", font=font(66), fill="#173d52")
    if product.weight_g:
        draw.text((100, 2080), f"Вес с упаковкой: {product.weight_g:g} г", font=font(46), fill="#576674")
    output.parent.mkdir(parents=True, exist_ok=True)
    card.save(output, "JPEG", quality=95)
    return output
