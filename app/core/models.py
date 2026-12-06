import math
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)


class Sourcing(Model):
    target_categories: list[str] = ["积木", "装饰品", "户外", "家居", "模型", "树脂品", "工艺品"]
    sort_by: str = "latest_listed"
    max_listed_days: int = Field(60, ge=0)


class Switches(Model):
    enable_llm_enrich: bool = True
    auto_estimate_missing_weight: bool = True
    enable_image_gen: bool = True
    enable_cloud_upload: bool = True
    disabled_stages: list[Literal["filter", "estimate", "pricing", "enrich", "images", "upload", "decision"]] = Field(default_factory=list)


class ImportConfig(Model):
    price_range_policy: Literal["max", "min", "avg"] = "max"
    weight_safety_factor: float = Field(1.25, ge=1)
    column_mapping: dict[str, str] = Field(default_factory=dict)
    mapping_presets: dict[str, dict[str, str]] = Field(default_factory=dict)


class Filters(Model):
    min_cost_cny: float = Field(20, ge=0)
    max_cost_cny: float = Field(200, gt=0)
    max_weight_g: float = Field(10000, gt=0)
    max_side_cm: float = Field(200, gt=0)
    max_sum_sides_cm: float | None = Field(None, gt=0)
    reject_patterns: list[str] = []
    whitelist_exceptions: list[str] = []
    warning_patterns: list[str] = []

    @model_validator(mode="after")
    def validate_rules(self):
        if self.min_cost_cny > self.max_cost_cny:
            raise ValueError("采购价下限不能高于上限")
        for pattern in self.reject_patterns + self.whitelist_exceptions + self.warning_patterns:
            if not pattern:
                raise ValueError("规则不允许空正则")
            re.compile(pattern, re.I)
        return self


class Carrier(Model):
    name: str
    min_weight_g: float = Field(1, ge=0)
    max_weight_g: float = Field(2000, gt=0)
    max_side_cm: float = Field(60, gt=0)
    max_sum_sides_cm: float = Field(150, gt=0)
    volumetric_divisor: float | None = Field(None, gt=0)
    registration_fee_cny: float = Field(0, ge=0)
    base_weight_g: float = Field(100, ge=0)
    base_fee_cny: float = Field(8, ge=0)
    step_weight_g: float = Field(100, gt=0)
    step_fee_cny: float = Field(3, ge=0)

    @model_validator(mode="after")
    def validate_range(self):
        if self.min_weight_g > self.max_weight_g:
            raise ValueError("物流重量下限不能高于上限")
        return self


class Pricing(Model):
    mode: Literal["margin_on_price", "roi_on_cost"] = "margin_on_price"
    target_margin_rate: float = Field(.5, ge=0, lt=1)
    target_roi_rate: float = Field(.6, ge=0)
    min_profit_cny: float = Field(15, ge=0)
    cny_to_rub_rate: float = Field(13, gt=0)
    fx_buffer_rate: float = Field(.03, ge=0, lt=1)
    domestic_shipping_cny: float = Field(0, ge=0)
    packaging_cost_cny: float = Field(2, ge=0)
    fragile_categories: list[str] = ["树脂品", "工艺品", "装饰品"]
    fragile_extra_packaging_cny: float = Field(4, ge=0)
    variable_rates: dict[str, float] = {"ozon_commission": .15, "payment_fee": .02, "return_loss": .05}
    rounding_mode: Literal["ceil_10", "ceil_1", "ending_9", "ending_90"] = "ceil_10"
    max_price_rub: float = Field(25000, gt=0)
    carriers: list[Carrier] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_rates(self):
        if any(not math.isfinite(v) or v < 0 or v >= 1 for v in self.variable_rates.values()):
            raise ValueError("售价变动费率必须在 [0,1) 内")
        return self


class Service(Model):
    provider: str = "openai_compatible"
    base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    model: str = ""
    edit_model: str = ""
    gen_model: str = ""
    concurrency: int = Field(3, ge=1, le=16)
    output_size: str = "1728x2304"


class StorageConfig(Model):
    provider: Literal["s3_compatible", "local"] = "s3_compatible"
    endpoint_url: str = ""
    bucket: str = ""
    public_base_url: str = ""
    prefix: str = "ozon-products"
    region: str = "auto"


class Providers(Model):
    llm: Service = Field(default_factory=Service)
    vision: Service = Field(default_factory=Service)
    image: Service = Field(default_factory=lambda: Service(provider="volc_ark"))
    storage: StorageConfig = Field(default_factory=StorageConfig)


class ExportConfig(Model):
    template_path: str = ""
    sheet_name: str = ""
    header_row: int | None = Field(None, ge=1)
    data_start_row: int | None = Field(None, ge=1)
    column_mapping: dict[str, str] = Field(default_factory=dict)
    description_category_id: int = Field(0, ge=0)
    type_id: int = Field(0, ge=0)
    attributes: list[dict] = Field(default_factory=list)


class ProfileConfig(Model):
    profile_name: str = "甲方默认策略"
    sourcing: Sourcing = Field(default_factory=Sourcing)
    pipeline_switches: Switches = Field(default_factory=Switches)
    importer: ImportConfig = Field(default_factory=ImportConfig)
    filters: Filters = Field(default_factory=Filters)
    pricing: Pricing = Field(default_factory=Pricing)
    providers: Providers = Field(default_factory=Providers)
    export: ExportConfig = Field(default_factory=ExportConfig)


class ProductRecord(Model):
    sku: str
    title: str
    category: str = ""
    cost_cny: float | None = Field(None, ge=0)
    weight_g: float | None = Field(None, gt=0)
    length_cm: float | None = Field(None, gt=0)
    width_cm: float | None = Field(None, gt=0)
    height_cm: float | None = Field(None, gt=0)
    listed_date: date | None = None
    image_urls: list[str] = Field(default_factory=list)
    source_url: str = ""
    title_ru: str = ""
    scene_prompt: str = ""
    status: Literal["pending", "rejected", "pricing_fail", "review", "ready", "error", "cancelled"] = "pending"
    warnings: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    selected_carrier: str = ""
    charge_weight_g: float = 0
    shipping_cny: float = 0
    fixed_cost_cny: float = 0
    price_rub: float = 0
    profit_cny: float = 0
    margin: float = 0
    roi: float = 0
    images: dict[str, str] = Field(default_factory=dict)
    public_images: dict[str, str] = Field(default_factory=dict)
    approved_warnings: list[str] = Field(default_factory=list)
    review_note: str = ""
    raw: dict = Field(default_factory=dict)

    @property
    def dimensions(self):
        return (self.length_cm, self.width_cm, self.height_cm)

    def warn(self, reason: str):
        if reason not in self.warnings:
            self.warnings.append(reason)


class Enrichment(Model):
    compliance_risk: Literal["safe", "warning", "reject"]
    compliance_reason: str
    title_ru: str = Field(min_length=1, max_length=200)
    scene_prompt: str = Field(min_length=1)
    estimated_weight_g: float | None = Field(None, gt=0)


class TextBlock(Model):
    bbox: tuple[int, int, int, int]
    action: Literal["drop", "translate"]
    source: str = ""
    translated: str = ""


class VisionResult(Model):
    role: Literal["clean_subject", "dimension_chart", "feature_infographic", "junk_banner"]
    blocks: list[TextBlock] = Field(default_factory=list)


class StageResult(Model):
    sku: str
    stage: str
    status: str
    message: str = ""
