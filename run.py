#!/usr/bin/env python3
"""Launch AutoStrategyPipeline from project root."""
import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from auto_strategy_pipeline.main import main

if __name__ == "__main__":
    main()
