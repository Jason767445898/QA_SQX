"""MT5 HTML report parser (UTF-16 LE, Chinese labels)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import List, Tuple

from bs4 import BeautifulSoup

from .schemas import EquityPoint, ReportKPI

_KPI_LABEL_MAP = {
    "盈利因子": "profit_factor",
    "夏普比率": "sharpe_ratio",
    "预期收益": "expected_payoff",
    "最大净值亏损": "max_drawdown",
    "采收率": "recovery_factor",
    "交易总计": "total_trades",
    "胜率": "win_rate",
    "毛利": "gross_profit",
    "毛损": "gross_loss",
}

# Number-ish pattern after stripping spaces/commas/nbsp.
_RE_NUMERIC_CELL = re.compile(r"^[-]?[\d\s,\xa0]+\.?\d*$")


def _decode_html(filepath: str) -> str:
    """Decode UTF-16 LE HTML to UTF-8 string.

    Tries ``iconv`` first (fast C implementation).  Falls back to a pure-Python
    decode that handles the BOM.
    """
    try:
        result = subprocess.run(
            ["iconv", "-f", "UTF-16LE", "-t", "UTF-8", filepath],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            return _decode_python(filepath)
        return result.stdout
    except FileNotFoundError:
        return _decode_python(filepath)


def _decode_python(filepath: str) -> str:
    raw = Path(filepath).read_bytes()
    if raw[:2] == b"\xff\xfe":
        return raw[2:].decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


def _extract_kpi(soup: BeautifulSoup) -> ReportKPI:
    """Extract KPI values by matching Chinese labels in table rows.

    Labels may be followed by a trailing colon (e.g. ``盈利因子:``), so
    the colon is stripped before looking them up in ``_KPI_LABEL_MAP``.
    """
    kpi = ReportKPI()
    raw_values: dict[str, str] = {}

    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        for i, cell in enumerate(cells):
            text = cell.get_text(strip=True).rstrip(":")
            if text in _KPI_LABEL_MAP:
                next_cell = cells[i + 1] if i + 1 < len(cells) else None
                if next_cell:
                    raw_values[_KPI_LABEL_MAP[text]] = next_cell.get_text(strip=True)

    def _parse_num(val: str) -> float:
        val = val.replace(",", "").replace(" ", "").replace("\xa0", "")
        match = re.search(r"[-]?\d+\.?\d*", val)
        return float(match.group()) if match else 0.0

    def _parse_pct(val: str) -> float:
        match = re.search(r"(\d+\.?\d*)\s*%", val)
        if match:
            return float(match.group(1))
        return _parse_num(val)

    if "profit_factor" in raw_values:
        kpi.profit_factor = _parse_num(raw_values["profit_factor"])
    if "sharpe_ratio" in raw_values:
        kpi.sharpe_ratio = _parse_num(raw_values["sharpe_ratio"])
    if "expected_payoff" in raw_values:
        kpi.expected_payoff = _parse_num(raw_values["expected_payoff"])
    if "max_drawdown" in raw_values:
        dd_val = raw_values["max_drawdown"]
        kpi.max_drawdown = _parse_num(dd_val)
        pct_match = re.search(r"\((\d+\.?\d*)\s*%\)", dd_val)
        if pct_match:
            kpi.max_drawdown_pct = float(pct_match.group(1))
    if "recovery_factor" in raw_values:
        kpi.recovery_factor = _parse_num(raw_values["recovery_factor"])
    if "total_trades" in raw_values:
        kpi.total_trades = int(_parse_num(raw_values["total_trades"]))
    if "win_rate" in raw_values:
        kpi.win_rate = _parse_pct(raw_values["win_rate"])
    if "gross_profit" in raw_values:
        kpi.gross_profit = _parse_num(raw_values["gross_profit"])
    if "gross_loss" in raw_values:
        kpi.gross_loss = abs(_parse_num(raw_values["gross_loss"]))

    return kpi


def _extract_equity(soup: BeautifulSoup) -> List[EquityPoint]:
    """Extract equity curve from the deal-records (成交) table.

    The deal table has 13 columns; the balance column (结余) is at index 11
    and the profit column (盈利) is at index 10.  Rows from other tables
    (e.g. the orders table with 11 cells) are ignored by the cell-count gate.
    """
    points: List[EquityPoint] = []

    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) < 12:
            continue

        balance_text = cells[11].get_text(strip=True)
        if not _RE_NUMERIC_CELL.match(balance_text):
            continue

        balance = float(balance_text.replace(" ", "").replace(",", "").replace("\xa0", ""))

        profit_text = cells[10].get_text(strip=True)
        profit_cleaned = profit_text.replace(" ", "").replace(",", "").replace("\xa0", "")
        try:
            profit = float(profit_cleaned)
        except ValueError:
            profit = 0.0

        time_str = cells[0].get_text(strip=True)
        points.append(EquityPoint(time=time_str, balance=balance, profit=profit))

    return points


def parse_mt5_report(html_path: str) -> Tuple[ReportKPI, List[EquityPoint]]:
    """Parse an MT5 strategy tester HTML report.

    Args:
        html_path: Path to the UTF-16 LE encoded HTML report file.

    Returns:
        (ReportKPI, list of EquityPoint)
    """
    path = Path(html_path)
    if not path.exists():
        raise FileNotFoundError(f"Report not found: {html_path}")

    html_content = _decode_html(str(path))
    soup = BeautifulSoup(html_content, "html.parser")

    kpi = _extract_kpi(soup)
    equity = _extract_equity(soup)

    if kpi.total_trades == 0 and not equity:
        raise ValueError(f"Could not extract data from report: {html_path}")

    return kpi, equity
