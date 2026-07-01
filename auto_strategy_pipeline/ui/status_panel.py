"""Status and log panel for pipeline monitoring."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel,
    QProgressBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class StatusPanel(QWidget):
    """Central panel showing pipeline state, progress, and log."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self._state_label = QLabel("State: INIT")
        self._state_label.setStyleSheet("font-size: 14pt; font-weight: bold;")
        layout.addWidget(self._state_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        layout.addWidget(self._progress_bar)

        self._log = QTextEdit()
        self._log.setReadOnly(True)
        layout.addWidget(self._log)

    def connect_state_machine(self, machine) -> None:
        """Wire state machine signals to this panel."""
        machine.state_changed.connect(self._on_state_changed)
        machine.progress_updated.connect(self._on_progress)
        machine.error_occurred.connect(self._on_error)

    def _log_message(self, message: str, level: str = "INFO") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        color = {"INFO": "black", "ERROR": "red", "WARN": "orange"}.get(level, "black")
        self._log.append(
            f'<span style="color:{color}">[{ts}] [{level}] {message}</span>'
        )

    def _on_state_changed(self, state: str) -> None:
        self._state_label.setText(f"State: {state}")
        self._log_message(f"State → {state}")

    def _on_progress(self, message: str, percent: int) -> None:
        self._progress_bar.setValue(percent)
        self._log_message(message)

    def _on_error(self, message: str) -> None:
        self._log_message(message, "ERROR")
        self._state_label.setStyleSheet(
            "font-size: 14pt; font-weight: bold; color: red;"
        )
