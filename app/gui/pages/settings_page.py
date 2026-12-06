import json

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QTabWidget, QTextEdit, QVBoxLayout, QWidget)


CREDENTIAL_FIELDS = [
    ("llm_api_key", "文本 API Key"), ("vision_api_key", "视觉 API Key"), ("image_api_key", "图像 API Key"),
    ("access_key", "S3 Access Key"), ("secret_key", "S3 Secret Key"),
    ("ozon_client_id", "Ozon Client ID"), ("ozon_api_key", "Ozon API Key")]


class SettingsPage(QWidget):
    save_requested = Signal()
    test_requested = Signal(str)
    template_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        title = QLabel("策略与设置")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        self.updating = False
        self.basic_fields = {}
        basic = QWidget()
        basic_form = QFormLayout(basic)
        basic_form.addRow(QLabel("常用参数可直接填写；完整规则、物流阶梯和映射在高级设置中调整。"))
        specifications = [
            ("profile_name", "策略名称", "text"),
            ("pricing.mode", "利润口径", "mode"),
            ("pricing.target_margin_rate", "目标售价净利率", "percent"),
            ("pricing.target_roi_rate", "目标成本回报率", "percent"),
            ("pricing.min_profit_cny", "最低单件利润（元）", "number"),
            ("pricing.cny_to_rub_rate", "1 元人民币兑换卢布", "number"),
            ("filters.min_cost_cny", "采购价下限（元）", "number"),
            ("filters.max_cost_cny", "采购价上限（元）", "number"),
            ("filters.max_weight_g", "包装重量上限（克）", "number"),
            ("filters.max_side_cm", "最长单边上限（厘米）", "number"),
            ("providers.llm.base_url", "文本服务 Base URL", "text"),
            ("providers.llm.model", "文本模型 / Endpoint ID", "text"),
            ("providers.vision.base_url", "视觉服务 Base URL", "text"),
            ("providers.vision.model", "视觉模型 / Endpoint ID", "text"),
            ("providers.image.base_url", "图像服务 Base URL", "text"),
            ("providers.image.gen_model", "图像生成模型", "text"),
            ("providers.image.edit_model", "图像编辑模型（可选）", "text"),
            ("providers.storage.endpoint_url", "S3 Endpoint", "text"),
            ("providers.storage.bucket", "S3 Bucket", "text"),
            ("providers.storage.public_base_url", "公网 HTTPS 图片域名", "text"),
        ]
        for path, label, kind in specifications:
            if kind in ("number", "percent"):
                field = QDoubleSpinBox(); field.setDecimals(3)
                field.setRange(0, 1000000 if kind == "number" else 10000)
                if kind == "percent": field.setSuffix(" %")
                field.valueChanged.connect(lambda value, key=path: self.update_json_from_field(key))
            elif kind == "mode":
                field = QComboBox()
                field.addItem("按售价净利率", "margin_on_price")
                field.addItem("按成本回报率（ROI）", "roi_on_cost")
                field.currentIndexChanged.connect(lambda value, key=path: self.update_json_from_field(key))
            else:
                field = QLineEdit()
                field.textEdited.connect(lambda value, key=path: self.update_json_from_field(key))
            self.basic_fields[path] = (field, kind)
            basic_form.addRow(label, field)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(basic)
        tabs.addTab(scroll, "常用设置")
        business = QWidget()
        business_layout = QVBoxLayout(business)
        help_text = QLabel("业务策略支持全部费率、物流、过滤正则、Provider 地址与模型、模板路径及映射。保存前会校验配置。")
        help_text.setWordWrap(True)
        business_layout.addWidget(help_text)
        self.json_editor = QTextEdit()
        self.json_editor.setAcceptRichText(False)
        self.json_editor.setObjectName("jsonEditor")
        self.json_editor.textChanged.connect(self.update_fields_from_json)
        business_layout.addWidget(self.json_editor)
        template = QPushButton("选择 Ozon XLSX 模板并嗅探表头…")
        template.clicked.connect(self.template_requested)
        business_layout.addWidget(template)
        tabs.addTab(business, "业务策略 JSON（高级）")
        secrets = QWidget()
        form = QFormLayout(secrets)
        info = QLabel("密钥单独保存在本机数据目录，不随策略包导出。" )
        info.setWordWrap(True)
        form.addRow(info)
        self.fields = {}
        for key, label in CREDENTIAL_FIELDS:
            field = QLineEdit()
            field.setEchoMode(QLineEdit.EchoMode.Password)
            self.fields[key] = field
            form.addRow(label, field)
        tests = QHBoxLayout()
        for service, label in [("llm", "文本"), ("vision", "视觉"), ("image", "图像"), ("storage", "图床"), ("ozon", "Ozon")]:
            button = QPushButton(f"测试{label}连接")
            button.clicked.connect(lambda checked=False, name=service: self.test_requested.emit(name))
            tests.addWidget(button)
        form.addRow(tests)
        self.diagnostic = QLabel("连接测试将在后台执行。文本测试会产生一次小额模型调用。")
        self.diagnostic.setWordWrap(True)
        form.addRow(self.diagnostic)
        tabs.addTab(secrets, "本机密钥与连接诊断")
        save = QPushButton("校验并保存设置")
        save.setObjectName("primary")
        save.clicked.connect(self.save_requested)
        layout.addWidget(save)

    def populate(self, profile, credentials):
        self.json_editor.setPlainText(json.dumps(profile.model_dump(mode="json"), ensure_ascii=False, indent=2))
        for key, field in self.fields.items(): field.setText(credentials.get(key, ""))

    def credentials(self):
        return {key: field.text().strip() for key, field in self.fields.items() if field.text().strip()}

    def update_fields_from_json(self):
        if self.updating: return
        try: data = json.loads(self.json_editor.toPlainText())
        except ValueError: return
        self.updating = True
        try:
            for path, (field, kind) in self.basic_fields.items():
                value = data
                for key in path.split("."): value = value.get(key, {}) if isinstance(value, dict) else None
                if kind in ("number", "percent") and isinstance(value, (int, float)):
                    field.setValue(value * (100 if kind == "percent" else 1))
                elif kind == "mode":
                    index = field.findData(value)
                    if index >= 0: field.setCurrentIndex(index)
                elif kind == "text" and isinstance(value, str): field.setText(value)
        finally: self.updating = False

    def update_json_from_field(self, path):
        if self.updating: return
        try: data = json.loads(self.json_editor.toPlainText())
        except ValueError: return
        if not isinstance(data, dict): return
        self.updating = True
        try:
            for path, (field, kind) in [(path, self.basic_fields[path])]:
                target = data
                keys = path.split(".")
                for key in keys[:-1]:
                    if not isinstance(target.get(key), dict): target[key] = {}
                    target = target[key]
                if kind in ("number", "percent"): value = field.value() / (100 if kind == "percent" else 1)
                elif kind == "mode": value = field.currentData()
                else: value = field.text()
                target[keys[-1]] = value
            self.json_editor.setPlainText(json.dumps(data, ensure_ascii=False, indent=2))
        finally: self.updating = False
