"""Custom strategy generator — random search over indicator parameters."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from random import Random

from modules.schemas import (
    StrategyDNA,
    StrategyJSON,
    StrategyResult,
    WalkForwardWindow,
)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
logger = logging.getLogger(__name__)


def _random_dna(rng: Random) -> StrategyDNA:
    """Generate a random StrategyDNA with plausible parameter ranges."""
    return StrategyDNA(
        w_momentum=round(rng.uniform(0.0, 1.0), 4),
        w_mean_reversion=round(rng.uniform(0.0, 1.0), 4),
        w_macd=round(rng.uniform(0.0, 1.0), 4),
        w_bollinger=round(rng.uniform(0.0, 1.0), 4),
        w_kdj=round(rng.uniform(0.0, 1.0), 4),
        w_obv=round(rng.uniform(0.0, 1.0), 4),
        rsi_buy_threshold=round(rng.uniform(15.0, 40.0), 1),
        rsi_sell_threshold=round(rng.uniform(60.0, 85.0), 1),
        min_score=rng.randint(3, 12),
        stop_loss_pct=round(rng.uniform(0.5, 5.0), 1),
        take_profit_pct=round(rng.uniform(5.0, 40.0), 1),
        hold_days=rng.randint(1, 10),
        max_positions=rng.randint(1, 5),
        kelly_fraction=round(rng.uniform(0.0, 0.5), 2),
    )


def run_custom_generator(config: dict) -> StrategyJSON:
    """Generate strategies via random search.

    Args:
        config: Full config dict with 'generator' section.

    Returns:
        StrategyJSON with the generated strategies.
    """
    gc = config.get("generator", {})
    population = int(gc.get("population", 20))
    seed = gc.get("seed")

    rng = Random(seed) if seed is not None else Random()

    results: list[StrategyResult] = []
    for i in range(population):
        dna = _random_dna(rng)
        results.append(StrategyResult(
            dna=dna,
            fitness=0.0,
            annual_return=0.0,
            max_drawdown=0.0,
            sharpe=0.0,
            win_rate=0.0,
            profit_factor=0.0,
            total_trades=0,
            calmar=0.0,
            walk_forward_windows=[],
        ))

    strategy = StrategyJSON(
        generation=1,
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%S"),
        market=config.get("stratevo", {}).get("market", "us"),
        stock_codes=[config.get("trading", {}).get("symbol", "XAUUSD")],
        results=results,
    )

    output_dir = _PROJECT_ROOT / "outputs" / "strategies"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "strategy.json"
    output_path.write_text(
        json.dumps(strategy.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info("Generated %d strategies → %s", population, output_path)
    return strategy
