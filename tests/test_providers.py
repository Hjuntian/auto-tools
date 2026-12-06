import base64
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image

from app.core.models import Service, StorageConfig
from app.core.ozon_api import OzonAPI
from app.core.providers.http_client import ProviderError
from app.core.providers.image_volc_ark import VolcArkImageProvider
from app.core.providers.llm_openai_compat import OpenAICompatibleLLM
from app.core.providers.storage_s3 import S3CompatibleStorage
from tests.helpers import product
from tests.test_template_sniffer_export import ready_product


class ProviderTests(unittest.TestCase):
    def test_openai_structured_result(self):
        def handler(request):
            self.assertEqual(request.headers["Authorization"], "Bearer secret")
            data = json.loads(request.content)
            self.assertEqual(data["model"], "text-model")
            content = {"compliance_risk": "safe", "compliance_reason": "", "title_ru": "Контейнер", "scene_prompt": "no text"}
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        provider = OpenAICompatibleLLM(Service(model="text-model"), "secret", client)
        self.assertEqual(provider.enrich(product()).title_ru, "Контейнер")

    def test_invalid_key_and_invalid_json_diagnostics(self):
        for status, data in [(401, {}), (200, {"choices": []})]:
            client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status, json=data)))
            with self.assertRaises(ProviderError): OpenAICompatibleLLM(Service(model="a"), "secret", client).enrich(product())

    def test_image_reference_and_no_auth_leak(self):
        buffer = BytesIO(); Image.new("RGB", (1024, 1024), "white").save(buffer, "JPEG")
        def handler(request):
            if request.url.host == "cdn.example.com":
                self.assertNotIn("authorization", request.headers)
                return httpx.Response(200, content=buffer.getvalue())
            payload = json.loads(request.content)
            self.assertTrue(payload["image"].startswith("data:image/jpeg;base64,"))
            self.assertFalse(payload["watermark"])
            return httpx.Response(200, json={"data": [{"url": "https://cdn.example.com/generated.jpg"}]})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "src.jpg"; path.write_bytes(buffer.getvalue())
            config = Service(provider="volc_ark", gen_model="seedream")
            provider = VolcArkImageProvider(config, "secret", httpx.Client(transport=httpx.MockTransport(handler)))
            provider.generate(product(), "main", path, Path(tmp) / "output.jpg", "no text")
            self.assertTrue((Path(tmp) / "output.jpg").exists())

    def test_s3_uses_content_hash_and_checks_public_access(self):
        class FakeS3:
            def upload_file(self, path, bucket, key, ExtraArgs): self.key = key
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image.jpg"; path.write_bytes(b"abc")
            s3 = FakeS3()
            http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, headers={"content-type": "image/jpeg"}, content=b"abc")))
            config = StorageConfig(endpoint_url="https://s3.example.com", bucket="bucket", public_base_url="https://cdn.example.com")
            storage = S3CompatibleStorage(config, {"access_key": "id", "secret_key": "secret"}, s3, http)
            first = storage.upload(path); self.assertEqual(storage.upload(path), first)
            self.assertIn("ba7816bf", first)

    def test_s3_private_objects_do_not_pass(self):
        class FakeS3:
            def upload_file(self, *args, **kwargs): pass
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image.jpg"; path.write_bytes(b"abc")
            config = StorageConfig(endpoint_url="https://s3.example.com", bucket="bucket", public_base_url="https://cdn.example.com")
            http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
            storage = S3CompatibleStorage(config, {"access_key": "id", "secret_key": "secret"}, FakeS3(), http)
            with self.assertRaises(ProviderError): storage.upload(path)

    def test_ozon_payload_and_receipt_prevents_resubmission(self):
        from app.core.models import ExportConfig
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"result": {"task_id": 123}})
        api = OzonAPI("client", "secret", httpx.Client(transport=httpx.MockTransport(handler)))
        config = ExportConfig(description_category_id=11, type_id=22)
        payload = api.build_payload([ready_product()], config)
        self.assertEqual(payload["items"][0]["depth"], 200)
        self.assertEqual(payload["items"][0]["attributes"][-1]["values"][0]["dictionary_value_id"], 22)
        with tempfile.TemporaryDirectory() as tmp:
            result = api.import_products([ready_product()], config, Path(tmp))
            self.assertEqual(result["result"]["task_id"], 123)
            with self.assertRaises(ValueError): api.import_products([ready_product()], config, Path(tmp))
            self.assertEqual(len(requests), 1)
