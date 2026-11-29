"""Origin / OriginPro ready tab-delimited (.txt) data exporters for BET plots.

Each exported .txt file uses standard 3-line Origin ASCII column headers
(Row 1: Long Name, Row 2: Units, Row 3: Comments) followed by tab-delimited
numeric data so dragging-and-dropping into Origin automatically populates
column titles, units, and comments.
"""

from __future__ import annotations

import numpy as np

from plugins.bet_analysis.engine import BetAnalysisSummary, BetRegionResult

PLOT_KEYS = ("isotherm", "rouquerol", "bet_fit", "candidates")

PLOT_TITLES_ZH: dict[str, str] = {
    "isotherm": "1_吸附等温线",
    "rouquerol": "2_Rouquerol曲线",
    "bet_fit": "3_BET线性拟合",
    "candidates": "4_合格候选区分布",
}


def _fmt(val: float | None) -> str:
    if val is None or not np.isfinite(val):
        return ""
    return f"{val:.8g}"


def build_origin_txt(
    plot_key: str,
    summary: BetAnalysisSummary,
    active_region: BetRegionResult | None,
    sample_name: str = "",
) -> str:
    """Build tab-delimited Origin-ready .txt content for one of the 4 BET plots."""
    if plot_key == "isotherm":
        return _build_isotherm_txt(summary, active_region, sample_name)
    if plot_key == "rouquerol":
        return _build_rouquerol_txt(summary, active_region, sample_name)
    if plot_key == "bet_fit":
        return _build_bet_fit_txt(summary, active_region, sample_name)
    if plot_key == "candidates":
        return _build_candidates_txt(summary, active_region, sample_name)
    raise ValueError(f"Unknown plot_key: {plot_key}")


def _build_isotherm_txt(
    s: BetAnalysisSummary, r: BetRegionResult | None, sample_name: str
) -> str:
    unit = s.config.quantity_unit
    nm_comment = f"nm = {r.nm_display_unit:.3f} {unit}" if (r and np.isfinite(r.nm_display_unit)) else ""
    lines = [
        "Relative Pressure\tQuantity Adsorbed\tSelected BET P/P0\tSelected BET Quantity\tMonolayer nm",
        f"p/p0\t{unit}\tp/p0\t{unit}\t{unit}",
        f"{sample_name}\t吸附分支\t选定线性区\t选定线性区\t{nm_comment}",
    ]
    for idx in range(len(s.p_rel)):
        in_win = r is not None and (r.start_idx <= idx <= r.end_idx)
        sel_p = _fmt(float(s.p_rel[idx])) if in_win else ""
        sel_q = _fmt(float(s.n_display[idx])) if in_win else ""
        nm_val = _fmt(r.nm_display_unit) if (r is not None and np.isfinite(r.nm_display_unit)) else ""
        lines.append(
            f"{_fmt(float(s.p_rel[idx]))}\t{_fmt(float(s.n_display[idx]))}\t{sel_p}\t{sel_q}\t{nm_val}"
        )
    return "\n".join(lines) + "\n"


def _build_rouquerol_txt(
    s: BetAnalysisSummary, r: BetRegionResult | None, sample_name: str
) -> str:
    win_comment = f"[{r.p_min:.4g}, {r.p_max:.4g}]" if r else ""
    lines = [
        "Relative Pressure\tRouquerol Transform\tSelected P/P0\tSelected Rouquerol",
        "p/p0\tmmol/g\tp/p0\tmmol/g",
        f"{sample_name}\tn*(1 - p/p0)\t单调递增选区 {win_comment}\t单调递增选区",
    ]
    for idx in range(len(s.p_rel)):
        in_win = r is not None and (r.start_idx <= idx <= r.end_idx)
        sel_p = _fmt(float(s.p_rel[idx])) if in_win else ""
        sel_rq = _fmt(float(s.rouquerol_y[idx])) if in_win else ""
        lines.append(
            f"{_fmt(float(s.p_rel[idx]))}\t{_fmt(float(s.rouquerol_y[idx]))}\t{sel_p}\t{sel_rq}"
        )
    return "\n".join(lines) + "\n"


def _build_bet_fit_txt(
    s: BetAnalysisSummary, r: BetRegionResult | None, sample_name: str
) -> str:
    if r is None or not np.isfinite(r.slope):
        return (
            "Relative Pressure\tExperimental BET Y\tFitted BET Line Y\n"
            "p/p0\tg/mmol\tg/mmol\n"
            f"{sample_name}\t无有效拟合\t无有效拟合\n"
        )
    fit_note = f"Slope={r.slope:.6g}, Intercept={r.intercept:.6g}, R2={r.r_squared:.6f}"
    area_note = f"BET={r.bet_area_m2_g:.2f} m2/g, C={r.c_constant:.2f}"
    lines = [
        "Relative Pressure\tExperimental BET Y\tFitted BET Line Y",
        "p/p0\tg/mmol\tg/mmol",
        f"{sample_name} ({area_note})\t(p/p0)/[n(1-p/p0)]\t{fit_note}",
    ]
    for idx in range(r.start_idx, r.end_idx + 1):
        px = float(s.p_rel[idx])
        ey = float(s.bet_y[idx])
        fy = r.slope * px + r.intercept
        lines.append(f"{_fmt(px)}\t{_fmt(ey)}\t{_fmt(fy)}")
    return "\n".join(lines) + "\n"


def _build_candidates_txt(
    s: BetAnalysisSummary, r: BetRegionResult | None, sample_name: str
) -> str:
    lines = [
        "BET Surface Area\tP(nm) Rel Error\tActive BET Area\tActive Error\tP_min\tP_max\tPoints\tR_squared\tC_Constant",
        "m2/g\t%\tm2/g\t%\tp/p0\tp/p0\t-\t-\t-",
        f"{sample_name}\t全部合格候选区\t当前选中区间\t当前选中区间\t起点压力\t终点压力\t点数\t线性相关系数\tBET常数C",
    ]
    for reg in s.valid_regions:
        is_active = (
            r is not None
            and reg.start_idx == r.start_idx
            and reg.end_idx == r.end_idx
        )
        act_a = _fmt(reg.bet_area_m2_g) if is_active else ""
        act_e = _fmt(reg.p_nm_error_pct) if is_active else ""
        lines.append(
            "\t".join(
                [
                    _fmt(reg.bet_area_m2_g),
                    _fmt(reg.p_nm_error_pct),
                    act_a,
                    act_e,
                    _fmt(reg.p_min),
                    _fmt(reg.p_max),
                    str(reg.num_points),
                    f"{reg.r_squared:.6f}",
                    _fmt(reg.c_constant),
                ]
            )
        )
    return "\n".join(lines) + "\n"
