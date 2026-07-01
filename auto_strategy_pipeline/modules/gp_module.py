"""Stratevo GP evolution subprocess wrapper."""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from .schemas import StrategyDNA, StrategyJSON, StrategyResult, WalkForwardWindow

logger = logging.getLogger(__name__)


def _extract_dna(data: dict) -> StrategyDNA:
    """Extract StrategyDNA from a raw result dictionary."""
    dna = StrategyDNA()
    known_fields = {f.name for f in StrategyDNA.__dataclass_fields__.values()} - {"extra"}
    for key, value in data.items():
        if key in known_fields:
            setattr(dna, key, value)
        elif key.startswith("w_") or "threshold" in key.lower():
            dna.extra[key] = value
    return dna


def _parse_latest_json(filepath: Path) -> StrategyJSON:
    """Parse Stratevo latest.json into StrategyJSON."""
    raw = json.loads(filepath.read_text(encoding="utf-8"))
    results = []
    for entry in raw.get("results", []):
        dna_data = entry.get("dna", {})
        wf_windows = []
        for wf in entry.get("walk_forward_windows", []):
            wf_windows.append(WalkForwardWindow(
                oos_fitness=float(wf.get("oos_fitness", 0)),
                oos_sharpe=float(wf.get("oos_sharpe", 0)),
                oos_return=float(wf.get("oos_return", 0)),
                oos_maxdd=float(wf.get("oos_maxdd", 0)),
            ))
        results.append(StrategyResult(
            dna=_extract_dna(dna_data),
            annual_return=float(entry.get("annual_return", 0)),
            max_drawdown=float(entry.get("max_drawdown", 0)),
            sharpe=float(entry.get("sharpe", 0)),
            win_rate=float(entry.get("win_rate", 0)),
            profit_factor=float(entry.get("profit_factor", 0)),
            fitness=float(entry.get("fitness", 0)),
            total_trades=int(entry.get("total_trades", 0)),
            calmar=float(entry.get("calmar", 0)),
            walk_forward_windows=wf_windows,
        ))
    return StrategyJSON(
        generation=int(raw.get("generation", 0)),
        timestamp=raw.get("timestamp", ""),
        market=raw.get("market", "us"),
        stock_codes=raw.get("stock_codes", []),
        results=results,
    )


def run_gp_evolution(config: dict) -> StrategyJSON:
    """Execute Stratevo GP evolution and return parsed strategy.

    Args:
        config: Full config dict with 'stratevo' section.

    Returns:
        StrategyJSON with the best strategy result.

    Raises:
        FileNotFoundError: If latest.json is not found after evolution.
        subprocess.CalledProcessError: If stratevo command fails.
    """
    sc = config.get("stratevo", {})
    cmd = [
        sc.get("cmd", "stratevo"),
        "evolve",
        "--market", sc.get("market", "us"),
        "--generations", str(sc.get("generations", 50)),
        "--results-dir", sc.get("results_dir", "evolution_results"),
    ]
    if sc.get("demo", True):
        cmd.append("--demo")

    logger.info("Running: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        logger.error("Stratevo stderr: %s", result.stderr)
        raise subprocess.CalledProcessError(result.returncode, cmd, result.stderr)

    results_dir = Path(sc.get("results_dir", "evolution_results"))
    latest_file = results_dir / "latest.json"
    if not latest_file.exists():
        raise FileNotFoundError(f"Expected output not found: {latest_file}")

    strategy = _parse_latest_json(latest_file)

    output_dir = Path("outputs/strategies")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "strategy.json"
    output_path.write_text(
        json.dumps(strategy.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info("Strategy saved to %s", output_path)
    return strategy
