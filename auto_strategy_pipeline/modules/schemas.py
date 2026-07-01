"""Shared data models for the AutoStrategyPipeline."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum, auto
from typing import Optional


class PipelineState(Enum):
    """States of the pipeline state machine."""
    INIT = auto()
    GP_RUNNING = auto()
    AI_TRANSLATING = auto()
    COMPILING = auto()
    WAITING_FOR_MT5 = auto()
    PARSING_REPORT = auto()
    MC_TESTING = auto()
    DECIDING = auto()
    FINISH = auto()
    ERROR = auto()
    PAUSED = auto()


@dataclass
class StrategyDNA:
    """Factor weights and thresholds from Stratevo GP output."""
    w_momentum: float = 0.0
    w_mean_reversion: float = 0.0
    w_macd: float = 0.0
    w_bollinger: float = 0.0
    w_kdj: float = 0.0
    w_obv: float = 0.0
    rsi_buy_threshold: float = 35.0
    rsi_sell_threshold: float = 75.0
    min_score: int = 6
    stop_loss_pct: float = 2.0
    take_profit_pct: float = 20.0
    hold_days: int = 3
    max_positions: int = 2
    kelly_fraction: float = 0.0
    extra: dict = field(default_factory=dict)


@dataclass
class WalkForwardWindow:
    """Single walk-forward window result."""
    oos_fitness: float = 0.0
    oos_sharpe: float = 0.0
    oos_return: float = 0.0
    oos_maxdd: float = 0.0


@dataclass
class StrategyResult:
    """Top-level result entry from Stratevo evolution."""
    dna: StrategyDNA = field(default_factory=StrategyDNA)
    annual_return: float = 0.0
    max_drawdown: float = 0.0
    sharpe: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    fitness: float = 0.0
    total_trades: int = 0
    calmar: float = 0.0
    walk_forward_windows: list[WalkForwardWindow] = field(default_factory=list)


@dataclass
class StrategyJSON:
    """Serialized strategy output written to outputs/strategies/strategy.json."""
    generation: int = 0
    timestamp: str = ""
    market: str = "us"
    stock_codes: list[str] = field(default_factory=list)
    results: list[StrategyResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ReportKPI:
    """KPI values extracted from MT5 HTML report."""
    profit_factor: float = 0.0
    sharpe_ratio: float = 0.0
    expected_payoff: float = 0.0
    max_drawdown: float = 0.0
    recovery_factor: float = 0.0
    total_trades: int = 0
    win_rate: float = 0.0
    gross_profit: float = 0.0
    gross_loss: float = 0.0
    max_drawdown_pct: float = 0.0


@dataclass
class EquityPoint:
    """Single equity curve point from trade record."""
    time: str = ""
    balance: float = 0.0
    profit: float = 0.0


@dataclass
class MCResult:
    """Monte Carlo simulation results."""
    mean_return: float = 0.0
    median_return: float = 0.0
    std_return: float = 0.0
    var_95: float = 0.0
    cvar_95: float = 0.0
    max_drawdown_mean: float = 0.0
    max_drawdown_median: float = 0.0
    profit_factor_ci_low: float = 0.0
    profit_factor_ci_high: float = 0.0
    sharpe_ci_low: float = 0.0
    sharpe_ci_high: float = 0.0
    ruin_probability: float = 0.0
    iterations: int = 0
    engine: str = "custom"


@dataclass
class DecisionThresholds:
    """Thresholds for ACCEPT/REJECT decision."""
    mc_pf_lower_bound: float = 1.2
    mc_maxdd_upper_bound: float = 30.0
    wf_min_avg_pf: float = 1.0


@dataclass
class DecisionResult:
    """Final pipeline decision."""
    accepted: bool = False
    reason: str = ""
    mc_result: Optional[MCResult] = None
    kpi: Optional[ReportKPI] = None
    confidence_score: float = 0.0
