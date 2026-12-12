"""The production ProofScore rubric applied to observed project signals.

Weights are explicit and bounded by dimension. They are a consistent review aid,
not fitted estimates of hiring outcomes; such claims require human-labelled data.
"""
from __future__ import annotations

import math

from .features import DIM_KEYS


def sat(value: float, scale: float) -> float:
    """Diminishing-return curve so raw project size cannot grow a score forever."""
    return 1.0 - math.exp(-max(value, 0.0) / scale)


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def score_fractions(raw: dict) -> dict[str, float]:
    """Return a 0..1 rubric fraction per score dimension."""
    analysed = raw["analysed_fraction"]
    has_code = raw["file_count"] > 0
    portfolio = sat(raw["portfolio_words"], 700)
    relevance = (0.10 + 0.42 * raw["field_overlap"] + 0.22 * raw["lang_field_match"]
                 + 0.14 * raw["skill_overlap"] + 0.12 * sat(raw["desc_len"], 300))
    relevance *= 0.35 + 0.65 * analysed
    technical_quality = (0.25 * sat(raw["source_files"], 25) + 0.15 * min(1, raw["language_count"] / 3)
                         + 0.15 * sat(raw["dir_count"], 10) + 0.12 * raw["has_manifest"]
                         + 0.15 * sat(raw["commits"], 60) + 0.08 * raw["has_ci"] + 0.10 * raw["has_docker"])
    complexity = (0.35 * sat(raw["source_files"], 60) + 0.20 * sat(raw["size_kb"], 2000)
                  + 0.20 * sat(raw["dir_count"], 25) + 0.15 * min(1, raw["language_count"] / 4)
                  + 0.10 * sat(raw["span_days"], 180))
    code_quality = (0.30 * raw["has_linter"] + 0.25 * min(1, raw["test_ratio"] / 0.3)
                    + 0.15 * raw["has_gitignore"] + 0.15 * sat(raw["max_depth"], 3)
                    + 0.15 * raw["has_ci"])
    documentation = (0.30 * sat(raw["readme_len"], 2500) + 0.15 * sat(raw["readme_headings"], 8)
                     + 0.15 * sat(raw["readme_code_blocks"], 4) + 0.10 * raw["readme_install"]
                     + 0.10 * raw["readme_usage"] + 0.10 * raw["readme_arch"] + 0.10 * raw["has_docs_dir"])
    documentation = max(documentation, 0.5 * portfolio) if not has_code else documentation + 0.1 * portfolio
    testing = (0.50 * min(1, raw["test_ratio"] / 0.3) + 0.20 * sat(raw["test_files"], 8)
               + 0.15 * raw["has_test_dir"] + 0.15 * raw["has_ci"])
    impact = (0.25 * sat(raw["stars"], 30) + 0.10 * sat(raw["forks"], 10)
              + 0.20 * raw["has_homepage"] + 0.15 * raw["recency"] + 0.10 * portfolio
              + 0.10 * min(1, raw["cert_known_issuer"] / 2)
              + 0.10 * min(1, raw["cert_verifiable"] / 2))
    values = dict(zip(DIM_KEYS, (relevance, technical_quality, complexity, code_quality,
                                documentation, testing, impact)))
    return {key: _clamp(value) for key, value in values.items()}
