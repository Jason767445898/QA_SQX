"""MQL5 compilation checker with cross-platform support."""

from __future__ import annotations

import logging
import platform
import subprocess
from pathlib import Path
from typing import Tuple

logger = logging.getLogger(__name__)


def check_compilation(mq5_path: str, config: dict) -> Tuple[bool, str]:
    """Check if the MQL5 EA compiles successfully.

    Args:
        mq5_path: Absolute path to the .mq5 file.
        config: Full config dict with 'mt5' section and 'skip_compilation'.

    Returns:
        (success: bool, message: str)
    """
    if config.get("skip_compilation", False):
        logger.info("Compilation skipped per config")
        return True, "Compilation skipped (skip_compilation=true)"

    system = platform.system()
    mt5_cfg = config.get("mt5", {})
    metaeditor = mt5_cfg.get("metaeditor_path", {}).get(system.lower())

    if not metaeditor:
        if system == "Darwin":
            return True, "Compilation skipped (MetaEditor not available on macOS)"
        return False, f"No metaeditor_path configured for {system}"

    metaeditor_path = Path(metaeditor)
    if not metaeditor_path.exists():
        return False, f"MetaEditor not found at: {metaeditor}"

    mq5_file = Path(mq5_path)
    if not mq5_file.exists():
        return False, f"MQ5 file not found: {mq5_path}"

    cmd = [
        str(metaeditor_path),
        f"/compile:{mq5_file.resolve()}",
        "/log",
    ]

    logger.info("Compiling: %s", " ".join(cmd))
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=120,
            cwd=str(mq5_file.parent),
        )
    except subprocess.TimeoutExpired:
        return False, "Compilation timed out (120s)"

    log_path = mq5_file.with_suffix(".log")
    if log_path.exists():
        log_content = log_path.read_text(encoding="utf-8", errors="replace")
        if "error" in log_content.lower():
            return False, f"Compilation errors in log:\n{log_content[-500:]}"

    if result.returncode != 0:
        return False, (
            f"Compilation failed (exit code {result.returncode}): "
            f"{result.stderr[-300:]}"
        )

    logger.info("Compilation successful for %s", mq5_path)
    return True, "Compilation successful"
