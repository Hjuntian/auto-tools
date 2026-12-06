import csv
import io
import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from app.core.models import ImportConfig, ProductRecord


ALIASES = {
    "sku": ["sku", "商品id", "货号", "产品编号", "offer_id", "артикул"],
    "title": ["商品名称", "商品标题", "产品名称", "标题", "title", "name", "название"],
    "category": ["类目", "类别", "category", "категория"],
    "cost_cny": ["采购价", "拿货价", "单价", "批发价", "价格", "price", "cost"],
    "weight_g": ["包装重量", "重量", "克重", "毛重", "weight", "вес"],
    "length_cm": ["长", "长度", "length", "длина"],
    "width_cm": ["宽", "宽度", "width", "ширина"],
    "height_cm": ["高", "高度", "height", "высота"],
    "dimensions": ["包装尺寸", "尺寸", "规格尺寸", "dimensions", "size", "размеры"],
    "image_urls": ["图片", "图片链接", "主图", "images", "image", "image_urls", "фото"],
    "listed_date": ["上架日期", "上架时间", "发布时间", "listed_date", "created_at"],
    "source_url": ["商品链接", "链接", "url", "source_url"],
}


def normalize(value):
    return re.sub(r"[\s_（）()\[\]：:,.，。/-]|人民币|cny|rmb|cm|kg|mm|rub|元|克|厘米|千克", "", str(value).lower())


def match_columns(headers, overrides=None):
    result = {}
    for i, header in enumerate(headers):
        text = normalize(header or "")
        if not text:
            continue
        for field, aliases in ALIASES.items():
            if text in [normalize(a) for a in aliases + [field]]:
                result.setdefault(field, i)
                break
    for field, header in (overrides or {}).items():
        if header in headers:
            result[field] = headers.index(header)
    return result


def header_fingerprint(headers):
    return hashlib.sha256(json.dumps([str(h or "") for h in headers], ensure_ascii=False).encode()).hexdigest()


class MappingRequired(ValueError):
    def __init__(self, headers):
        self.headers = [str(h or "") for h in headers]
        super().__init__("无法识别商品标题列，请绑定表头")


def table_rows(path: Path):
    if path.suffix.lower() == ".xlsx":
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            return [(sheet.title, list(sheet.values)) for sheet in book.worksheets]
        finally:
            book.close()
    if path.suffix.lower() != ".csv":
        raise ValueError("仅支持 CSV / XLSX")
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("CSV 编码无法识别，请另存为 UTF-8")
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        return [(delimiter, list(csv.reader(io.StringIO(text), delimiter=delimiter))) for delimiter in (",", ";", "\t")]
    return [("CSV", list(csv.reader(io.StringIO(text), dialect))) ]


def numbers(value):
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(value).replace(",", ""))]


def clean_price(value, policy="max"):
    if re.match(r"^\s*[-−]", str(value)):
        return None
    values = numbers(value)
    if not values:
        return None
    return {"max": max, "min": min, "avg": lambda v: sum(v) / len(v)}[policy](values)


def clean_unit(value, kind, header=""):
    text = str(value or "").lower()
    if re.match(r"^\s*[-−]", text):
        return None
    values = numbers(text)
    if len(values) != 1 or values[0] <= 0:
        return None
    unit = text if re.search(r"[a-z千公斤毫米厘米米斤克]", text) else header.lower()
    scale = 1
    if kind == "weight":
        if re.search(r"kg|千克|公斤", unit): scale = 1000
        elif "斤" in unit: scale = 500
    else:
        if re.search(r"mm|毫米", unit): scale = .1
        elif not re.search(r"cm|厘米", unit) and re.search(r"米|(?<![a-z])m(?:$|[)）\s])", unit): scale = 100
    return values[0] * scale


def clean_dimensions(value, header=""):
    values = re.findall(r"\d+(?:\.\d+)?", str(value or ""))
    if len(values) != 3:
        return (None, None, None)
    unit = re.sub(r"[\d.×xX*\s]", "", str(value)) or header
    return tuple(clean_unit(v + unit, "length") for v in values)


def clean_images(value):
    text = str(value or "").strip()
    try:
        values = json.loads(text)
        if not isinstance(values, list): raise ValueError()
    except (ValueError, TypeError):
        values = re.split(r"[|,\n\r;\s]+", text)
    return list(dict.fromkeys("https:" + str(v) if str(v).startswith("//") else str(v) for v in values if str(v).strip()))


def clean_date(value):
    if isinstance(value, datetime): return value.date()
    if isinstance(value, date): return value
    match = re.search(r"(20\d{2})[-/年.](\d{1,2})[-/月.](\d{1,2})", str(value))
    try:
        return date(*map(int, match.groups())) if match else None
    except ValueError:
        return None


def import_products(path: str | Path, config: ImportConfig | None = None):
    config = config or ImportConfig()
    tables = table_rows(Path(path))
    def mapping_for(headers):
        return match_columns(headers, config.column_mapping | config.mapping_presets.get(header_fingerprint(headers), {}))
    candidates = [(len(mapping_for(list(row))), rows, i, list(row))
                  for _, rows in tables for i, row in enumerate(rows[:30]) if any(v is not None and v != "" for v in row)]
    if not candidates: raise ValueError("表格为空")
    _, rows, offset, headers = max(candidates, key=lambda x: (x[0], sum(v is not None and v != "" for v in x[3]), -x[2]))
    mapping = mapping_for(headers)
    if "title" not in mapping: raise MappingRequired(headers)
    records, seen = [], set()
    for n, row in enumerate(rows[offset + 1:], offset + 2):
        if not any(v is not None and v != "" for v in row): continue
        def get(field):
            idx = mapping.get(field)
            return row[idx] if idx is not None and idx < len(row) else None
        def header(field): return str(headers[mapping[field]]) if field in mapping else ""
        dims = clean_dimensions(get("dimensions"), header("dimensions"))
        sku = str(get("sku") or f"ROW-{n:05d}").strip()
        record = ProductRecord(sku=sku, title=str(get("title") or "").strip(), category=str(get("category") or "").strip(),
            cost_cny=clean_price(get("cost_cny"), config.price_range_policy), weight_g=clean_unit(get("weight_g"), "weight", header("weight_g")),
            length_cm=clean_unit(get("length_cm"), "length", header("length_cm")) or dims[0],
            width_cm=clean_unit(get("width_cm"), "length", header("width_cm")) or dims[1],
            height_cm=clean_unit(get("height_cm"), "length", header("height_cm")) or dims[2],
            listed_date=clean_date(get("listed_date")), image_urls=clean_images(get("image_urls")), source_url=str(get("source_url") or ""),
            raw={str(k): str(row[i]) for i, k in enumerate(headers) if i < len(row)})
        if sku in seen:
            record.status = "error"; record.reasons.append("duplicate_sku：同一批次货号重复")
        seen.add(sku)
        records.append(record)
    return records
