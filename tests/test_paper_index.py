"""The paper's search passages come from its LaTeX source; the committed index must match."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import paper_latex  # noqa: E402


def test_paper_passages_match_the_latex() -> None:
    """A stale index fails: rebuild it with scripts/build_search_index.py after editing main.tex."""
    index = json.loads((REPO / "site" / "search-index.json").read_text(encoding="utf-8"))
    stored = [
        (p["section"], p["text"])
        for p in index["passages"]
        if p["doc"] == "SRM_Speed_Torque_Control_Paper.pdf"
    ]
    assert stored == [(p["section"], p["text"]) for p in paper_latex.passages()]


def test_every_section_is_labelled_like_the_pdf() -> None:
    sections = {p["section"] for p in paper_latex.passages()}
    assert {
        "Abstract",
        "I. Introduction",
        "II-A. Machine Model",
        "II-B. Controller Stack",
        "II-C. Why the Cubic TSF Was Chosen",
        "III. Simulation Setup and Evidence Sources",
        "IV-A. Representative Baseline Case",
        "IV-B. Operating Envelope",
        "V. Independent Reproducibility Check",
        "VI. Discussion and Limitations",
        "VII. Conclusion",
    } <= sections
