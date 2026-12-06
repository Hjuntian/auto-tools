from pathlib import Path

from PIL import Image, ImageOps


# 商品成品图统一 3:4，原图等比补白后再执行 OCR，保持坐标体系一致。
OUTPUT_SIZE = (1728, 2304)
OUTPUT_SIZE_TEXT = "1728x2304"


def fit_portrait(path: Path):
    """等比适配并补白，不裁切或拉伸商品和规格文字。保留低分辨率图供 QC 拦截。"""
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
        if min(image.size) < 800: return
        if image.size == OUTPUT_SIZE: return
        fitted = ImageOps.contain(image, OUTPUT_SIZE, Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", OUTPUT_SIZE, "white")
        canvas.paste(fitted, ((canvas.width - fitted.width) // 2, (canvas.height - fitted.height) // 2))
        canvas.save(path, "JPEG", quality=95)
