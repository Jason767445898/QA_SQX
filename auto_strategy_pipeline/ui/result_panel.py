"""Results panel with tabbed views for pipeline output."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..modules.schemas import DecisionResult


class ResultPanel(QWidget):
    """Right-side panel displaying pipeline results in tabs."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self._decision_label = QLabel("Awaiting pipeline...")
        self._decision_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._decision_label.setStyleSheet("font-size: 16pt; padding: 16px;")
        layout.addWidget(self._decision_label)

        self._tabs = QTabWidget()
        self._kpi_table = QTableWidget()
        self._mc_table = QTableWidget()
        self._tabs.addTab(self._kpi_table, "KPIs")
        self._tabs.addTab(self._mc_table, "MC Stats")
        layout.addWidget(self._tabs)

    def connect_state_machine(self, machine) -> None:
        machine.pipeline_finished.connect(self.display_result)

    def display_result(self, result: DecisionResult) -> None:
        if result.accepted:
            self._decision_label.setText(
                f"ACCEPT (Confidence: {result.confidence_score}%)"
            )
            self._decision_label.setStyleSheet(
                "font-size: 16pt; padding: 16px; color: green; font-weight: bold;"
            )
        else:
            self._decision_label.setText(
                f"REJECT (Confidence: {result.confidence_score}%)"
            )
            self._decision_label.setStyleSheet(
                "font-size: 16pt; padding: 16px; color: red; font-weight: bold;"
            )

        if result.kpi:
            kpi = result.kpi
            kpi_data = [
                ("Profit Factor", f"{kpi.profit_factor:.2f}"),
                ("Sharpe Ratio", f"{kpi.sharpe_ratio:.2f}"),
                ("Expected Payoff", f"{kpi.expected_payoff:.2f}"),
                ("Max Drawdown", f"{kpi.max_drawdown:.2f} ({kpi.max_drawdown_pct:.1f}%)"),
                ("Recovery Factor", f"{kpi.recovery_factor:.2f}"),
                ("Total Trades", str(kpi.total_trades)),
                ("Win Rate", f"{kpi.win_rate:.1f}%"),
                ("Gross Profit", f"{kpi.gross_profit:.2f}"),
                ("Gross Loss", f"{kpi.gross_loss:.2f}"),
            ]
            self._kpi_table.setRowCount(len(kpi_data))
            self._kpi_table.setColumnCount(2)
            self._kpi_table.setHorizontalHeaderLabels(["Metric", "Value"])
            for i, (metric, value) in enumerate(kpi_data):
                self._kpi_table.setItem(i, 0, QTableWidgetItem(metric))
                self._kpi_table.setItem(i, 1, QTableWidgetItem(value))
            self._kpi_table.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeMode.Stretch
            )

        if result.mc_result:
            mc = result.mc_result
            mc_data = [
                ("Engine", mc.engine),
                ("Iterations", str(mc.iterations)),
                ("Mean Return", f"{mc.mean_return:.4f}"),
                ("Median Return", f"{mc.median_return:.4f}"),
                ("Std Return", f"{mc.std_return:.4f}"),
                ("VaR 95%", f"{mc.var_95:.4f}"),
                ("CVaR 95%", f"{mc.cvar_95:.4f}"),
                ("Max DD Mean", f"{mc.max_drawdown_mean:.4f}"),
                ("PF CI Low", f"{mc.profit_factor_ci_low:.2f}"),
                ("PF CI High", f"{mc.profit_factor_ci_high:.2f}"),
                ("Sharpe CI Low", f"{mc.sharpe_ci_low:.2f}"),
                ("Sharpe CI High", f"{mc.sharpe_ci_high:.2f}"),
                ("Ruin Probability", f"{mc.ruin_probability:.2%}"),
            ]
            self._mc_table.setRowCount(len(mc_data))
            self._mc_table.setColumnCount(2)
            self._mc_table.setHorizontalHeaderLabels(["Metric", "Value"])
            for i, (metric, value) in enumerate(mc_data):
                self._mc_table.setItem(i, 0, QTableWidgetItem(metric))
                self._mc_table.setItem(i, 1, QTableWidgetItem(value))
            self._mc_table.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeMode.Stretch
            )
