"""Drag-and-drop area for MT5 HTML reports."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class DragDropArea(QWidget):
    """Widget that accepts .html report file drops."""

    file_dropped = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumHeight(100)
        self.setStyleSheet("""
            DragDropArea {
                border: 2px dashed #aaa;
                border-radius: 8px;
                background: #fafafa;
            }
            DragDropArea:hover {
                border-color: #4a90d9;
                background: #f0f5ff;
            }
        """)
        layout = QVBoxLayout(self)
        self._label = QLabel("Drop MT5 HTML Report Here")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._label)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(u.toLocalFile().endswith(".html") for u in urls):
                event.acceptProposedAction()
                self._label.setText("Release to load report")
                self.setStyleSheet(
                    self.styleSheet().replace("#aaa", "#4a90d9")
                    .replace("#fafafa", "#e8f0fe")
                )

    def dragLeaveEvent(self, event) -> None:
        self._label.setText("Drop MT5 HTML Report Here")
        self.setStyleSheet(
            self.styleSheet().replace("#4a90d9", "#aaa")
            .replace("#e8f0fe", "#fafafa")
        )

    def dropEvent(self, event) -> None:
        self._label.setText("Drop MT5 HTML Report Here")
        self.setStyleSheet(
            self.styleSheet().replace("#4a90d9", "#aaa")
            .replace("#e8f0fe", "#fafafa")
        )
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.endswith(".html"):
                self.file_dropped.emit(path)
                self._label.setText(f"Loaded: {path.split('/')[-1]}")
                break
