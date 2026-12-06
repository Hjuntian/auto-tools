from pathlib import Path
from urllib.parse import urlencode

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QPushButton, QProgressBar, QTextEdit, QVBoxLayout, QWidget)


class WorkspacePage(QWidget):
    run_requested = Signal(list)
    cancel_requested = Signal()
    watch_requested = Signal(bool)
    profile_dropped = Signal(str)

    def __init__(self, output, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        layout = QVBoxLayout(self)
        title = QLabel("从货源表到上架资料")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        subtitle = QLabel("拖入 1688 CSV / XLSX，先过滤和算账，再处理本地化与图片。")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        sourcing = QGroupBox("1688 类目入口 · 在浏览器完成筛选与采集导出")
        sourcing_layout = QHBoxLayout(sourcing)
        for category in ["积木", "装饰品", "户外", "家居", "模型", "树脂品", "工艺品"]:
            button = QPushButton(category)
            button.clicked.connect(lambda checked=False, c=category: QDesktopServices.openUrl(QUrl("https://s.1688.com/selloffer/offer_search.htm?" + urlencode({"keywords": c, "priceStart": "20", "priceEnd": "200"}))))
            sourcing_layout.addWidget(button)
        layout.addWidget(sourcing)
        layout.addWidget(QLabel("上架日期由导入数据二次校验；浏览器中需选择“新品 / 最新上架”。"))
        self.files = QListWidget()
        self.files.setMinimumHeight(110)
        layout.addWidget(self.files)
        file_row = QHBoxLayout()
        add = QPushButton("选择货源表…")
        add.clicked.connect(self.choose_files)
        clear = QPushButton("清空列表")
        clear.clicked.connect(self.files.clear)
        file_row.addWidget(add); file_row.addWidget(clear); file_row.addStretch()
        layout.addLayout(file_row)
        options = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItem("标准模式 · 处理后终审", "standard")
        self.mode.addItem("极速模式 · 自动导出通过项", "fast")
        self.demo = QCheckBox("离线演示（不调用云服务）")
        self.demo.setChecked(True)
        options.addWidget(self.mode); options.addWidget(self.demo); options.addStretch()
        layout.addLayout(options)
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel("输出目录"))
        self.output = QLineEdit(str(output))
        pick_output = QPushButton("选择…")
        pick_output.clicked.connect(lambda: self.pick_directory(self.output))
        output_row.addWidget(self.output); output_row.addWidget(pick_output)
        layout.addLayout(output_row)
        watch_row = QHBoxLayout()
        self.watch = QCheckBox("监听文件夹自动处理")
        self.watch_path = QLineEdit()
        self.watch_path.setPlaceholderText("浏览器插件导出的 CSV / XLSX 文件夹")
        pick_watch = QPushButton("选择…")
        pick_watch.clicked.connect(lambda: self.pick_directory(self.watch_path))
        self.watch.toggled.connect(self.watch_requested)
        watch_row.addWidget(self.watch); watch_row.addWidget(self.watch_path); watch_row.addWidget(pick_watch)
        layout.addLayout(watch_row)
        actions = QHBoxLayout()
        self.run_button = QPushButton("开始处理")
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(lambda: self.run_requested.emit([self.files.item(i).text() for i in range(self.files.count())]))
        self.cancel_button = QPushButton("取消当前任务")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_requested)
        actions.addWidget(self.run_button); actions.addWidget(self.cancel_button); actions.addStretch()
        layout.addLayout(actions)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)

    def choose_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "导入货源表", "", "货源表 (*.csv *.xlsx)")
        self.add_files(paths)

    def add_files(self, paths):
        current = {self.files.item(i).text() for i in range(self.files.count())}
        for path in paths:
            if str(path) not in current:
                self.files.addItem(str(path)); current.add(str(path))

    def pick_directory(self, field):
        path = QFileDialog.getExistingDirectory(self, "选择文件夹", field.text())
        if path: field.setText(path)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls(): event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.suffix.lower() == ".ozonprofile": self.profile_dropped.emit(str(path))
            elif path.suffix.lower() in (".csv", ".xlsx"): self.add_files([path])

    def busy(self, active):
        self.run_button.setEnabled(not active)
        self.cancel_button.setEnabled(active)
        self.demo.setEnabled(not active)
        self.mode.setEnabled(not active)
        self.progress.setRange(0, 0 if active else 100)
        if not active: self.progress.setValue(100)
