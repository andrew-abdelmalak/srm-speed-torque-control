"""Export deterministic CSV data under paper/data/ for pgfplots figures.

Runs validation/srm_validation.py, asserts all published key numbers before
writing any files, and writes compact, peak-preserving CSV tables sized for
pdflatex without shell-escape.

Usage:
    uv run python tools/export_paper_data.py
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from validation import srm_validation as srm  # noqa: E402


def _assert_published_numbers(
    all_data: dict[int, dict[str, np.ndarray]],
    all_metrics: dict[int, dict[str, float]],
) -> None:
    """Assert published paper metrics before exporting any CSV files."""
    m1 = all_metrics[1]
    assert abs(m1["ss_speed"] - 99.998) < 0.005, f"TC1 ss_speed mismatch: {m1['ss_speed']}"
    assert abs(m1["rise_ms"] - 32.4) < 0.1, f"TC1 rise_ms mismatch: {m1['rise_ms']}"
    assert abs(m1["ss_torque"] - 1.600) < 0.005, f"TC1 ss_torque mismatch: {m1['ss_torque']}"
    assert abs(m1["peak_i"] - 7.269) < 0.005, f"TC1 peak_i mismatch: {m1['peak_i']}"
    assert abs(m1["ripple_rms"] - 0.060) < 0.002, f"TC1 ripple_rms mismatch: {m1['ripple_rms']}"

    m2 = all_metrics[2]
    tc2 = all_data[2]
    ss2 = tc2["t"] > 0.8 * tc2["t"][-1]
    assert abs(m2["ss_speed"] - 199.999) < 0.005
    assert abs(float(tc2["Te"][ss2].min()) - 1.37) < 0.02
    assert abs(float(tc2["Te"][ss2].max()) - 2.11) < 0.02

    m3 = all_metrics[3]
    assert abs(m3["ss_torque"] - 5.014) < 0.01
    assert abs(m3["ss_speed"] - 79.615) < 0.02

    tc4 = all_data[4]
    ramp_mask = tc4["t"] <= srm.SPEED_RAMP_TIME
    ramp_err = tc4["w_ref"][ramp_mask] - tc4["omega"][ramp_mask]
    assert abs(float(np.sqrt(np.mean(ramp_err**2))) - 0.214) < 0.005
    assert abs(float(np.max(np.abs(ramp_err))) - 1.252) < 0.005

    m5 = all_metrics[5]
    assert abs(m5["ss_speed"] - 98.995) < 0.01


def _smooth_indices(t: np.ndarray, dense_end: float = 0.12) -> np.ndarray:
    """Select dense indices over the transient window and coarser indices after."""
    dense = np.where(t <= dense_end)[0][::5]  # 0.5 ms spacing for t <= 0.12 s
    coarse = np.where(t > dense_end)[0][::50]  # 5.0 ms spacing for t > 0.12 s
    return np.unique(np.concatenate([dense, coarse, np.array([len(t) - 1])]))


def _minmax_envelope_indices(y: np.ndarray, bin_size: int) -> np.ndarray:
    """Preserve exact local min and max in every bin in chronological order."""
    n = len(y)
    selected: list[int] = [0]
    for start in range(0, n, bin_size):
        stop = min(start + bin_size, n)
        seg = y[start:stop]
        i_min = start + int(np.argmin(seg))
        i_max = start + int(np.argmax(seg))
        if i_min <= i_max:
            selected.extend([i_min, i_max])
        else:
            selected.extend([i_max, i_min])
    selected.append(n - 1)
    return np.unique(np.array(selected, dtype=int))


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    """Write a comma-separated table with Unix newlines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    print(f"  Wrote {os.path.relpath(path.resolve(), REPO_ROOT)} ({len(rows)} rows)")


def main(argv: list[str] | None = None) -> None:
    """Run TC1-TC5, verify metrics, and write paper/data/*.csv."""
    parser = argparse.ArgumentParser(description="Export paper CSV tables for pgfplots")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "paper" / "data",
        help="Output directory for CSV files (default: paper/data)",
    )
    args = parser.parse_args(argv)

    all_data: dict[int, dict[str, np.ndarray]] = {}
    all_metrics: dict[int, dict[str, float]] = {}
    for tc_num in range(1, 6):
        cfg = srm.TEST_CASES[tc_num]
        data = srm.run(tc_num)
        all_data[tc_num] = data
        all_metrics[tc_num] = srm.compute_metrics(data, float(cfg["w_ref"]))

    _assert_published_numbers(all_data, all_metrics)
    print("All published paper metrics verified.")

    # TC1 speed (full 0..0.5 s)
    tc1 = all_data[1]
    idx = _smooth_indices(tc1["t"], dense_end=0.14)
    _write_csv(
        args.out_dir / "tc1_speed.csv",
        ["t", "omega", "w_ref"],
        [[f"{tc1['t'][i]:.5f}", f"{tc1['omega'][i]:.4f}", f"{tc1['w_ref'][i]:.2f}"] for i in idx],
    )

    # TC1 step window (0..0.12 s for validation summary)
    step_idx = np.where(tc1["t"] <= 0.12005)[0][::5]
    if step_idx[-1] != np.where(tc1["t"] <= 0.12005)[0][-1]:
        step_idx = np.append(step_idx, np.where(tc1["t"] <= 0.12005)[0][-1])
    _write_csv(
        args.out_dir / "tc1_step.csv",
        ["t", "omega", "w_ref"],
        [
            [f"{tc1['t'][i]:.5f}", f"{tc1['omega'][i]:.4f}", f"{tc1['w_ref'][i]:.2f}"]
            for i in step_idx
        ],
    )

    # TC1 phase currents (stride 5 = 0.5 ms + exact global peak index)
    curr_idx = np.arange(0, len(tc1["t"]), 5)
    peak_idx = int(np.argmax(tc1["currents"].max(axis=1)))
    curr_idx = np.unique(np.concatenate([curr_idx, np.array([peak_idx, len(tc1["t"]) - 1])]))
    _write_csv(
        args.out_dir / "tc1_currents.csv",
        ["t", "iA", "iB", "iC"],
        [
            [
                f"{tc1['t'][i]:.5f}",
                f"{tc1['currents'][i, 0]:.4f}",
                f"{tc1['currents'][i, 1]:.4f}",
                f"{tc1['currents'][i, 2]:.4f}",
            ]
            for i in curr_idx
        ],
    )

    # TC1 torque (min/max envelope per 1 ms bin preserves ripple envelope + exact load step)
    te1_idx = _minmax_envelope_indices(tc1["Te"], bin_size=10)
    step_pt = int(np.searchsorted(tc1["t"], srm.LOAD_STEP_TIME))
    te1_idx = np.unique(np.concatenate([te1_idx, np.array([step_pt - 1, step_pt])]))
    _write_csv(
        args.out_dir / "tc1_torque.csv",
        ["t", "Te", "TL"],
        [[f"{tc1['t'][i]:.5f}", f"{tc1['Te'][i]:.4f}", f"{tc1['TL'][i]:.4f}"] for i in te1_idx],
    )

    # TC2, TC3, TC4 speed traces
    for tc_num in (2, 3, 4):
        d = all_data[tc_num]
        s_idx = _smooth_indices(d["t"], dense_end=0.14)
        _write_csv(
            args.out_dir / f"tc{tc_num}_speed.csv",
            ["t", "omega", "w_ref"],
            [[f"{d['t'][i]:.5f}", f"{d['omega'][i]:.4f}", f"{d['w_ref'][i]:.4f}"] for i in s_idx],
        )

    # TC5 torque ramp (min/max envelope per 1 ms bin preserves full ripple envelope)
    tc5 = all_data[5]
    te5_idx = _minmax_envelope_indices(tc5["Te"], bin_size=10)
    _write_csv(
        args.out_dir / "tc5_torque.csv",
        ["t", "Te", "TL"],
        [[f"{tc5['t'][i]:.5f}", f"{tc5['Te'][i]:.4f}", f"{tc5['TL'][i]:.4f}"] for i in te5_idx],
    )


if __name__ == "__main__":
    main()
