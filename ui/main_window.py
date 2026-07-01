"""Main application window for AutoStrategyPipeline."""

from __future__ import annotations

import yaml
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .config_panel import ConfigPanel
from .drag_drop_area import DragDropArea
from .result_panel import ResultPanel
from .status_panel import StatusPanel
from state_machine import PipelineStateMachine


class MainWindow(QMainWindow):
    """AutoStrategyPipeline main window with 3-zone layout."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("AutoStrategyPipeline")
        self.resize(1280, 800)
        self._config_path = Path(__file__).resolve().parent.parent / "config.yaml"
        self._setup_ui()

    def _setup_ui(self) -> None:
        self._setup_toolbar()
        self._setup_statusbar()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(4, 4, 4, 4)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.config_panel = ConfigPanel()
        splitter.addWidget(self.config_panel)

        center_widget = QWidget()
        center_layout = QVBoxLayout(center_widget)
        center_layout.setContentsMargins(0, 0, 0, 0)
        self.status_panel = StatusPanel()
        self.drag_drop = DragDropArea()
        center_layout.addWidget(self.status_panel, 3)
        center_layout.addWidget(self.drag_drop, 1)
        splitter.addWidget(center_widget)

        self.result_panel = ResultPanel()
        splitter.addWidget(self.result_panel)

        splitter.setSizes([300, 500, 400])
        main_layout.addWidget(splitter)

    def _setup_toolbar(self) -> None:
        toolbar = QToolBar("Pipeline Control")
        self.addToolBar(toolbar)

        self._start_btn = QPushButton("Start Pipeline")
        self._start_btn.clicked.connect(self._on_start)
        toolbar.addWidget(self._start_btn)

        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.setEnabled(False)
        self._cancel_btn.clicked.connect(self._on_cancel)
        toolbar.addWidget(self._cancel_btn)

    def _setup_statusbar(self) -> None:
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_bar.showMessage("Ready")

    def _on_start(self) -> None:
        self.config_panel._save_config()
        try:
            config = yaml.safe_load(
                self._config_path.read_text(encoding="utf-8")
            ) or {}
        except Exception as e:
            QMessageBox.critical(self, "Config Error", f"Failed to load config: {e}")
            return

        if not config.get("llm", {}).get("api_key"):
            QMessageBox.warning(
                self, "Missing API Key",
                "Please set your DeepSeek API key in the config panel.",
            )
            return

        self._start_btn.setEnabled(False)
        self._cancel_btn.setEnabled(True)

        self._machine = PipelineStateMachine(config, self)
        self.status_panel.connect_state_machine(self._machine)
        self.result_panel.connect_state_machine(self._machine)
        self.drag_drop.file_dropped.connect(self._machine.handle_html_drop)
        self._machine.state_changed.connect(
            lambda s: self._status_bar.showMessage(f"State: {s}")
        )
        self._machine.pipeline_finished.connect(self._on_finished)
        self._machine.error_occurred.connect(self._on_error)

        self._machine.start_pipeline()

    def _on_cancel(self) -> None:
        if hasattr(self, "_machine"):
            self._machine.cancel()
        self._reset_buttons()

    def _on_finished(self, result) -> None:
        self._reset_buttons()
        self._status_bar.showMessage(f"Pipeline complete: {result.reason}")

    def _on_error(self, message: str) -> None:
        self._reset_buttons()
        QMessageBox.critical(self, "Pipeline Error", message)

    def _reset_buttons(self) -> None:
        self._start_btn.setEnabled(True)
        self._cancel_btn.setEnabled(False)
