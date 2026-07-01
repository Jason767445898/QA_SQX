"""Decision engine: ACCEPT/REJECT based on MC results and thresholds."""

from __future__ import annotations

import logging

from .schemas import (
    DecisionResult,
    DecisionThresholds,
    MCResult,
    ReportKPI,
    StrategyResult,
)

logger = logging.getLogger(__name__)


def _load_thresholds(config: dict) -> DecisionThresholds:
    """Load decision thresholds from config with defaults."""
    dc = config.get("decision", {})
    return DecisionThresholds(
        mc_pf_lower_bound=float(dc.get("mc_pf_lower_bound", 1.2)),
        mc_maxdd_upper_bound=float(dc.get("mc_maxdd_upper_bound", 30.0)),
        wf_min_avg_pf=float(dc.get("wf_min_avg_pf", 1.0)),
    )


def evaluate(
    mc_result: MCResult,
    kpi: ReportKPI,
    strategy: StrategyResult,
    config: dict,
) -> DecisionResult:
    """Evaluate MC results against thresholds to ACCEPT or REJECT.

    Args:
        mc_result: Monte Carlo simulation result.
        kpi: Parsed KPI from MT5 report.
        strategy: The GP strategy result (for walk-forward check).
        config: Full config dict with 'decision' section.

    Returns:
        DecisionResult with accepted flag and reasoning.
    """
    thresholds = _load_thresholds(config)
    failures: list[str] = []
    passed: int = 0
    total: int = 0

    total += 1
    if mc_result.profit_factor_ci_low >= thresholds.mc_pf_lower_bound:
        passed += 1
    else:
        failures.append(
            f"MC PF CI low ({mc_result.profit_factor_ci_low:.2f}) "
            f"< threshold ({thresholds.mc_pf_lower_bound})"
        )

    total += 1
    dd_pct = abs(mc_result.max_drawdown_mean) * 100
    if dd_pct <= thresholds.mc_maxdd_upper_bound:
        passed += 1
    else:
        failures.append(
            f"MC mean drawdown ({dd_pct:.1f}%) "
            f"> threshold ({thresholds.mc_maxdd_upper_bound}%)"
        )

    total += 1
    if mc_result.ruin_probability <= 0.20:
        passed += 1
    else:
        failures.append(
            f"Ruin probability ({mc_result.ruin_probability:.1%}) > 20%"
        )

    wf_windows = strategy.walk_forward_windows
    if wf_windows:
        total += 1
        wf_pfs = [w.oos_sharpe for w in wf_windows if w.oos_sharpe > 0]
        avg_wf = sum(wf_pfs) / len(wf_pfs) if wf_pfs else 0.0
        if avg_wf >= thresholds.wf_min_avg_pf:
            passed += 1
        else:
            failures.append(
                f"WF avg Sharpe ({avg_wf:.2f}) "
                f"< threshold ({thresholds.wf_min_avg_pf})"
            )

    confidence_score = round((passed / max(total, 1)) * 100, 1)
    accepted = len(failures) == 0

    reason = (
        f"ACCEPT (score={confidence_score}%, {passed}/{total} checks passed)"
        if accepted
        else f"REJECT ({passed}/{total} passed): " + "; ".join(failures)
    )

    logger.info("Decision: %s", reason)
    return DecisionResult(
        accepted=accepted,
        reason=reason,
        mc_result=mc_result,
        kpi=kpi,
        confidence_score=confidence_score,
    )
