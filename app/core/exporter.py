import copy
from pathlib import Path
from urllib.parse import urlsplit

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app.core.importer import normalize
from app.core.models import ExportConfig
from app.core.profile_manager import atomic_json


EXPORT_ALIASES = {
    "sku": ["sku", "артикул", "артикул продавца", "货号", "offer_id"],
    "title_ru": ["название", "название товара", "俄语标题", "title_ru"],
    "price_rub": ["цена", "цена руб", "цена в рублях", "卢布价格", "price_rub"],
    "main": ["главное фото", "ссылка на главное фото", "主图", "main_image"],
    "additional": ["дополнительные фото", "ссылки на дополнительные фото", "附加图", "additional_images"],
    "weight_g": ["вес в упаковке г", "вес с упаковкой г", "weight_g"],
    "length_cm": ["длина упаковки см", "length_cm"],
    "width_cm": ["ширина упаковки см", "width_cm"],
    "height_cm": ["высота упаковки см", "height_cm"],
}
DEFAULT_HEADERS = ["Артикул", "Название товара", "Цена, руб.", "Ссылка на главное фото", "Ссылки на дополнительные фото", "Вес с упаковкой, г", "Длина упаковки, см", "Ширина упаковки, см", "Высота упаковки, см"]


class ExcelTemplateMapper:
    def __init__(self, config: ExportConfig | None = None):
        self.config = config or ExportConfig()

    def export(self, products, destination: Path):
        return export_products(products, destination, self.config)


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def is_public_url(value):
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username


def preflight(products):
    if not products: raise ValueError("没有可上架商品，请查看运行复盘报表")
    seen = set()
    for p in products:
        if p.status != "ready": raise ValueError(f"{p.sku} 尚未通过全部放行检查")
        if set(p.warnings) - set(p.approved_warnings): raise ValueError(f"{p.sku} 仍有未经人工确认的提示")
        if any(w.startswith(("mock_images", "ocr_unverified", "public_images_missing", "image_stage_disabled", "estimated_weight", "missing_")) for w in p.warnings):
            raise ValueError(f"{p.sku} 仍有缺失或未验证数据，不能上架")
        if p.sku in seen: raise ValueError("货号重复")
        seen.add(p.sku)
        if not p.title_ru or p.price_rub <= 0: raise ValueError("缺少俄语标题或有效定价")
        if any(not is_public_url(p.public_images.get(role, "")) for role in ("main", "dimension", "scene")):
            raise ValueError("上架必须包含主图、场景图、尺寸图的公网 HTTPS 链接")
        if any(v is None for v in p.dimensions) or p.weight_g is None: raise ValueError("缺少物理规格")


def sniff_template(book, config):
    sheets = [book[config.sheet_name]] if config.sheet_name else book.worksheets
    candidates = []
    for sheet in sheets:
        for row in sheet.iter_rows(min_row=config.header_row or 1, max_row=config.header_row or min(40, sheet.max_row)):
            mapping = {}
            headers = [str(c.value or "") for c in row]
            for column, header in enumerate(headers, 1):
                for field, aliases in EXPORT_ALIASES.items():
                    if normalize(header) and normalize(header) in [normalize(a) for a in aliases]:
                        mapping.setdefault(field, column)
            for field, wanted in config.column_mapping.items():
                if wanted in headers: mapping[field] = headers.index(wanted) + 1
                elif re_column(wanted): mapping[field] = sheet[wanted + "1"].column
            candidates.append((len(mapping), sheet, row[0].row, mapping))
    if not candidates: raise ValueError("模板没有可识别表头")
    _, sheet, header, mapping = max(candidates, key=lambda x: x[0])
    missing = {"sku", "title_ru", "price_rub", "main", "additional"} - mapping.keys()
    if missing: raise ValueError("Ozon 模板缺少已绑定列：" + ", ".join(sorted(missing)))
    start = config.data_start_row or header + 1
    if not config.data_start_row:
        while start <= sheet.max_row and any(sheet.cell(start, column).value is not None for column in mapping.values()):
            start += 1
    if start <= header: raise ValueError("模板数据起始行必须在表头之后")
    return sheet, start, mapping


def re_column(value):
    return value.isalpha() and value.isascii() and len(value) <= 3


def export_products(products, destination: Path, config: ExportConfig | None = None):
    preflight(products)
    config = config or ExportConfig()
    if config.template_path:
        book = load_workbook(config.template_path)
    else:
        book = Workbook()
        book.active.title = "Products"
        book.active.append(DEFAULT_HEADERS)
    sheet, start, mapping = sniff_template(book, config)
    for row, product in enumerate(products, start):
        values = product.model_dump()
        values["main"] = product.public_images["main"]
        roles = ["dimension", "scene"] + sorted(k for k in product.public_images if k.startswith("detail_"))
        values["additional"] = "\n".join(product.public_images[r] for r in roles if r in product.public_images)
        for field, column in mapping.items():
            cell = sheet.cell(row, column)
            if row > start: cell._style = copy.copy(sheet.cell(start, column)._style)
            cell.value = safe_cell(values.get(field))
    destination.parent.mkdir(parents=True, exist_ok=True)
    book.save(destination)
    book.close()
    return destination


def export_report(products, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    atomic_json(folder / "run_report.json", [p.model_dump(mode="json") for p in products])
    book = Workbook()
    sheet = book.active
    sheet.title = "运行复盘"
    sheet.append(["货号", "商品标题", "状态", "原因", "提示", "物流渠道", "采购价 CNY", "运费 CNY", "售价 RUB", "利润 CNY", "售价净利率", "成本回报率", "俄语标题", "本地主图", "本地尺寸图"])
    for p in products:
        sheet.append([safe_cell(v) for v in [p.sku, p.title, p.status, "；".join(p.reasons), "；".join(p.warnings), p.selected_carrier,
            p.cost_cny, p.shipping_cny, p.price_rub, p.profit_cny, p.margin, p.roi, p.title_ru, p.images.get("main", ""), p.images.get("dimension", "")]])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="173D52")
    for i in range(1, sheet.max_column + 1): sheet.column_dimensions[get_column_letter(i)].width = 22 if i != 5 else 65
    book.save(folder / "run_report.xlsx")
    book.close()
    return folder / "run_report.xlsx"


def export_demo(products, destination: Path):
    """演示预览不能冒充含公网图链的上架文件。"""
    book = Workbook()
    sheet = book.active
    sheet.title = "演示预览_不可上架"
    sheet.append(["离线演示：图片为示意，俄语标题需校对，不可直接提交 Ozon"])
    sheet.append(["货号", "标题", "俄语类目占位", "售价RUB", "主图本地路径", "尺寸图本地路径", "场景图本地路径", "待核实项"])
    for p in products:
        if not p.images: continue
        sheet.append([safe_cell(v) for v in [p.sku, p.title, p.title_ru, p.price_rub, p.images.get("main"), p.images.get("dimension"), p.images.get("scene"), "；".join(p.warnings)]])
    destination.parent.mkdir(parents=True, exist_ok=True)
    book.save(destination)
    book.close()
    return destination
