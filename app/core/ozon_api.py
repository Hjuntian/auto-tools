from pathlib import Path

import httpx

from app.core.exporter import preflight
from app.core.profile_manager import atomic_json, digest
from app.core.providers.http_client import ProviderError


class OzonAPI:
    def __init__(self, client_id, api_key, client=None, base_url="https://api-seller.ozon.ru"):
        if not client_id or not api_key: raise ProviderError("请填写 Ozon Client ID 与 API Key")
        self.client = client or httpx.Client(timeout=60)
        self.base_url = base_url.rstrip("/")
        self.headers = {"Client-Id": client_id, "Api-Key": api_key}

    def post(self, route, payload):
        # 建品 POST 不自动重试，避免超时后重复提交；由回执记录引导人工追踪。
        try:
            response = self.client.post(self.base_url + route, headers=self.headers, json=payload)
            if response.status_code in (401, 403): raise ProviderError("Ozon 鉴权失败，请检查 Client ID、API Key 与角色权限")
            if not response.is_success: raise ProviderError(f"Ozon 请求失败 HTTP {response.status_code}，请检查类目必填属性")
            return response.json()
        except httpx.HTTPError:
            raise ProviderError("Ozon 请求超时或连接中断；如已提交建品，请先在卖家后台确认，避免重复提交") from None

    def build_payload(self, products, config):
        preflight(products)
        if not config.description_category_id or not config.type_id:
            raise ValueError("请先配置 Ozon description_category_id、type_id 与类目必填属性")
        if len(products) > 100: raise ValueError("单次最多提交 100 个 SKU，请分批导出")
        items = []
        for p in products:
            attrs = [a for a in config.attributes if a.get("id") != 8229]
            attrs.append({"id": 8229, "complex_id": 0, "values": [{"dictionary_value_id": config.type_id}]})
            roles = ["main", "dimension", "scene"] + sorted(k for k in p.public_images if k.startswith("detail_"))
            items.append({"offer_id": p.sku, "name": p.title_ru, "price": str(int(p.price_rub)), "currency_code": "RUB", "vat": "0",
                "description_category_id": config.description_category_id, "attributes": attrs,
                "weight": round(p.weight_g), "weight_unit": "g", "depth": round(p.length_cm * 10), "width": round(p.width_cm * 10),
                "height": round(p.height_cm * 10), "dimension_unit": "mm", "images": [p.public_images[r] for r in roles if r in p.public_images]})
        return {"items": items}

    def import_products(self, products, config, receipt_dir: Path):
        payload = self.build_payload(products, config)
        key = digest(payload)
        receipt = receipt_dir / (key + ".json")
        receipt_dir.mkdir(parents=True, exist_ok=True)
        try:
            with receipt.open("x", encoding="utf-8") as claim:
                import json
                json.dump({"status": "submitting", "request_hash": key, "skus": [p.sku for p in products]}, claim, ensure_ascii=False)
        except FileExistsError:
            raise ValueError("该批商品已有提交记录，请先查询回执，避免重复创建") from None
        result = self.post("/v3/product/import", payload)
        atomic_json(receipt, {"status": "submitted", "request_hash": key, "response": result})
        if not result.get("result", {}).get("task_id"):
            raise ProviderError("Ozon 未返回 task_id，请检查本机回执及卖家后台后再处理")
        return result

    def task_status(self, task_id):
        return self.post("/v1/product/import/info", {"task_id": int(task_id)})

    def test_connection(self):
        self.post("/v1/description-category/tree", {"language": "RU"})
        return "Ozon 鉴权与类目树读取成功；建品权限需在提交时校验"
