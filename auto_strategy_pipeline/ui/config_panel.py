"""Configuration panel for the pipeline UI."""

from __future__ import annotations

from pathlib import Path

import yaml
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


class ConfigPanel(QWidget):
    """Left-side configuration panel with YAML-backed fields."""

    config_changed = Signal(dict)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._fields: dict[str, QLineEdit | QSpinBox] = {}
        self._build_ui()
        self._load_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        form = QFormLayout(container)

        groups = {
            "LLM": [
                ("api_key", "password"),
                ("model", "text"),
                ("base_url", "text"),
                ("temperature", "number"),
                ("max_tokens", "number"),
            ],
            "Stratevo": [
                ("cmd", "text"),
                ("results_dir", "text"),
                ("market", "text"),
                ("generations", "number"),
                ("population_size", "number"),
            ],
            "MC": [
                ("engine", "text"),
                ("iterations", "number"),
                ("confidence", "number"),
            ],
            "Decision": [
                ("mc_pf_lower_bound", "number"),
                ("mc_maxdd_upper_bound", "number"),
                ("wf_min_avg_pf", "number"),
            ],
            "Trading": [
                ("symbol", "text"),
                ("timeframe", "text"),
            ],
        }

        for group_name, fields in groups.items():
            group = QGroupBox(group_name)
            group_layout = QFormLayout(group)
            for field_name, field_type in fields:
                if field_type == "number":
                    widget = QSpinBox()
                    widget.setRange(-9999, 999999)
                else:
                    widget = QLineEdit()
                    if field_type == "password":
                        widget.setEchoMode(QLineEdit.EchoMode.Password)
                key = f"{group_name.lower()}.{field_name}"
                self._fields[key] = widget
                label = QLabel(field_name)
                group_layout.addRow(label, widget)
            form.addRow(group)

        scroll.setWidget(container)
        layout.addWidget(scroll)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("Save Config")
        save_btn.clicked.connect(self._save_config)
        load_btn = QPushButton("Load Config")
        load_btn.clicked.connect(self._load_config)
        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(load_btn)
        layout.addLayout(btn_layout)

    def _load_config(self) -> None:
        if _CONFIG_PATH.exists():
            data = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8")) or {}
        else:
            data = {}
        sections = {
            "llm": data.get("llm", {}),
            "stratevo": data.get("stratevo", {}),
            "mc": data.get("mc", {}),
            "decision": data.get("decision", {}),
            "trading": data.get("trading", {}),
        }
        for section_name, section_data in sections.items():
            for key, value in section_data.items():
                field_key = f"{section_name}.{key}"
                if field_key in self._fields:
                    w = self._fields[field_key]
                    if isinstance(w, QSpinBox):
                        w.setValue(int(value))
                    else:
                        w.setText(str(value))

    def _save_config(self) -> None:
        data = {
            "llm": {},
            "stratevo": {},
            "mc": {},
            "decision": {},
            "trading": {},
        }
        for key, widget in self._fields.items():
            section, field = key.split(".", 1)
            if isinstance(widget, QSpinBox):
                data[section][field] = widget.value()
            else:
                data[section][field] = widget.text()

        _CONFIG_PATH.write_text(
            yaml.dump(data, allow_unicode=True, default_flow_style=False),
            encoding="utf-8",
        )
        self.config_changed.emit(data)
