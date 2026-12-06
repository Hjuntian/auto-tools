import json
import re
from collections import deque
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
    QListWidget, QMainWindow, QMessageBox, QPushButton, QStackedWidget, QStyle, QSystemTrayIcon,
    QToolBar, QVBoxLayout, QWidget)

from app.core.exporter import export_products, export_report, preflight, sniff_template
from app.core.folder_watcher import FolderWatcher
from app.core.models import ProfileConfig
from app.core.ozon_api import OzonAPI
from app.core.pipeline import Pipeline
from app.core.profile_manager import export_profile, load_credentials, load_profile, save_credentials
from app.core.providers.image_volc_ark import OpenAICompatibleImageProvider
from app.core.providers.llm_openai_compat import OpenAICompatibleLLM
from app.core.providers.storage_s3 import S3CompatibleStorage
from app.gui.pages.review_page import ReviewPage
from app.gui.pages.settings_page import SettingsPage
from app.gui.pages.workspace_page import WorkspacePage
from app.gui.widgets.column_mapper_dialog import ColumnMapperDialog
from app.gui.worker import Worker


class MainWindow(QMainWindow):
    watch_file = Signal(str)
    watch_error = Signal(str)

    def __init__(self, root: Path):
        super().__init__()
        self.root = root
        self.setWindowTitle("OzonHelper · 选品工作台")
        self.resize(1360, 880)
        self.setMinimumSize(1060, 700)
        self.setAcceptDrops(True)
        self.profile = load_profile(root / "current.ozonprofile" if (root / "current.ozonprofile").exists() else None)
        self.credentials = load_credentials(root)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.workers = set()
        self.queue = deque()
        self.active = None
        self.watcher = None
        self.products = []
        self.current_output = root / "outputs"
        self.closing = False
        toolbar = QToolBar("策略管理")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        toolbar.addWidget(QLabel("  当前策略  "))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(390)
        self.profile_combo.addItem(self.profile.profile_name, None)
        self.profile_combo.addItem("恢复出厂默认策略", "default")
        self.profile_combo.activated.connect(self.switch_profile)
        toolbar.addWidget(self.profile_combo)
        for label, callback in [("导入策略包", self.import_profile), ("导出策略包", self.export_profile), ("打开数据目录", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(root))))]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            toolbar.addWidget(button)
        central = QWidget()
        self.setCentralWidget(central)
        row = QHBoxLayout(central)
        navigation = QListWidget()
        navigation.addItems(["工作台", "终审与导出", "策略与设置"])
        navigation.setFixedWidth(155)
        self.navigation = navigation
        row.addWidget(navigation)
        self.pages = QStackedWidget()
        self.workspace = WorkspacePage(root / "outputs")
        self.review = ReviewPage()
        self.settings = SettingsPage()
        for page in (self.workspace, self.review, self.settings): self.pages.addWidget(page)
        row.addWidget(self.pages, 1)
        navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        navigation.setCurrentRow(0)
        self.settings.populate(self.profile, self.credentials)
        self.refresh_profiles()
        self.workspace.run_requested.connect(self.enqueue)
        self.workspace.cancel_requested.connect(self.cancel)
        self.workspace.watch_requested.connect(self.toggle_watch)
        self.workspace.profile_dropped.connect(self.import_profile_path)
        self.review.export_requested.connect(self.export_selected)
        self.review.push_requested.connect(self.push_selected)
        self.review.refresh_requested.connect(self.regenerate)
        self.review.approve_requested.connect(self.approve)
        self.review.query_requested.connect(self.query_receipt)
        self.settings.save_requested.connect(self.save_settings)
        self.settings.test_requested.connect(self.test_connection)
        self.settings.template_requested.connect(self.choose_template)
        self.watch_file.connect(self.enqueue_watched)
        self.watch_error.connect(self.workspace.log.append)
        icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("OzonHelper")
        self.tray.activated.connect(lambda reason: self.showNormal())
        if QSystemTrayIcon.isSystemTrayAvailable(): self.tray.show()
        self.statusBar().showMessage("已就绪 · 默认离线演示，可在工作台关闭演示并配置云服务")
        self.setStyleSheet("""
            QMainWindow, QWidget { font-size: 13px; }
            QMainWindow { background: #f4f6f9; }
            QLabel#pageTitle { font-size: 26px; font-weight: 650; color: #173d52; padding: 10px 0; }
            QPushButton { padding: 7px 12px; border: 1px solid #cbd5df; border-radius: 5px; background: #fff; color: #173d52; }
            QPushButton:hover { background: #e5edf6; }
            QPushButton#primary { background: #2155d9; color: white; border: 0; }
            QPushButton:disabled { color: #8794a2; background: #edf0f4; }
            QLineEdit, QTextEdit, QListWidget, QTableWidget { background: white; border: 1px solid #d8dfe7; border-radius: 5px; padding: 5px; }
            QComboBox { padding: 5px; min-height: 22px; }
            QToolBar { spacing: 8px; padding: 8px; background: #fff; }
            QGroupBox { margin-top: 12px; padding-top: 18px; }
            QHeaderView::section { background: #e8edf4; color: #173d52; padding: 7px; border: 0; }
            QTextEdit#jsonEditor { font-family: Menlo, Consolas, monospace; }
        """)

    def error(self, message):
        for value in self.credentials.values():
            if value: message = message.replace(value, "***")
        QMessageBox.warning(self, "OzonHelper", message[:1500])

    def submit(self, function, done, failed=None):
        worker = Worker(function)
        self.workers.add(worker)
        def success(value):
            self.workers.discard(worker); done(value)
        def error(message):
            self.workers.discard(worker); (failed or self.error)(message)
        worker.signals.done.connect(success)
        worker.signals.error.connect(error)
        self.pool.start(worker)
        return worker

    def set_profile(self, profile):
        if self.active or self.watcher:
            raise ValueError("请先停止监听并等待当前任务结束，再切换策略")
        self.profile = profile
        export_profile(profile, self.root / "current.ozonprofile")
        self.refresh_profiles()
        self.settings.populate(profile, self.credentials)

    def refresh_profiles(self):
        self.profile_combo.clear()
        self.profile_combo.addItem(self.profile.profile_name, None)
        for path in sorted((self.root / "profiles").glob("*.ozonprofile")):
            try: self.profile_combo.addItem(load_profile(path).profile_name, str(path))
            except (OSError, ValueError): continue
        self.profile_combo.addItem("恢复出厂默认策略", "default")

    def switch_profile(self, index):
        value = self.profile_combo.itemData(index)
        if value:
            try: self.set_profile(load_profile(None if value == "default" else value))
            except Exception as exc: self.error(str(exc)); self.profile_combo.setCurrentIndex(0)

    def import_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入策略包", "", "策略包 (*.ozonprofile *.json)")
        if path: self.import_profile_path(path)

    def import_profile_path(self, path):
        try:
            profile = load_profile(path)
            self.set_profile(profile)
            (self.root / "profiles").mkdir(exist_ok=True)
            from app.core.profile_manager import digest
            export_profile(profile, self.root / "profiles" / (digest(profile.model_dump())[:16] + ".ozonprofile"))
            self.refresh_profiles()
            self.statusBar().showMessage("策略包已校验并生效")
        except Exception as exc: self.error(str(exc))

    def export_profile(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出脱敏策略包", "custom.ozonprofile", "策略包 (*.ozonprofile)")
        if path:
            try: export_profile(self.profile, path)
            except Exception as exc: self.error(str(exc))

    def save_settings(self):
        try:
            if self.active or self.watcher: raise ValueError("请先结束任务并停止监听，再保存设置")
            config = ProfileConfig.model_validate(json.loads(self.settings.json_editor.toPlainText()))
            credentials = self.settings.credentials()
            self.set_profile(config)
            self.credentials = credentials
            save_credentials(self.root, credentials)
            self.settings.populate(config, credentials)
            self.statusBar().showMessage("策略与本机密钥已分别保存")
        except Exception as exc: self.error(str(exc))

    def choose_template(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择 Ozon 类目模板", "", "Excel (*.xlsx)")
        if not path: return
        try:
            profile = ProfileConfig.model_validate(json.loads(self.settings.json_editor.toPlainText()))
            profile.export.template_path = path
            from openpyxl import load_workbook
            book = load_workbook(path)
            try: sheet, start, mapping = sniff_template(book, profile.export)
            finally: book.close()
            profile.export.sheet_name, profile.export.data_start_row = sheet.title, start
            self.settings.json_editor.setPlainText(json.dumps(profile.model_dump(mode="json"), ensure_ascii=False, indent=2))
            self.settings.diagnostic.setText(f"模板已识别：{sheet.title}，数据起始行 {start}。请确认后保存设置。")
        except Exception as exc: self.error(str(exc))

    def enqueue(self, paths):
        if not paths: self.error("请先选择 CSV / XLSX 货源表"); return
        for path in paths: self.queue.append((Path(path), False))
        self.start_next()

    def enqueue_watched(self, path):
        if not self.watcher: return
        self.queue.append((Path(path), True))
        self.start_next()

    def start_next(self):
        if self.active or not self.queue or self.closing: return
        source, watched = self.queue.popleft()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        output_root = Path(self.workspace.output.text()).expanduser()
        if not str(output_root).strip(): self.error("请选择输出目录"); return
        output = output_root / (source.stem + "-" + stamp)
        profile, credentials = self.profile.model_copy(deep=True), dict(self.credentials)
        demo, mode = self.workspace.demo.isChecked(), "watch" if watched else self.workspace.mode.currentData()
        self.workspace.busy(True)
        self.active = {"source": source, "watched": watched, "output": output, "demo": demo}
        self.workspace.log.append(f"开始：{source.name} · {'离线演示' if demo else '云服务'}")
        worker = Worker(lambda w: Pipeline(profile, self.root, credentials, demo=demo,
            on_progress=w.signals.progress.emit, cancel=w.cancel).run(source, output, mode))
        self.active["worker"] = worker
        self.workers.add(worker)
        worker.signals.progress.connect(lambda e: self.workspace.log.append(f"{e.sku} · {e.stage} · {e.message}"))
        worker.signals.done.connect(self.pipeline_done)
        worker.signals.error.connect(self.pipeline_error)
        worker.signals.mapping_required.connect(self.mapping_required)
        self.pool.start(worker)

    def finish_active(self, success):
        job = self.active
        if not job: return
        self.workers.discard(job["worker"])
        if job["watched"] and self.watcher:
            try: self.watcher.acknowledge(job["source"], success)
            except OSError: self.workspace.log.append("输出已保存，源表归档失败；请检查文件占用与权限。")
        self.active = None
        self.workspace.busy(False)
        if self.closing: self.close()
        else: self.start_next()

    def pipeline_done(self, products):
        self.products = products
        self.current_output = self.active["output"]
        self.review.populate(products)
        cancelled = self.active["worker"].cancel.is_set()
        self.workspace.log.append(f"{'已取消' if cancelled else '已完成'}：{len(products)} 项；报告目录：{self.current_output}")
        if not self.active["watched"]: self.navigation.setCurrentRow(1)
        if self.tray.isVisible(): self.tray.showMessage("OzonHelper", "处理报告已生成", QSystemTrayIcon.MessageIcon.Information)
        success = not cancelled and not any(p.status == "error" for p in products)
        self.finish_active(success)

    def pipeline_error(self, message):
        self.workspace.log.append("任务失败：" + message)
        self.finish_active(False)
        self.error(message)

    def mapping_required(self, error):
        source, watched = self.active["source"], self.active["watched"]
        dialog = ColumnMapperDialog(error.headers, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self.workers.discard(self.active["worker"])
        self.active = None
        self.workspace.busy(False)
        if accepted and "title" in dialog.mapping():
            from app.core.importer import header_fingerprint
            self.profile.importer.mapping_presets[header_fingerprint(error.headers)] = dialog.mapping()
            export_profile(self.profile, self.root / "current.ozonprofile")
            self.settings.populate(self.profile, self.credentials)
            self.queue.appendleft((source, watched))
        elif watched and self.watcher: self.watcher.acknowledge(source, False)
        self.start_next()

    def cancel(self):
        if self.watcher:
            for path, watched in self.queue:
                if watched: self.watcher.acknowledge(path, False)
        self.queue.clear()
        if self.active: self.active["worker"].cancel.set()
        self.workspace.log.append("正在取消；已发出的云请求将在返回或超时后停止。")

    def toggle_watch(self, enabled):
        if not enabled:
            if self.watcher: self.watcher.stop(); self.watcher = None
            self.queue = deque((p, w) for p, w in self.queue if not w)
            return
        try:
            folder = Path(self.workspace.watch_path.text()).expanduser().resolve()
            output = Path(self.workspace.output.text()).expanduser().resolve()
            if not self.workspace.watch_path.text().strip(): raise ValueError("请选择监听目录")
            if folder == output or folder in output.parents or output in folder.parents:
                raise ValueError("监听目录与输出目录不能重合或互相包含")
            self.watcher = FolderWatcher(folder, lambda p: self.watch_file.emit(str(p)), on_error=self.watch_error.emit)
            self.watcher.start()
        except Exception as exc:
            self.workspace.watch.setChecked(False); self.error(str(exc))

    def export_selected(self):
        try:
            selected = [p.model_copy(deep=True) for p in self.review.selected_products()]
            all_products = [p.model_copy(deep=True) for p in self.products]
            preflight(selected)
            profile = self.profile.model_copy(deep=True)
            output = self.current_output
            def export(w):
                export_products(selected, output / "ozon_products.xlsx", profile.export)
                export_report(all_products, output)
                return output
            self.submit(export, lambda p: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))))
        except Exception as exc: self.error(str(exc))

    def push_selected(self):
        try:
            selected = [p.model_copy(deep=True) for p in self.review.selected_products()]
            profile = self.profile.model_copy(deep=True)
            api = OzonAPI(self.credentials.get("ozon_client_id"), self.credentials.get("ozon_api_key"))
            api.build_payload(selected, profile.export)
            if QMessageBox.question(self, "提交 Ozon 建品", f"将向 Ozon 提交 {len(selected)} 个商品。已核实类目属性及商品资质后继续？") != QMessageBox.StandardButton.Yes: return
            self.submit(lambda w: api.import_products(selected, profile.export, self.root / "receipts"), self.show_receipt)
        except Exception as exc: self.error(str(exc))

    def show_receipt(self, result):
        task_id = result.get("result", {}).get("task_id")
        QMessageBox.information(self, "Ozon 回执", json.dumps(result, ensure_ascii=False, indent=2) + "\n提交成功不等于审核通过。")
        if task_id:
            self.submit(lambda w: OzonAPI(self.credentials.get("ozon_client_id"), self.credentials.get("ozon_api_key")).task_status(task_id),
                lambda data: QMessageBox.information(self, "Ozon 任务状态", json.dumps(data, ensure_ascii=False, indent=2)))

    def query_receipt(self):
        task_id, accepted = QInputDialog.getText(self, "查询 Ozon 任务", "输入 task_id（见本机 receipts 文件夹中的提交回执）")
        if not accepted: return
        if not re.fullmatch(r"[1-9]\d{0,18}", task_id.strip()): self.error("请输入有效的正整数任务编号"); return
        try:
            api = OzonAPI(self.credentials.get("ozon_client_id"), self.credentials.get("ozon_api_key"))
            def query(w):
                result = api.task_status(task_id)
                from app.core.profile_manager import atomic_json
                atomic_json(self.root / "receipts" / f"status-{task_id.strip()}.json", result)
                return result
            self.submit(query, lambda data: QMessageBox.information(self, "Ozon 任务状态", json.dumps(data, ensure_ascii=False, indent=2)))
        except Exception as exc: self.error(str(exc))

    def approve(self, product):
        if not product: return
        if product.status != "review": self.error("仅待核实商品可人工确认"); return
        blocked = ("mock_images", "ocr_unverified", "public_images_missing", "image_stage_disabled", "estimated_weight", "missing_")
        if any(warning.startswith(blocked) for warning in product.warnings):
            self.error("该商品仍缺少可验证的图片或物理数据，请补齐配置 / 原始数据后重跑。"); return
        title, accepted = QInputDialog.getText(self, "核实俄语标题", "请填写经核实的完整俄语商品标题", text=product.title_ru)
        if not accepted: return
        if not re.search(r"[А-Яа-яЁё]", title) or re.search(r"[\u3400-\u9fff]", title) or len(title) > 200:
            self.error("请填写 200 字符以内的俄语标题"); return
        warnings = "\n".join(product.warnings)
        if QMessageBox.question(self, "确认已逐项核实", warnings + "\n\n我已依据商品资料核实上述信息及资质要求，确认可以上架。") != QMessageBox.StandardButton.Yes: return
        product.title_ru = title
        product.approved_warnings = list(product.warnings)
        product.review_note = "用户于 " + datetime.now().isoformat() + " 人工确认全部提示及俄语标题"
        product.status = "ready"
        try: preflight([product])
        except ValueError as exc:
            product.status = "review"; self.error(str(exc)); return
        self.review.populate(self.products)
        export_report(self.products, self.current_output)

    def regenerate(self, product):
        if not product: return
        if self.workers: self.error("请等待当前后台操作结束后再重修图片"); return
        if not product.images: self.error("该商品尚未生成图片，请重新处理源表"); return
        role, accepted = QInputDialog.getItem(self, "单张重修", "选择图片角色", list(product.images), 0, False)
        if not accepted: return
        profile, credentials = self.profile.model_copy(deep=True), dict(self.credentials)
        demo = any(w.startswith("mock_images") for w in product.warnings)
        def run(w):
            pipeline = Pipeline(profile, self.root, credentials, demo=demo, cancel=w.cancel)
            enricher, engine, storage = pipeline.providers()
            if not engine: raise ValueError("请启用图片阶段")
            directory = Path(product.images[role]).parent
            (directory / "complete.json").unlink(missing_ok=True)
            # 删除目标图并重跑套件，以重新校验尺寸图及整个图片组。
            Path(product.images[role]).unlink(missing_ok=True)
            engine.run(product)
            product.public_images = {}
            for key, path in product.images.items():
                url = storage.upload(Path(path))
                if url: product.public_images[key] = url
            product.status = "review"
            product.warn("图片已重修，请再次核实")
            return product
        self.submit(run, lambda p: self.review.populate(self.products))

    def test_connection(self, name):
        try:
            profile = ProfileConfig.model_validate(json.loads(self.settings.json_editor.toPlainText()))
            credentials = self.settings.credentials()
            def test(w):
                if name in ("llm", "vision"):
                    service = getattr(profile.providers, name)
                    provider = OpenAICompatibleLLM(service, credentials.get(name + "_api_key", ""))
                    if name == "vision":
                        from app.core.providers.image_mock import MockImageProvider
                        from app.core.models import ProductRecord
                        path = self.root / "connection-vision.jpg"
                        MockImageProvider().generate(ProductRecord(sku="connection", title="连接测试"), "main", None, path, "")
                        provider.inspect(path)
                        return "视觉鉴权与图片输入调用成功"
                    return provider.test_connection()
                if name == "image": return OpenAICompatibleImageProvider(profile.providers.image, credentials.get("image_api_key", "")).test_connection()
                if name == "storage": return S3CompatibleStorage(profile.providers.storage, credentials).test_connection()
                return OzonAPI(credentials.get("ozon_client_id"), credentials.get("ozon_api_key")).test_connection()
            self.settings.diagnostic.setText("正在测试连接…")
            self.submit(test, self.settings.diagnostic.setText, self.settings.diagnostic.setText)
        except Exception as exc: self.settings.diagnostic.setText(str(exc))

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls(): event.acceptProposedAction()

    def dropEvent(self, event):
        self.workspace.dropEvent(event)

    def closeEvent(self, event):
        if self.workers:
            if not self.closing:
                self.closing = True
                self.cancel()
            if self.watcher: self.watcher.stop(); self.watcher = None
            self.statusBar().showMessage("正在等待后台任务退出…")
            event.ignore()
            from PySide6.QtCore import QTimer
            QTimer.singleShot(250, self.close)
            return
        if self.watcher: self.watcher.stop()
        self.tray.hide()
        event.accept()
