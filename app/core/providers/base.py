from pathlib import Path
from typing import Protocol

from app.core.models import Enrichment, ProductRecord, VisionResult


class LLMProvider(Protocol):
    cache_key: str
    def enrich(self, product: ProductRecord) -> Enrichment: ...


class VisionProvider(Protocol):
    cache_key: str
    def inspect(self, image: Path) -> VisionResult: ...


class ImageProvider(Protocol):
    cache_key: str
    is_mock: bool
    def generate(self, product: ProductRecord, role: str, source: Path | None, output: Path, prompt: str) -> Path: ...


class StorageProvider(Protocol):
    def upload(self, image: Path) -> str: ...


class TemplateMapper(Protocol):
    def export(self, products: list[ProductRecord], destination: Path) -> Path: ...
