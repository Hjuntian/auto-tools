import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "本机未安装 PySide6")
class GUISmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.application = QApplication.instance() or QApplication([])

    def test_three_pages_and_default_profile(self):
        from app.gui.main_window import MainWindow
        with tempfile.TemporaryDirectory() as tmp:
            window = MainWindow(Path(tmp))
            self.assertEqual(window.pages.count(), 3)
            self.assertEqual(len(window.profile.sourcing.target_categories), 7)
            self.assertTrue(window.workspace.demo.isChecked())
            window.close()

    def test_review_defaults_only_ready_products_selected(self):
        from app.gui.pages.review_page import ReviewPage
        from tests.helpers import product
        page = ReviewPage()
        page.populate([product(sku="ready", status="ready"), product(sku="warning", status="review"), product(sku="reject", status="rejected")])
        self.assertEqual([p.sku for p in page.selected_products()], ["ready"])
        self.assertEqual(page.products[-1].status, "ready")
        page.close()

    def test_column_mapping_and_credentials_are_separate(self):
        from app.gui.pages.settings_page import SettingsPage
        from app.gui.widgets.column_mapper_dialog import ColumnMapperDialog
        from tests.helpers import profile
        settings = SettingsPage(); settings.populate(profile(), {"llm_api_key": "secret123"})
        self.assertNotIn("secret123", settings.json_editor.toPlainText())
        self.assertEqual(settings.credentials()["llm_api_key"], "secret123")
        settings.basic_fields["pricing.target_margin_rate"][0].setValue(55)
        import json
        self.assertEqual(json.loads(settings.json_editor.toPlainText())["pricing"]["target_margin_rate"], .55)
        dialog = ColumnMapperDialog(["商品标题", "拿货价"])
        self.assertEqual(dialog.mapping()["title"], "商品标题")
        dialog.close(); settings.close()
