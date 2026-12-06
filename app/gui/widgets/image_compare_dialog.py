from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class ImageCompareDialog(QDialog):
    def __init__(self, product, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{product.sku} · 图片对比")
        self.resize(1250, 540)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        source = next(iter(Path(product.images.get("main", ".")).parent.glob("source_*.jpg")), None)
        for title, path in [("原图", source), ("白底主图", product.images.get("main")), ("俄文尺寸图", product.images.get("dimension")), ("场景图", product.images.get("scene"))]:
            column = QVBoxLayout()
            caption = QLabel(title)
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(caption)
            label = QLabel("尚无图片")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if path:
                pixmap = QPixmap(str(path))
                label.setPixmap(pixmap.scaled(285, 390, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            column.addWidget(label)
            row.addLayout(column)
        layout.addLayout(row)
        close = QPushButton("关闭")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
