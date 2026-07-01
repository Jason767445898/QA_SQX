"""Configuration panel for the pipeline UI."""

from __future__ import annotations

from pathlib import Path

import yaml
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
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
                ("engine", "combo"),
                ("cmd", "text"),
                ("results_dir", "text"),
                ("market", "text"),
                ("generations", "number"),
            ],
            "Generator": [
                ("population", "number"),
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
                elif field_type == "combo":
                    widget = QComboBox()
                    if field_name == "engine":
                        widget.addItems(["custom", "stratevo"])
                else:
                    widget = QLineEdit()
                    if field_type == "password":
                        widget.setEchoMode(QLineEdit.EchoMode.Password)
                key = f"{group_name.lower()}.{field_name}"
                self._fields[key] = widget
                label = QLabel(field_name)
                group_layout.addRow(label, widget)
            form.addRow(group)

            if group_name == "Stratevo":
                data_row = QHBoxLayout()
                data_edit = QLineEdit()
                data_edit.setPlaceholderText("CSV 数据目录路径")
                self._fields["stratevo.data_dir"] = data_edit
                browse_btn = QPushButton("Browse...")
                browse_btn.clicked.connect(
                    lambda checked, e=data_edit: self._browse_dir(e)
                )
                data_row.addWidget(data_edit)
                data_row.addWidget(browse_btn)
                group_layout.addRow("data_dir", data_row)

                demo_cb = QCheckBox()
                demo_cb.setChecked(True)
                self._fields["stratevo.demo"] = demo_cb
                group_layout.addRow("demo", demo_cb)

                sym_edit = QLineEdit()
                sym_edit.setPlaceholderText("逗号分隔，如 BTC/USDT,ETH/USDT")
                self._fields["stratevo.symbols"] = sym_edit
                group_layout.addRow("symbols", sym_edit)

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

    def _browse_dir(self, editor: QLineEdit) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择 CSV 数据目录")
        if path:
            editor.setText(path)

    def _load_config(self) -> None:
        if _CONFIG_PATH.exists():
            data = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8")) or {}
        else:
            data = {}
        for section_name in ("llm", "stratevo", "generator", "mc", "decision", "trading"):
            section_data = data.get(section_name, {})
            for key, value in section_data.items():
                field_key = f"{section_name}.{key}"
                if field_key in self._fields:
                    w = self._fields[field_key]
                    if isinstance(w, QSpinBox):
                        w.setValue(int(value))
                    elif isinstance(w, QCheckBox):
                        w.setChecked(bool(value))
                    elif isinstance(w, QComboBox):
                        idx = w.findText(str(value))
                        if idx >= 0:
                            w.setCurrentIndex(idx)
                    else:
                        w.setText(str(value))

    def _save_config(self) -> None:
        data: dict[str, dict] = {}
        for key, widget in self._fields.items():
            section, field = key.split(".", 1)
            data.setdefault(section, {})
            if isinstance(widget, QSpinBox):
                data[section][field] = widget.value()
            elif isinstance(widget, QCheckBox):
                data[section][field] = widget.isChecked()
            elif isinstance(widget, QComboBox):
                data[section][field] = widget.currentText()
            else:
                data[section][field] = widget.text().strip()

        _CONFIG_PATH.write_text(
            yaml.dump(data, allow_unicode=True, default_flow_style=False),
            encoding="utf-8",
        )
        self.config_changed.emit(data)
