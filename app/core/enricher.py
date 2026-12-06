import json
import re
from pathlib import Path

from app.core.models import Enrichment
from app.core.profile_manager import atomic_json, digest


class Enricher:
    def __init__(self, provider, cache_dir: Path):
        self.provider, self.cache_dir = provider, cache_dir

    def enrich(self, product):
        fields = {k: getattr(product, k) for k in ("title", "category", "weight_g", "length_cm", "width_cm", "height_cm")}
        key = digest({"version": 2, "provider": self.provider.cache_key, "product": fields})
        path = self.cache_dir / (key + ".json")
        result = None
        if path.exists():
            try: result = Enrichment.model_validate(json.loads(path.read_text(encoding="utf-8")))
            except (ValueError, OSError): pass
        if result is None:
            result = self.provider.enrich(product)
            atomic_json(path, result.model_dump())
        if re.search(r"[\u3400-\u9fff]", result.title_ru) or not re.search(r"[А-Яа-яЁё]", result.title_ru):
            raise ValueError("模型俄语标题不符合语言要求")
        product.title_ru, product.scene_prompt = result.title_ru, result.scene_prompt
        if result.compliance_risk == "reject":
            product.status = "rejected"; product.reasons.append(result.compliance_reason)
        elif result.compliance_risk == "warning": product.warn(result.compliance_reason)
        return result
