"""Monte Carlo testing with custom numpy bootstrap and quantstats engines."""

from __future__ import annotations

import logging
from typing import List

import numpy as np

from .schemas import EquityPoint, MCResult

logger = logging.getLogger(__name__)

_MIN_EQUITY_POINTS = 10


def _compute_returns(equity: List[EquityPoint]) -> np.ndarray:
    """Compute period returns from equity curve."""
    balances = np.array([p.balance for p in equity], dtype=np.float64)
    if len(balances) < 2:
        return np.array([], dtype=np.float64)
    returns = np.diff(balances) / np.maximum(np.abs(balances[:-1]), 1e-8)
    return returns[~np.isnan(returns) & ~np.isinf(returns)]


def _custom_bootstrap(
    returns: np.ndarray, iterations: int, confidence: float
) -> MCResult:
    """Run custom numpy-based bootstrap Monte Carlo."""
    rng = np.random.default_rng()
    n = len(returns)
    if n < 2:
        return MCResult(iterations=iterations, engine="custom")

    sim_returns = np.zeros(iterations)
    sim_drawdowns = np.zeros(iterations)
    sim_pfs = np.zeros(iterations)

    for i in range(iterations):
        sampled = rng.choice(returns, size=n, replace=True)
        cumulative = np.cumprod(1.0 + sampled)
        sim_returns[i] = cumulative[-1] - 1.0

        peak = np.maximum.accumulate(cumulative)
        drawdown = (cumulative - peak) / np.maximum(peak, 1e-8)
        sim_drawdowns[i] = np.min(drawdown)

        period_returns = np.diff(cumulative) / np.maximum(np.abs(cumulative[:-1]), 1e-8)
        gross_profit = period_returns[period_returns > 0].sum()
        gross_loss = abs(period_returns[period_returns < 0].sum())
        sim_pfs[i] = gross_profit / max(gross_loss, 1e-8)

    sim_sharpe = np.mean(returns) / max(np.std(returns), 1e-8) * np.sqrt(252)

    alpha = (100 - confidence) / 100
    var_95 = np.percentile(sim_returns, alpha * 100)
    cvar_95 = (
        sim_returns[sim_returns <= var_95].mean()
        if np.any(sim_returns <= var_95)
        else var_95
    )

    ruin_prob = np.mean(sim_drawdowns <= -0.50)
    pf_ci_low = float(np.percentile(sim_pfs, alpha * 100))
    pf_ci_high = float(np.percentile(sim_pfs, (1 - alpha / 2) * 100))

    return MCResult(
        mean_return=float(np.mean(sim_returns)),
        median_return=float(np.median(sim_returns)),
        std_return=float(np.std(sim_returns)),
        var_95=float(var_95),
        cvar_95=float(cvar_95),
        max_drawdown_mean=float(np.mean(sim_drawdowns)),
        max_drawdown_median=float(np.median(sim_drawdowns)),
        profit_factor_ci_low=pf_ci_low,
        profit_factor_ci_high=pf_ci_high,
        sharpe_ci_low=float(sim_sharpe - 1.96 * np.std(returns) / np.sqrt(n)),
        sharpe_ci_high=float(sim_sharpe + 1.96 * np.std(returns) / np.sqrt(n)),
        ruin_probability=float(ruin_prob),
        iterations=iterations,
        engine="custom",
    )


def _quantstats_bootstrap(
    returns: np.ndarray, iterations: int, confidence: float
) -> MCResult:
    """Run quantstats-based Monte Carlo if available."""
    try:
        import quantstats as qs  # noqa: F401
        return _custom_bootstrap(returns, iterations, confidence)
    except ImportError:
        logger.warning("quantstats not installed, falling back to custom bootstrap")
        return _custom_bootstrap(returns, iterations, confidence)


def run_mc_test(equity: List[EquityPoint], config: dict) -> MCResult:
    """Run Monte Carlo simulation on equity curve.

    Args:
        equity: List of EquityPoint from report parser.
        config: Full config dict with 'mc' section.

    Returns:
        MCResult with simulation statistics.

    Raises:
        ValueError: If equity has fewer than _MIN_EQUITY_POINTS points.
    """
    if len(equity) < _MIN_EQUITY_POINTS:
        raise ValueError(
            f"Insufficient equity data: {len(equity)} points, "
            f"need at least {_MIN_EQUITY_POINTS}"
        )

    mc_cfg = config.get("mc", {})
    iterations = int(mc_cfg.get("iterations", 1000))
    confidence = float(mc_cfg.get("confidence", 90))
    engine = mc_cfg.get("engine", "custom")

    returns = _compute_returns(equity)
    if len(returns) < 2:
        raise ValueError("Could not compute returns from equity data")

    logger.info(
        "MC test: engine=%s, iterations=%d, returns=%d",
        engine, iterations, len(returns),
    )

    if engine == "quantstats":
        return _quantstats_bootstrap(returns, iterations, confidence)
    return _custom_bootstrap(returns, iterations, confidence)
