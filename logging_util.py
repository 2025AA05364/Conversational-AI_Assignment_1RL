"""
logging_util.py — Execution logging
Task 5: Structured logging for evaluation and evidence
Group 110 | Variant V03 | AIMLCZG521

get_logger(name)         → standard Python logger under 'servicemate.*'
setup_file_logger(path)  → attach a file handler to the root logger
log_llm_call(...)        → record one LLM call with token + latency data
log_turn(...)            → record one conversation turn

Author: Member 4
"""
from __future__ import annotations

import logging
import os
from typing import Any


_FMT = "%(asctime)s [%(name)s] %(levelname)s: %(message)s"
_DATE_FMT = "%Y-%m-%d %H:%M:%S"


def get_logger(name: str) -> logging.Logger:
    """Return (or create) a logger under the 'servicemate' hierarchy."""
    logger = logging.getLogger(f"servicemate.{name}")
    if not logger.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter(_FMT, datefmt=_DATE_FMT))
        logger.addHandler(h)
    logger.setLevel(logging.INFO)
    return logger


def setup_file_logger(path: str) -> None:
    """
    Attach a file handler to the root 'servicemate' logger.
    Idempotent — won't add a duplicate handler for the same path.
    """
    dirpart = os.path.dirname(path)
    if dirpart:
        os.makedirs(dirpart, exist_ok=True)
    root = logging.getLogger("servicemate")
    abs_path = os.path.abspath(path)
    for h in root.handlers:
        if isinstance(h, logging.FileHandler) and h.baseFilename == abs_path:
            return
    fh = logging.FileHandler(path, mode="w", encoding="utf-8")
    fh.setFormatter(logging.Formatter(_FMT, datefmt=_DATE_FMT))
    root.addHandler(fh)
    root.setLevel(logging.INFO)


def log_llm_call(
    logger: logging.Logger,
    *,
    purpose: str,
    backend: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: float,
) -> None:
    logger.info(
        "llm_call purpose=%s backend=%s prompt_tok=%d completion_tok=%d latency_ms=%.1f",
        purpose, backend, prompt_tokens, completion_tokens, latency_ms,
    )


def log_turn(
    logger: logging.Logger,
    *,
    turn: int,
    user: str,
    reply: str,
    intent: str = "?",
    total_tokens: int = 0,
) -> None:
    logger.info(
        "turn=%d intent=%-20s tokens=%4d  user: %r",
        turn, intent, total_tokens, user[:60],
    )
    logger.info(
        "turn=%d reply: %r",
        turn, reply[:100],
    )


def log_scenario(
    logger: logging.Logger,
    *,
    scenario_id: str,
    category: str,
    react_pass: bool,
    baseline_pass: bool,
    react_tokens: int,
    baseline_tokens: int,
) -> None:
    react_mark    = "PASS" if react_pass    else "FAIL"
    baseline_mark = "PASS" if baseline_pass else "FAIL"
    logger.info(
        "scenario %-8s %-26s  react=%-4s (tok=%4d)  baseline=%-4s (tok=%4d)",
        scenario_id, category,
        react_mark, react_tokens,
        baseline_mark, baseline_tokens,
    )
