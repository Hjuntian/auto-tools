from pathlib import Path
from threading import Event
from dataclasses import replace

from app.core.enricher import Enricher
from app.core.exporter import ExcelTemplateMapper, export_demo, export_report
from app.core.filter_engine import filter_product
from app.core.image_engine import Cancelled, ImageEngine
from app.core.importer import import_products
from app.core.models import StageResult
from app.core.pricing_engine import price_product
from app.core.providers.image_mock import MockImageProvider
from app.core.providers.image_volc_ark import OpenAICompatibleImageProvider, VolcArkImageProvider
from app.core.providers.llm_openai_compat import OpenAICompatibleLLM, RuleOnlyFallback
from app.core.providers.storage_s3 import LocalOnlyStorage, S3CompatibleStorage
from app.core.stages import Stage, StageGraph


class Pipeline:
    def __init__(self, profile, root: Path, credentials=None, demo=False, on_progress=None, cancel=None,
                 llm=None, image=None, storage=None, vision=None, stages=None, mapper=None):
        self.profile, self.root, self.credentials, self.demo = profile.model_copy(deep=True), Path(root), credentials or {}, demo
        self.on_progress = on_progress or (lambda event: None)
        self.cancel = cancel or Event()
        self._llm, self._image, self._storage, self._vision = llm, image, storage, vision
        self.products = []
        self.mapper = mapper or ExcelTemplateMapper(self.profile.export)
        self.graph = StageGraph(self.default_stages() if stages is None else stages)

    def default_stages(self):
        stages = [Stage("filter", self.stage_filter, label="2 规则过滤"),
                Stage("estimate", self.stage_estimate, ("filter",), label="2.5 缺重兜底"),
                Stage("pricing", self.stage_pricing, ("estimate",), label="3 物流比价与定价"),
                Stage("enrich", self.stage_enrich, ("pricing",), label="4 本地化与合规复检"),
                Stage("images", self.stage_images, ("enrich",), label="5 修图与尺寸图质检"),
                Stage("upload", self.stage_upload, ("images",), label="6 图床上传"),
                Stage("decision", self.stage_decision, ("upload",), label="7 放行决策")]
        return [replace(stage, enabled=stage.name not in self.profile.pipeline_switches.disabled_stages) for stage in stages]

    def insert_stage(self, stage: Stage, before="decision"):
        self.graph = self.graph.insert(stage, before)

    def service(self, context, name):
        services = context["services"]
        if name not in services:
            services[name] = {"text": self.text_provider, "images": self.image_provider, "storage": self.storage_provider}[name]()
        return services[name]

    def stage_filter(self, product, context):
        filter_product(product, self.profile, allow_missing_weight=self.profile.pipeline_switches.auto_estimate_missing_weight)

    def stage_estimate(self, product, context):
        if product.weight_g is not None or not self.profile.pipeline_switches.auto_estimate_missing_weight: return
        result = self.service(context, "text").enrich(product)
        context["early"] = result
        if result.estimated_weight_g:
            product.weight_g = result.estimated_weight_g * self.profile.importer.weight_safety_factor
            product.warn("estimated_weight：AI 估重仅供核算，需实测")
            if product.weight_g > self.profile.filters.max_weight_g:
                product.status = "rejected"; product.reasons.append("estimated_weight_exceeded")

    def stage_pricing(self, product, context):
        price_product(product, self.profile.pricing)

    def stage_enrich(self, product, context):
        if context["early"] is None: self.service(context, "text").enrich(product)

    def stage_images(self, product, context):
        images = self.service(context, "images")
        if images: images.run(product)
        else: product.warn("image_stage_disabled：图片阶段已关闭")

    def stage_upload(self, product, context):
        storage = self.service(context, "storage")
        for role, local in product.images.items():
            self.check_cancel()
            url = storage.upload(Path(local))
            if url: product.public_images[role] = url

    def stage_decision(self, product, context):
        if not all(product.public_images.get(role, "").startswith("https://") for role in ("main", "dimension", "scene")):
            product.warn("public_images_missing：缺少上架所需公网图片链接")
        product.status = "review" if product.warnings else "ready"

    def event(self, product, stage, message=""):
        self.on_progress(StageResult(sku=product.sku, stage=stage, status=product.status, message=message))

    def check_cancel(self):
        if self.cancel.is_set(): raise Cancelled("已取消")

    def text_provider(self):
        p, c = self.profile, self.credentials
        llm = self._llm
        if llm is None:
            llm = (OpenAICompatibleLLM(p.providers.llm, c.get("llm_api_key", ""))
                   if not self.demo and p.pipeline_switches.enable_llm_enrich and c.get("llm_api_key") else RuleOnlyFallback())
        return Enricher(llm, self.root / "cache/text")

    def image_provider(self):
        p, c = self.profile, self.credentials
        image = self._image
        if image is None and p.pipeline_switches.enable_image_gen:
            if self.demo: image = MockImageProvider()
            else:
                cls = VolcArkImageProvider if p.providers.image.provider == "volc_ark" else OpenAICompatibleImageProvider
                image = cls(p.providers.image, c.get("image_api_key", ""))
        vision = self._vision
        if vision is None and not self.demo and p.providers.vision.model and c.get("vision_api_key"):
            vision = OpenAICompatibleLLM(p.providers.vision, c["vision_api_key"])
        return ImageEngine(image, self.root / "cache/images", vision, self.cancel, p.providers.image.concurrency) if image else None

    def storage_provider(self):
        return self._storage or (S3CompatibleStorage(self.profile.providers.storage, self.credentials)
            if not self.demo and self.profile.pipeline_switches.enable_cloud_upload else LocalOnlyStorage())

    def providers(self):
        return self.text_provider(), self.image_provider(), self.storage_provider()

    def run(self, source: str | Path, output: Path, mode="standard"):
        self.products = import_products(source, self.profile.importer)
        services = {}
        for product in self.products:
            if self.cancel.is_set():
                product.status = "cancelled"; continue
            if product.status == "error": continue
            try:
                self.event(product, "1 导入清洗")
                self.graph.run(product, {"services": services, "early": None}, self.check_cancel,
                    lambda stage, p: self.event(p, stage.label or stage.name, "；".join(p.warnings) if stage.name == "decision" else ""))
                self.check_cancel()
                if product.status == "pending":
                    product.status = "review"; product.warn("pipeline_incomplete：流水线未完成放行")
                if product.status == "ready": preflight_guard(product)
            except Cancelled:
                product.status = "cancelled"
            except Exception as exc:
                product.status = "error"
                message = str(exc)
                for value in self.credentials.values():
                    if value and isinstance(value, str): message = message.replace(value, "***")
                product.reasons.append(message[:500])
                self.event(product, "异常", message[:200])
        export_report(self.products, output)
        if not self.cancel.is_set():
            if self.demo: export_demo(self.products, output / "demo_preview.xlsx")
            elif mode != "standard":
                ready = [p for p in self.products if p.status == "ready"]
                if ready: self.mapper.export(ready, output / "ozon_products.xlsx")
        return self.products


def preflight_guard(product):
    """插件停用或改写阶段后，仍必须满足最终交付契约。"""
    from app.core.exporter import preflight
    try: preflight([product])
    except ValueError as exc:
        product.warn(str(exc)); product.status = "review"
