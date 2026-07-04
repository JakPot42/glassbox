"""config.py — all tunable constants. No logic. Same convention as every
other project in the portfolio (cfius_screener, ghosttrace, etc.)."""
from __future__ import annotations

import os

DEMO_MODE = os.getenv("DEMO_MODE", "True").lower() in ("1", "true", "yes")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = "claude-haiku-4-5-20251001"

# Structured extraction layer
EXTRACTION_MAX_TOKENS = 1024
EXTRACTION_MAX_REPAIR_ATTEMPTS = 2  # total attempts = 1 initial + this many repairs
