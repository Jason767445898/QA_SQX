"""DeepSeek LLM translator: StrategyJSON → MQL5 EA code."""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

from openai import OpenAI

from .schemas import StrategyJSON

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_TEMPLATE_DIR = _PROJECT_ROOT / "templates"
logger = logging.getLogger(__name__)

_MAX_RETRIES = 3
_RETRY_DELAY = 2.0


def _load_prompt_template() -> str:
    path = _TEMPLATE_DIR / "prompt_template.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


def _load_mq5_template() -> str:
    path = _TEMPLATE_DIR / "mq5_template.mq5"
    if not path.exists():
        raise FileNotFoundError(f"MQ5 template not found: {path}")
    return path.read_text(encoding="utf-8")


def _extract_mq5_code(response_text: str) -> str:
    """Extract MQL5 code from LLM response, stripping markdown fences."""
    code = response_text.strip()
    if not code:
        return ""

    fence_pattern = r"```(?:mql5|mql4|mq5|cpp|c\+\+)?\s*\n(.*?)```"
    match = re.search(fence_pattern, code, re.DOTALL | re.IGNORECASE)
    if match:
        code = match.group(1).strip()

    if code.startswith("//+") or code.startswith("#property"):
        return code
    if "//+---" in code:
        start = code.index("//+---")
        return code[start:].strip()

    mql_markers = ["#property", "input ", "OnInit", "OnTick", "void On"]
    for marker in mql_markers:
        idx = code.find(marker)
        if idx >= 0:
            return code[idx:].strip()

    return code


def translate_strategy(strategy: StrategyJSON, config: dict) -> str:
    """Translate a GP strategy into MQL5 EA code via DeepSeek API.

    Returns absolute path to generated .mq5 file.
    Raises RuntimeError if all retries fail.
    """
    llm_cfg = config.get("llm", {})
    trading_cfg = config.get("trading", {})

    client = OpenAI(
        api_key=llm_cfg.get("api_key", ""),
        base_url=llm_cfg.get("base_url", "https://api.deepseek.com/v1"),
    )

    strategy_json_str = json.dumps(strategy.to_dict(), indent=2, ensure_ascii=False)
    prompt = _load_prompt_template().format(
        strategy_json=strategy_json_str,
        symbol=trading_cfg.get("symbol", "XAUUSD"),
        timeframe=trading_cfg.get("timeframe", "H1"),
        template_mq5=_load_mq5_template(),
    )

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            logger.info("LLM translation attempt %d/%d", attempt, _MAX_RETRIES)
            response = client.chat.completions.create(
                model=llm_cfg.get("model", "deepseek-chat"),
                messages=[
                    {"role": "system", "content": "You are an expert MQL5 developer. Output ONLY valid MQL5 code."},
                    {"role": "user", "content": prompt},
                ],
                temperature=llm_cfg.get("temperature", 0.3),
                max_tokens=llm_cfg.get("max_tokens", 256000),
            )
            mq5_code = _extract_mq5_code(response.choices[0].message.content or "")
            if not mq5_code:
                raise ValueError("Empty response from LLM")
            if "OnDeinit" not in mq5_code and "void On" not in mq5_code:
                raise ValueError("Incomplete MQ5 output (missing core functions)")
            break
        except Exception as e:
            logger.warning("Attempt %d failed: %s", attempt, e)
            if attempt == _MAX_RETRIES:
                raise RuntimeError(
                    f"LLM translation failed after {_MAX_RETRIES} attempts"
                ) from e
            time.sleep(_RETRY_DELAY)

    output_dir = _PROJECT_ROOT / "outputs" / "ea_files"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    symbol = trading_cfg.get("symbol", "XAUUSD")
    output_path = output_dir / f"EA_{symbol}_{timestamp}.mq5"
    output_path.write_text(mq5_code, encoding="utf-8")
    logger.info("EA file written to %s", output_path)
    return str(output_path.resolve())
