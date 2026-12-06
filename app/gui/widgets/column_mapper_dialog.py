from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel

from app.core.importer import ALIASES, match_columns


class ColumnMapperDialog(QDialog):
    def __init__(self, headers, parent=None):
        super().__init__(parent)
        self.setWindowTitle("绑定导入表头")
        self.resize(500, 600)
        layout = QFormLayout(self)
        layout.addRow(QLabel("选择对应的原始列；保存后同格式可直接导入。"))
        self.boxes = {}
        auto = match_columns(headers)
        for field, aliases in ALIASES.items():
            box = QComboBox()
            box.addItem("不绑定", "")
            for header in headers: box.addItem(header, header)
            if field in auto: box.setCurrentIndex(auto[field] + 1)
            self.boxes[field] = box
            layout.addRow(aliases[0], box)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def mapping(self):
        return {field: box.currentData() for field, box in self.boxes.items() if box.currentData()}
