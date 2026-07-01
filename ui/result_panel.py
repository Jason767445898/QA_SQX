"""Results panel with tabbed views for pipeline output."""

from __future__ import annotations

import matplotlib
matplotlib.use("QtAgg")

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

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

from modules.schemas import DecisionResult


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
        self._chart_widget = QWidget()
        self._chart_layout = QVBoxLayout(self._chart_widget)
        self._tabs.addTab(self._kpi_table, "KPIs")
        self._tabs.addTab(self._mc_table, "MC Stats")
        self._tabs.addTab(self._chart_widget, "Charts")
        layout.addWidget(self._tabs)

        self._equity = None

    def connect_state_machine(self, machine) -> None:
        machine.pipeline_finished.connect(self.display_result)
        machine.report_ready.connect(self._on_report_ready)

    def _on_report_ready(self, data: tuple) -> None:
        self._equity = data[1]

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

        self._draw_charts()

    def _draw_charts(self) -> None:
        for i in reversed(range(self._chart_layout.count())):
            w = self._chart_layout.itemAt(i).widget()
            if w:
                w.setParent(None)

        fig = Figure(figsize=(5, 4), dpi=100)

        if self._equity and len(self._equity) > 1:
            ax1 = fig.add_subplot(211)
            balances = [p.balance for p in self._equity]
            ax1.plot(balances, linewidth=0.5, color="#2a6e3f")
            ax1.fill_between(range(len(balances)), min(balances), balances, alpha=0.15, color="#2a6e3f")
            ax1.set_title("Equity Curve", fontsize=9)
            ax1.set_ylabel("Balance")
            ax1.tick_params(labelsize=7)

            ax2 = fig.add_subplot(212)
            returns = [self._equity[i].balance / max(self._equity[i-1].balance, 1) - 1
                       for i in range(1, len(self._equity))]
            if returns:
                ax2.hist(returns, bins=40, color="#4a90d9", alpha=0.7, edgecolor="white")
                ax2.axvline(x=0, color="red", linestyle="--", linewidth=0.8)
                ax2.set_title("Return Distribution", fontsize=9)
                ax2.set_xlabel("Return")
                ax2.tick_params(labelsize=7)

        fig.tight_layout(pad=2)
        canvas = FigureCanvasQTAgg(fig)
        self._chart_layout.addWidget(canvas)
