import base64
from pathlib import Path

import httpx
from PIL import Image

from app.core.profile_manager import digest
from app.core.providers.http_client import ProviderError, request_json


class OpenAICompatibleImageProvider:
    is_mock = False

    def __init__(self, config, api_key, client=None):
        if not api_key: raise ProviderError("请填写图像 API Key")
        if not (config.gen_model or config.model): raise ProviderError("请填写图像生成模型")
        self.config = config
        self.client = client or httpx.Client(timeout=180, follow_redirects=True)
        self.headers = {"Authorization": "Bearer " + api_key}
        self.cache_key = digest(config.model_dump())

    def generate(self, product, role, source: Path | None, output: Path, prompt):
        if source is None: raise ProviderError("商品原图缺失，无法保证修图主体一致性")
        encoded = "data:image/jpeg;base64," + base64.b64encode(source.read_bytes()).decode()
        model = (self.config.edit_model or self.config.gen_model or self.config.model) if role in ("main", "erase") else (self.config.gen_model or self.config.model)
        payload = {"model": model, "prompt": prompt, "image": encoded,
                   "size": self.config.output_size, "response_format": "url"}
        if self.config.provider == "volc_ark": payload["watermark"] = False
        data = request_json(self.client, "POST", self.config.base_url.rstrip("/") + "/images/generations", headers=self.headers, json=payload)
        try:
            result = data["data"][0]
            if result.get("b64_json"):
                raw = base64.b64decode(result["b64_json"], validate=True)
            else:
                # 不把模型鉴权 Header 发送给第三方图片下载地址。
                response = self.client.get(result["url"])
                response.raise_for_status()
                raw = response.content
        except (ValueError, KeyError, IndexError, httpx.HTTPError):
            raise ProviderError("图像接口未返回有效图片") from None
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(raw)
        try:
            with Image.open(output) as image: image.convert("RGB").save(output, "JPEG", quality=95)
        except OSError: raise ProviderError("图片下载或解码失败") from None
        return output

    def test_connection(self):
        request_json(self.client, "GET", self.config.base_url.rstrip("/") + "/models", headers=self.headers)
        return "图像接口鉴权成功；具体模型与图生图能力需以实际修图验证"


class VolcArkImageProvider(OpenAICompatibleImageProvider):
    """Ark /images/generations with reference-image editing."""
