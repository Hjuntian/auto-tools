import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook, load_workbook

from app.core.exporter import export_demo, export_products, export_report, preflight, safe_cell
from app.core.models import ExportConfig
from tests.helpers import product


def ready_product():
    p = product(status="ready", title_ru="Контейнер для хранения", price_rub=3200)
    p.public_images = {r: "https://cdn.example.com/" + r + ".jpg" for r in ("main", "scene", "dimension")}
    return p


class ExportTests(unittest.TestCase):
    def test_multiline_template_preserved_and_dimensions_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            template, output = Path(tmp) / "template.xlsx", Path(tmp) / "output.xlsx"
            book = Workbook(); book.active.title = "说明"; book.active.append(["模板说明"])
            sheet = book.create_sheet("Товары"); sheet.append(["俄语模板示例"]); sheet.append([])
            sheet.append(["Артикул продавца", "Название товара", "Цена, руб.", "Ссылка на главное фото", "Ссылки на дополнительные фото", "未绑定说明"])
            sheet.append([None, None, None, None, None, "保留的字段"])
            book.save(template); book.close()
            export_products([ready_product()], output, ExportConfig(template_path=str(template)))
            book = load_workbook(output); sheet = book["Товары"]
            self.assertEqual(sheet.cell(4, 2).value, "Контейнер для хранения")
            self.assertEqual(sheet.cell(4, 6).value, "保留的字段")
            self.assertEqual(sheet.cell(4, 5).value.splitlines()[0], "https://cdn.example.com/dimension.jpg")
            self.assertEqual(book["说明"]["A1"].value, "模板说明"); book.close()

    def test_local_images_never_pass_as_public(self):
        p = ready_product(); p.public_images["dimension"] = "/tmp/dimension.jpg"
        with self.assertRaises(ValueError): preflight([p])
        p = ready_product(); p.status = "review"
        with self.assertRaises(ValueError): preflight([p])
        with self.assertRaises(ValueError): preflight([])

    def test_missing_template_columns_blocks_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.xlsx"
            book = Workbook(); book.active.append(["Артикул", "Название товара"]); book.save(path); book.close()
            with self.assertRaises(ValueError): export_products([ready_product()], Path(tmp) / "out.xlsx", ExportConfig(template_path=str(path)))

    def test_reports_include_every_status_and_no_formulas(self):
        with tempfile.TemporaryDirectory() as tmp:
            products = [product(sku=str(i), title="=HYPERLINK(1)", status=s) for i, s in enumerate(["ready", "review", "rejected", "pricing_fail", "error", "cancelled"])]
            output = export_report(products, Path(tmp))
            book = load_workbook(output); sheet = book.active
            self.assertEqual(sheet.max_row, 7)
            self.assertEqual(sheet["B2"].data_type, "s")
            self.assertTrue(sheet["B2"].value.startswith("'=")); book.close()
            self.assertEqual(safe_cell("+SUM(1)"), "'+SUM(1)")
