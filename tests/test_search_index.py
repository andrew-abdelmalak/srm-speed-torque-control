"""Quality of "Ask the paper": the top three passages must hold the answer."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
pytest.importorskip("onnxruntime")
sys.path.insert(0, str(REPO / "scripts"))
from build_search_index import Embedder, embed_text, load_vectors, rank  # noqa: E402

# (question, acceptable PDF pages holding the answer, regex an answering passage matches)
QUESTIONS: list[tuple[str, set[int], str]] = [
    (
        "What are the motor parameters and DC bus voltage?",
        {1, 2},
        r"150\s*mH.*300\s*V|300\s*V",
    ),
    (
        "When does the switched reluctance motor produce positive motoring torque?",
        {1, 2},
        r"dL/dθ\s*>\s*0|dLk/dθ\s*>\s*0",
    ),
    (
        "What are the nominal PI speed controller gains and torque clamp?",
        {2},
        r"Kp\s*=\s*0\.5.*Ki\s*=\s*10|Tmax\s*=\s*5",
    ),
    (
        "What is the current limit and hysteresis band?",
        {2},
        r"15\s*A.*0\.1\s*A|Δ\s*i\s*=\s*0\.1",
    ),
    (
        "What is the role of the asymmetric half-bridge converter?",
        {2},
        r"freewheeling|active demagnetization",
    ),
    (
        "Why was the cubic torque sharing function chosen over a linear law?",
        {1, 2, 4},
        r"zero[- ]slope|zero boundary slopes|f'\(0\)\s*=\s*f'\(1\)\s*=\s*0",
    ),
    (
        "What are the simulation time step and firing angles?",
        {2},
        r"10\s*µs.*38°|38°.*10°",
    ),
    (
        "What are the baseline TC1 speed and torque results?",
        {2, 3},
        r"99\.998.*1\.600|32\.4\s*ms",
    ),
    (
        "Does the drive still hold positive torque at double the nominal speed?",
        {3},
        r"199\.999|1\.37.*2\.11",
    ),
    (
        "What happens when a 5 N m load step hits the motor?",
        {3},
        r"79\.6|torque clamp",
    ),
    (
        "How was the speed loop retuned to track a ramp?",
        {3},
        r"0\.214|1\.25",
    ),
    (
        "How does phase current change when the load ramps up?",
        {3},
        r"4\.5\s*A.*7\.2\s*A|98\.995",
    ),
    (
        "How closely does the Python rerun match the archived Simulink TC1 metrics?",
        {3},
        r"0\.06%.*0\.09%.*0\.82%",
    ),
    (
        "Why is the Python startup slower than Simulink?",
        {3},
        r"Runge.Kutta.*forward Euler|3\.0\s*ms",
    ),
    (
        "Why does torque ripple differ between Simulink and the Python mirror?",
        {3},
        r"0\.337.*0\.060|inductance gradient",
    ),
    (
        "What are the main limitations of the SRM model and study?",
        {4},
        r"magnetic saturation|firing angles are fixed|time-series arrays",
    ),
    (
        "Which files in the repository contain the Simulink model and Python validation script?",
        {2},
        r"SRM_Project\.slx|srm_validation\.py",
    ),
    (
        "What future extensions does the paper suggest for the SRM drive?",
        {4},
        r"firing-angle scheduling|hardware implementation",
    ),
]
MIN_HIT_RATE = 0.75


@pytest.fixture(scope="module")
def setup():
    index = json.loads((REPO / "site" / "search-index.json").read_text(encoding="utf-8"))
    return index, load_vectors(index), Embedder()


def test_index_shape(setup) -> None:
    index, vectors, _ = setup
    assert vectors.shape == (len(index["passages"]), 384)
    assert {p["doc"] for p in index["passages"]} == {"SRM_Speed_Torque_Control_Paper.pdf"}


def test_index_excludes_front_matter_and_references(setup) -> None:
    """Author affiliations, emails, and bibliography entries must not appear in passages."""
    index, _, _ = setup
    joined = "\n".join(p["text"] for p in index["passages"])
    assert "@" not in joined
    assert "Lawrenson" not in joined
    assert "Schramm" not in joined
    assert "IEEEauthorblock" not in joined


def test_index_matches_the_model(setup) -> None:
    """A stale or hand-edited index fails: stored vectors must match fresh embeddings."""
    index, vectors, embed = setup
    for i in (0, len(index["passages"]) // 2, len(index["passages"]) - 1):
        p = index["passages"][i]
        fresh = embed([embed_text(p)])[0]
        assert float(fresh @ vectors[i]) > 0.97, p["section"]


def test_hit_at_3(setup) -> None:
    index, vectors, embed = setup
    items = index["passages"]
    queries = embed([q for q, _, _ in QUESTIONS])
    misses: list[str] = []
    for (question, pages, needle), query in zip(QUESTIONS, queries, strict=True):
        top = [items[i] for i in rank(question, query, items, vectors)[:3]]
        hit = any(p["page"] in pages and re.search(needle, p["text"], re.IGNORECASE) for p in top)
        if not hit:
            misses.append(question)
    rate = 1 - len(misses) / len(QUESTIONS)
    print(f"hit@3 = {len(QUESTIONS) - len(misses)}/{len(QUESTIONS)} ({rate:.2%}); missed: {misses}")
    assert rate >= MIN_HIT_RATE, misses
