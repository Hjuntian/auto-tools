import hashlib
import json
import re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from urllib.parse import urlsplit

import httpx
from PIL import Image

from app.core.dimension_composer import compose_dimensions
from app.core.image_layout import fit_portrait
from app.core.image_qc import inspect_image, inspect_suite
from app.core.image_text_localizer import render_translations, validate_blocks
from app.core.models import VisionResult
from app.core.profile_manager import atomic_json, digest


class Cancelled(RuntimeError):
    pass


class ImageEngine:
    def __init__(self, provider, cache_dir: Path, vision=None, cancel: Event | None = None, concurrency=1):
        self.provider, self.cache_dir, self.vision = provider, cache_dir, vision
        self.cancel = cancel or Event()
        self.concurrency = concurrency

    def check_cancel(self):
        if self.cancel.is_set(): raise Cancelled("已取消")

    def download(self, url, output: Path):
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("原图必须为 HTTP(S) 图片链接")
        with httpx.Client(timeout=45, follow_redirects=True) as client:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                chunks, length = [], 0
                for chunk in response.iter_bytes():
                    self.check_cancel()
                    length += len(chunk)
                    if length > 25 * 1024 * 1024: raise ValueError("原图超过25MB限制")
                    chunks.append(chunk)
                output.write_bytes(b"".join(chunks))
        with Image.open(output) as image:
            image.load(); image.convert("RGB").save(output, "JPEG", quality=95)
        fit_portrait(output)
        return output

    def scan(self, path):
        key = digest({"image": hashlib.sha256(path.read_bytes()).hexdigest(), "vision": self.vision.cache_key, "version": 1})
        cache = self.cache_dir / "vision" / (key + ".json")
        if cache.exists():
            try: return VisionResult.model_validate(json.loads(cache.read_text(encoding="utf-8")))
            except (ValueError, OSError): pass
        result = self.vision.inspect(path)
        with Image.open(path) as image: validate_blocks(result, image.size)
        atomic_json(cache, result.model_dump())
        return result

    def run(self, product):
        self.check_cancel()
        key = digest({"product": {k: getattr(product, k) for k in ("title", "image_urls", "scene_prompt", "length_cm", "width_cm", "height_cm", "weight_g")},
                      "image_provider": self.provider.cache_key, "vision": getattr(self.vision, "cache_key", None), "version": 4})
        folder = self.cache_dir / key
        folder.mkdir(parents=True, exist_ok=True)
        manifest = folder / "complete.json"
        if manifest.exists():
            try:
                images = json.loads(manifest.read_text(encoding="utf-8"))
                if not inspect_suite(images):
                    product.images = images
                    if self.provider.is_mock: product.warn("mock_images：演示图，不是真实商品图片")
                    if not self.vision: product.warn("ocr_unverified：未配置视觉模型，中文残留未经检测")
                    return images
            except (OSError, ValueError): pass
        sources = []
        if not self.provider.is_mock:
            for index, url in enumerate(product.image_urls[:5]):
                self.check_cancel()
                local = folder / f"source_{index}.jpg"
                if not local.exists(): self.download(url, local)
                result = self.scan(local) if self.vision else None
                if result and result.role == "junk_banner": continue
                sources.append((local, result))
            if not sources: raise ValueError("没有可用商品原图")
        if self.provider.is_mock: product.warn("mock_images：演示图，不是真实商品图片")
        if not self.vision: product.warn("ocr_unverified：未配置视觉模型，中文残留未经检测")
        source = next((p for p, r in sources if r and r.role == "clean_subject"), sources[0][0] if sources else None)
        images = {}
        jobs = []
        for role in ("main", "scene"):
            prompt = ("Preserve the exact product shape, color and accessories. Remove all text and watermarks. Pure white background, entire object visible, centered, no text, no letters."
                      if role == "main" else product.scene_prompt or "Preserve exact product in a realistic neutral setting, natural light. No text or letters.")
            output = folder / f"{role}.jpg"
            prompt += " Portrait composition, aspect ratio 3:4, entire product visible, no cropping."
            jobs.append((product, role, source, output, prompt))
            images[role] = str(output)
        with ThreadPoolExecutor(max_workers=self.concurrency) as executor:
            futures = [executor.submit(self.generate_checked, *job) for job in jobs]
            for future in futures: future.result()
        dimension_source = next(((p, r) for p, r in sources if r and r.role == "dimension_chart"), None)
        if dimension_source:
            original, result = dimension_source
            self.localize(product, original, result, folder / "dimension.jpg")
        else:
            compose_dimensions(product, Path(images["main"]), folder / "dimension.jpg")
        images["dimension"] = str(folder / "dimension.jpg")
        for index, (original, result) in enumerate(sources):
            if not result or result.role != "feature_infographic": continue
            out = folder / f"detail_{index}.jpg"
            self.localize(product, original, result, out)
            images[f"detail_{index}"] = str(out)
        self.check_cancel()
        errors = inspect_suite(images)
        if errors: raise ValueError("套件质检失败：" + ", ".join(errors))
        atomic_json(manifest, images)
        product.images = images
        return images

    def localize(self, product, original, result, output):
        with Image.open(original) as image: original_size = image.size
        if result.blocks:
            clean = output.with_stem(output.stem + "_clean")
            prompt = "Remove ONLY all text and watermarks. Preserve original product, rulers, arrows, positions and layout exactly. Do not generate any text or digits."
            self.generate_checked(product, "erase", original, clean, prompt)
        else: clean = original
        render_translations(clean, result, output, original_size)
        if self.vision:
            checked = self.vision.inspect(output)
            if any(re.search(r"[\u3400-\u9fff]", block.source) for block in checked.blocks):
                raise ValueError("译制图中文残留，需重修")

    def generate_checked(self, product, role, source, output, prompt):
        record = output.with_suffix(".qc.json")
        if output.exists() and record.exists():
            try:
                if json.loads(record.read_text(encoding="utf-8")).get("sha256") == hashlib.sha256(output.read_bytes()).hexdigest():
                    return
            except (OSError, ValueError): pass
        for attempt in range(2):
            self.check_cancel()
            self.provider.generate(product, role, source, output, prompt)
            self.check_cancel()
            try: fit_portrait(output)
            except OSError: pass  # 交给 QC 处理损坏文件并按既定次数重试。
            errors = inspect_image(output, role)
            if not errors and self.vision and role in ("main", "scene"):
                result = self.vision.inspect(output)
                if result.blocks: errors.append("generated_text_residue")
            if not errors:
                atomic_json(record, {"sha256": hashlib.sha256(output.read_bytes()).hexdigest()})
                return
        raise ValueError(f"{role} 图片质检重试后失败：" + ", ".join(errors))
