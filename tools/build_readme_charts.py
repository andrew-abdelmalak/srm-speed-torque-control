"""Rebuild light and dark README SVG charts from the SRM validation model.

Runs the deterministic Python SRM validation model (validation/srm_validation.py),
asserts all published key metrics and parity with site/assets/traces.js before
writing any files, and emits light (#ffffff) and dark (#0d1117) SVGs under
docs/figures/.

Usage:
    uv run python tools/build_readme_charts.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from validation import srm_validation as srm  # noqa: E402

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "fg": "#1f2328",
        "muted": "#59636e",
        "grid": "#d0d7de",
        "surface": "#f6f8fa",
        "header_bg": "#eaeef2",
        "blue": "#0969da",
        "red": "#cf222e",
        "green": "#1a7f37",
        "purple": "#8250df",
        "orange": "#bc4c00",
        "ref": "#1f2328",
    },
    "dark": {
        "bg": "#0d1117",
        "fg": "#e6edf3",
        "muted": "#9198a1",
        "grid": "#30363d",
        "surface": "#161b22",
        "header_bg": "#21262d",
        "blue": "#58a6ff",
        "red": "#ff7b72",
        "green": "#3fb950",
        "purple": "#bc8cff",
        "orange": "#ffa657",
        "ref": "#e6edf3",
    },
}


def _apply_theme(theme: dict[str, str], fontsize: float = 9.0) -> None:
    """Configure deterministic Matplotlib styling for a GitHub theme."""
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": fontsize,
            "mathtext.fontset": "dejavusans",
            "text.color": theme["fg"],
            "axes.facecolor": theme["bg"],
            "axes.edgecolor": theme["grid"],
            "axes.labelcolor": theme["fg"],
            "axes.titlesize": fontsize + 0.5,
            "axes.labelsize": fontsize,
            "axes.grid": True,
            "grid.color": theme["grid"],
            "grid.linestyle": "-",
            "grid.linewidth": 0.5,
            "grid.alpha": 0.8,
            "xtick.color": theme["fg"],
            "ytick.color": theme["fg"],
            "xtick.labelsize": fontsize - 0.8,
            "ytick.labelsize": fontsize - 0.8,
            "legend.fontsize": fontsize - 1.0,
            "legend.frameon": True,
            "legend.facecolor": theme["bg"],
            "legend.edgecolor": theme["grid"],
            "legend.framealpha": 0.92,
            "svg.fonttype": "path",
            "svg.hashsalt": "srm-speed-torque-control",
        }
    )


def _save_svg(fig: plt.Figure, out_path: Path, bg: str) -> None:
    """Save a deterministic SVG without embedded timestamps."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        out_path,
        format="svg",
        facecolor=bg,
        edgecolor="none",
        bbox_inches="tight",
        pad_inches=0.14,
        metadata={"Date": None},
    )
    plt.close(fig)
    print(f"  Saved {out_path.relative_to(REPO_ROOT)}")


def _assert_published_numbers(
    all_data: dict[int, dict[str, np.ndarray]],
    all_metrics: dict[int, dict[str, float]],
) -> None:
    """Assert every published README/paper metric and site/assets/traces.js parity."""
    m1 = all_metrics[1]
    assert abs(m1["ss_speed"] - 99.998) < 0.005, f"TC1 ss_speed mismatch: {m1['ss_speed']}"
    assert abs(m1["rise_ms"] - 32.4) < 0.1, f"TC1 rise_ms mismatch: {m1['rise_ms']}"
    assert abs(m1["ss_torque"] - 1.600) < 0.005, f"TC1 ss_torque mismatch: {m1['ss_torque']}"
    assert abs(m1["peak_i"] - 7.269) < 0.005, f"TC1 peak_i mismatch: {m1['peak_i']}"
    assert abs(m1["ripple_rms"] - 0.060) < 0.002, f"TC1 ripple_rms mismatch: {m1['ripple_rms']}"

    m2 = all_metrics[2]
    tc2 = all_data[2]
    ss2 = tc2["t"] > 0.8 * tc2["t"][-1]
    te2_min = float(tc2["Te"][ss2].min())
    te2_max = float(tc2["Te"][ss2].max())
    assert abs(m2["ss_speed"] - 199.999) < 0.005, f"TC2 ss_speed mismatch: {m2['ss_speed']}"
    assert abs(te2_min - 1.37) < 0.02, f"TC2 min steady torque mismatch: {te2_min}"
    assert abs(te2_max - 2.11) < 0.02, f"TC2 max steady torque mismatch: {te2_max}"

    m3 = all_metrics[3]
    assert abs(m3["ss_torque"] - 5.014) < 0.01, f"TC3 ss_torque mismatch: {m3['ss_torque']}"
    assert abs(m3["ss_speed"] - 79.615) < 0.02, f"TC3 ss_speed mismatch: {m3['ss_speed']}"

    tc4 = all_data[4]
    ramp_mask = tc4["t"] <= srm.SPEED_RAMP_TIME
    ramp_err = tc4["w_ref"][ramp_mask] - tc4["omega"][ramp_mask]
    ramp_rmse = float(np.sqrt(np.mean(ramp_err**2)))
    ramp_max = float(np.max(np.abs(ramp_err)))
    assert abs(ramp_rmse - 0.214) < 0.005, f"TC4 ramp RMSE mismatch: {ramp_rmse}"
    assert abs(ramp_max - 1.252) < 0.005, f"TC4 ramp max error mismatch: {ramp_max}"

    m5 = all_metrics[5]
    assert abs(m5["ss_speed"] - 98.995) < 0.01, f"TC5 ss_speed mismatch: {m5['ss_speed']}"

    # Cross-check against site/assets/traces.js if present so README and site match
    traces_js = REPO_ROOT / "site" / "assets" / "traces.js"
    if traces_js.is_file():
        text = traces_js.read_text(encoding="utf-8")
        match = re.search(r"window\.SRM_TRACES=(\{.*\});", text, re.S)
        assert match is not None, "Could not parse window.SRM_TRACES in site/assets/traces.js"
        site_traces = json.loads(match.group(1))
        for tc_num in range(1, 6):
            site_m = site_traces[str(tc_num)]["metrics"]
            for key, site_val in site_m.items():
                val = all_metrics[tc_num][key]
                assert abs(val - site_val) < 1e-3, (
                    f"Site parity mismatch TC{tc_num}.{key}: sim={val} vs site={site_val}"
                )


def _render_operating_envelope(
    all_data: dict[int, dict[str, np.ndarray]],
    out_dir: Path,
) -> None:
    """Render 4-panel operating envelope (TC2-TC5) in light and dark themes."""
    for name, t in THEMES.items():
        _apply_theme(t, fontsize=9.0)
        fig, axes = plt.subplots(
            2,
            2,
            figsize=(8.6, 5.8),
            facecolor=t["bg"],
            constrained_layout=True,
        )

        # (a) TC2 High-speed tracking
        ax = axes[0, 0]
        tc2 = all_data[2]
        ax.plot(tc2["t"], tc2["w_ref"], color=t["ref"], ls="--", lw=1.2, label=r"$\omega^*$")
        ax.plot(tc2["t"], tc2["omega"], color=t["blue"], lw=1.5, label=r"$\omega$")
        ax.set_title("(a) TC2 high-speed tracking (200 rad/s)", loc="left", fontweight="bold")
        ax.set_ylabel("Speed (rad/s)")
        ax.set_xlim(0.0, srm.TSIM)
        ax.set_ylim(-5.0, 222.0)
        ax.legend(loc="lower right")
        ax.text(
            0.46,
            0.24,
            "Settles at 199.999 rad/s\nwith positive steady torque",
            transform=ax.transAxes,
            fontsize=8.0,
            color=t["muted"],
        )

        # (b) TC3 Maximum-load boundary
        ax = axes[0, 1]
        tc3 = all_data[3]
        ax.plot(tc3["t"], tc3["w_ref"], color=t["ref"], ls="--", lw=1.2, label=r"$\omega^*$")
        ax.plot(tc3["t"], tc3["omega"], color=t["red"], lw=1.5, label=r"$\omega$")
        ax.axvline(srm.LOAD_STEP_TIME, color=t["muted"], ls=":", lw=1.0)
        ax.set_title("(b) TC3 maximum-load boundary (5.0 N·m)", loc="left", fontweight="bold")
        ax.set_ylabel("Speed (rad/s)")
        ax.set_xlim(0.0, srm.TSIM)
        ax.set_ylim(-5.0, 112.0)
        ax.legend(loc="lower left")
        ax.text(
            0.42,
            0.24,
            "5.0 N·m step reaches the\ncontroller torque ceiling",
            transform=ax.transAxes,
            fontsize=8.0,
            color=t["muted"],
        )

        # (c) TC4 Ramp tracking
        ax = axes[1, 0]
        tc4 = all_data[4]
        ax.plot(tc4["t"], tc4["w_ref"], color=t["ref"], ls="--", lw=1.2, label=r"$\omega^*$")
        ax.plot(tc4["t"], tc4["omega"], color=t["green"], lw=1.5, label=r"$\omega$")
        ax.set_title("(c) TC4 speed ramp tracking (Kp = 15)", loc="left", fontweight="bold")
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Speed (rad/s)")
        ax.set_xlim(0.0, srm.TSIM)
        ax.set_ylim(-5.0, 112.0)
        ax.legend(loc="lower right")
        ax.text(
            0.40,
            0.24,
            "Ramp RMSE = 0.214 rad/s\nMax abs error = 1.252 rad/s",
            transform=ax.transAxes,
            fontsize=8.0,
            color=t["muted"],
        )

        # (d) TC5 Load-ramp adaptation
        ax = axes[1, 1]
        tc5 = all_data[5]
        ax.plot(tc5["t"], tc5["Te"], color=t["purple"], lw=0.95, alpha=0.92, label=r"$T_e$")
        ax.plot(tc5["t"], tc5["TL"], color=t["ref"], ls="--", lw=1.25, label=r"$T_L$")
        ax.set_title("(d) TC5 load-ramp adaptation (0 to 5 N·m)", loc="left", fontweight="bold")
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Torque (N·m)")
        ax.set_xlim(0.0, srm.TSIM)
        ax.set_ylim(-0.2, 6.2)
        ax.legend(loc="upper left", bbox_to_anchor=(0.08, 0.98))
        ax.text(
            0.34,
            0.14,
            "Torque follows the rising load\nwhile speed holds 98.995 rad/s",
            transform=ax.transAxes,
            fontsize=8.0,
            color=t["muted"],
        )

        _save_svg(fig, out_dir / f"fig-operating-envelope-{name}.svg", t["bg"])


def _render_tc1_baseline(tc1: dict[str, np.ndarray], out_dir: Path) -> None:
    """Render 3-panel TC1 baseline response in light and dark themes."""
    time_s = tc1["t"]
    for name, t in THEMES.items():
        _apply_theme(t, fontsize=9.0)
        fig, axes = plt.subplots(
            3,
            1,
            figsize=(8.0, 6.0),
            sharex=True,
            facecolor=t["bg"],
            constrained_layout=True,
        )

        ax = axes[0]
        ax.plot(time_s, tc1["omega"], color=t["blue"], lw=1.45, label=r"$\omega$")
        ax.plot(time_s, tc1["w_ref"], color=t["red"], ls="--", lw=1.2, label=r"$\omega^*$")
        ax.set_title(
            "(a) Speed response (100 rad/s step, 1.5 N·m load at 0.1 s)",
            loc="left",
            fontweight="bold",
        )
        ax.set_ylabel("Speed (rad/s)")
        ax.set_ylim(-5.0, 122.0)
        ax.legend(loc="lower right", ncol=2)

        ax = axes[1]
        for k, (col, lbl) in enumerate(
            [(t["blue"], r"$i_A$"), (t["orange"], r"$i_B$"), (t["green"], r"$i_C$")]
        ):
            ax.plot(time_s, tc1["currents"][:, k], color=col, alpha=0.88, lw=0.8, label=lbl)
        ax.set_title("(b) Three-phase commutation currents", loc="left", fontweight="bold")
        ax.set_ylabel("Phase current (A)")
        ax.set_ylim(-0.4, 9.2)
        ax.legend(loc="upper right", ncol=3)

        ax = axes[2]
        ax.plot(time_s, tc1["Te"], color=t["purple"], lw=1.05, label=r"$T_e$")
        ax.plot(time_s, tc1["TL"], color=t["ref"], ls="--", lw=1.2, label=r"$T_L$")
        ax.axvline(srm.LOAD_STEP_TIME, color=t["muted"], ls=":", lw=1.0)
        ax.set_title("(c) Electromagnetic torque vs. load step", loc="left", fontweight="bold")
        ax.set_ylabel("Torque (N·m)")
        ax.set_xlabel("Time (s)")
        ax.set_xlim(0.0, srm.TSIM)
        ax.set_ylim(-0.25, srm.T_MAX + 0.65)
        ax.legend(loc="upper right", ncol=2)

        _save_svg(fig, out_dir / f"fig-tc1-{name}.svg", t["bg"])


def _render_validation_summary(
    tc1: dict[str, np.ndarray],
    tc1_metrics: dict[str, float],
    out_dir: Path,
) -> None:
    """Render 2-panel TC1 Simulink vs Python reproducibility summary."""
    ref = srm.SIMULINK_TC1_REF
    spd_pct = abs(tc1_metrics["ss_speed"] - ref["ss_speed"]) / ref["ss_speed"] * 100.0
    rise_diff = abs(tc1_metrics["rise_ms"] - ref["rise_ms"])
    trq_pct = abs(tc1_metrics["ss_torque"] - ref["ss_torque"]) / ref["ss_torque"] * 100.0
    cur_pct = abs(tc1_metrics["peak_i"] - ref["peak_i"]) / ref["peak_i"] * 100.0

    rows = [
        [
            "Speed (rad/s)",
            f"{ref['ss_speed']:.2f}",
            f"{tc1_metrics['ss_speed']:.3f}",
            f"{spd_pct:.2f}%",
        ],
        [
            "Rise time (ms)",
            f"{ref['rise_ms']:.1f}",
            f"{tc1_metrics['rise_ms']:.1f}",
            f"{rise_diff:.1f} ms",
        ],
        [
            "Mean torque (N·m)",
            f"{ref['ss_torque']:.3f}",
            f"{tc1_metrics['ss_torque']:.3f}",
            f"{trq_pct:.2f}%",
        ],
        [
            "Peak current (A)",
            f"{ref['peak_i']:.2f}",
            f"{tc1_metrics['peak_i']:.3f}",
            f"{cur_pct:.2f}%",
        ],
    ]

    time_s = tc1["t"]
    mask = time_s <= 0.12
    sim_rise_s = ref["rise_ms"] / 1e3
    py_rise_s = tc1_metrics["rise_ms"] / 1e3

    for name, t in THEMES.items():
        _apply_theme(t, fontsize=9.0)
        fig, (ax_left, ax_right) = plt.subplots(
            1,
            2,
            figsize=(9.0, 3.8),
            facecolor=t["bg"],
            gridspec_kw={"width_ratios": [0.95, 1.45], "wspace": 0.16},
        )

        ax_left.plot(
            time_s[mask], tc1["omega"][mask], color=t["blue"], lw=1.6, label="Python rerun"
        )
        ax_left.plot(
            time_s[mask], tc1["w_ref"][mask], color=t["ref"], ls="--", lw=1.2, label=r"$\omega^*$"
        )
        ax_left.axvline(sim_rise_s, color=t["orange"], ls=":", lw=1.3)
        ax_left.axvline(py_rise_s, color=t["green"], ls=":", lw=1.3)
        ax_left.text(
            0.044,
            20.0,
            f"Archived Simulink\nrise = {ref['rise_ms']:.1f} ms",
            color=t["orange"],
            fontsize=8.0,
        )
        ax_left.text(
            0.070,
            52.0,
            f"Python rerun\nrise = {tc1_metrics['rise_ms']:.1f} ms",
            color=t["green"],
            fontsize=8.0,
        )
        ax_left.set_title("(a) TC1 speed step response", loc="left", fontweight="bold")
        ax_left.set_xlabel("Time (s)")
        ax_left.set_ylabel("Speed (rad/s)")
        ax_left.set_xlim(0.0, 0.12)
        ax_left.set_ylim(0.0, 112.0)
        ax_left.legend(loc="lower right")

        ax_right.set_facecolor(t["bg"])
        ax_right.axis("off")
        ax_right.set_title(
            "(b) Archived Simulink vs. Python rerun",
            loc="left",
            fontweight="bold",
        )

        table = ax_right.table(
            cellText=rows,
            colLabels=["Metric", "Simulink ref", "Python rerun", r"$\Delta$"],
            colWidths=[0.35, 0.24, 0.25, 0.16],
            cellLoc="center",
            loc="center",
            bbox=[0.0, 0.20, 1.0, 0.72],
        )
        table.auto_set_font_size(False)
        table.set_fontsize(8.0)
        for (row_idx, col_idx), cell in table.get_celld().items():
            cell.set_edgecolor(t["grid"])
            cell.set_linewidth(0.8)
            cell.get_text().set_color(t["fg"])
            if row_idx == 0:
                cell.set_facecolor(t["header_bg"])
                cell.set_text_props(weight="bold")
            else:
                cell.set_facecolor(t["surface"] if row_idx % 2 == 0 else t["bg"])
                if col_idx == 0:
                    cell.set_text_props(ha="left")

        ax_right.text(
            0.0,
            0.03,
            "Simulink values from docs/Validation_Report.pdf;\n"
            "Python values from validation/srm_validation.py rerun.",
            transform=ax_right.transAxes,
            fontsize=7.8,
            color=t["muted"],
        )

        _save_svg(fig, out_dir / f"fig-validation-summary-{name}.svg", t["bg"])


def main(argv: list[str] | None = None) -> None:
    """Run all five test cases, assert metrics, and build README SVGs."""
    parser = argparse.ArgumentParser(description="Build light/dark README SVG charts")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "docs" / "figures",
        help="Output directory for README SVGs (default: docs/figures)",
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
    print("All published key metrics and site/assets/traces.js parity checks passed.")

    _render_operating_envelope(all_data, args.out_dir)
    _render_tc1_baseline(all_data[1], args.out_dir)
    _render_validation_summary(all_data[1], all_metrics[1], args.out_dir)


if __name__ == "__main__":
    main()
