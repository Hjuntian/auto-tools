from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from app.gui.widgets.image_compare_dialog import ImageCompareDialog


class ReviewPage(QWidget):
    export_requested = Signal()
    push_requested = Signal()
    refresh_requested = Signal(object)
    approve_requested = Signal(object)
    query_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.products = []
        layout = QVBoxLayout(self)
        title = QLabel("终审与导出")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.summary = QLabel("导入商品后查看处理结果。正常项默认勾选，异常项置顶。")
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(["导出", "货号", "商品标题", "状态", "售价 RUB", "利润 CNY", "物流", "俄语标题", "处理说明"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(lambda row, column: ImageCompareDialog(self.products[row], self).exec())
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        compare = QPushButton("图片对比")
        compare.clicked.connect(self.compare)
        regenerate = QPushButton("重跑选中商品图片")
        regenerate.clicked.connect(lambda: self.refresh_requested.emit(self.current_product()))
        approve = QPushButton("人工核实与确认")
        approve.clicked.connect(lambda: self.approve_requested.emit(self.current_product()))
        remove = QPushButton("取消选中项勾选")
        remove.clicked.connect(self.uncheck)
        export = QPushButton("导出上架表")
        export.setObjectName("primary")
        export.clicked.connect(self.export_requested)
        push = QPushButton("推送 Ozon…")
        push.clicked.connect(self.push_requested)
        query = QPushButton("查询任务回执")
        query.clicked.connect(self.query_requested)
        for button in (compare, regenerate, approve, remove, export, push, query): actions.addWidget(button)
        layout.addLayout(actions)
        layout.addWidget(QLabel("双击行查看图片。离线演示、未通过图片验证或缺公网链接的商品不能导出为上架表。"))

    def populate(self, products):
        self.products = sorted(products, key=lambda p: p.status == "ready")
        self.table.setRowCount(len(self.products))
        counts = {s: sum(p.status == s for p in products) for s in ("ready", "review", "rejected", "pricing_fail", "error", "cancelled")}
        labels = {"ready": "可导出", "review": "待核实", "rejected": "已剔除", "pricing_fail": "定价未通过", "error": "处理失败", "cancelled": "已取消"}
        self.summary.setText("  |  ".join(f"{labels[s]}: {n}" for s, n in counts.items()) + f"  ·  共 {len(products)} 项")
        for row, p in enumerate(self.products):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            check.setCheckState(Qt.CheckState.Checked if p.status == "ready" else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, check)
            values = [p.sku, p.title, labels.get(p.status, p.status), f"{p.price_rub:.0f}", f"{p.profit_cny:.2f}", p.selected_carrier, p.title_ru, "；".join(p.reasons + p.warnings)]
            for col, value in enumerate(values, 1):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                if p.status != "ready": cell.setForeground(QColor("#b45309" if p.status == "review" else "#b42318"))
                self.table.setItem(row, col, cell)

    def selected_products(self):
        return [p for row, p in enumerate(self.products) if self.table.item(row, 0).checkState() == Qt.CheckState.Checked]

    def current_product(self):
        row = self.table.currentRow()
        return self.products[row] if 0 <= row < len(self.products) else None

    def compare(self):
        if self.current_product(): ImageCompareDialog(self.current_product(), self).exec()

    def uncheck(self):
        for index in self.table.selectionModel().selectedRows(): self.table.item(index.row(), 0).setCheckState(Qt.CheckState.Unchecked)
