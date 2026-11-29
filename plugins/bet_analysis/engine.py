"""Original BET Specific Surface Area & Rouquerol-Osterrieth Consistency Engine.

Implements the BET equation and the 5 Rouquerol/BETSI consistency criteria from
first principles using pure NumPy, including Fritsch–Carlson monotonic cubic
Hermite interpolation (PCHIP) + exact bisection root-finding so ultra-microporous
isotherms with large pressure steps around the knee are evaluated accurately:
  C1: Positive BET constant (C > 0, slope > 0, intercept > 0)
  C2: Rouquerol monotonicity — n*(1 - p/p0) and linear BET y increase monotonically
  C3: Monolayer loading pressure p_interp(nm) lies within [p_i, p_j]
  C4: Relative error |p_calc(nm) - p_interp(nm)| / p_interp(nm) <= tolerance (default 20%)
  C5: R^2 >= min_r2 and region ends at the highest valid Rouquerol knee when optimal
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

AVOGADRO = 6.02214076e23
STP_MOLAR_VOLUME_CM3_PER_MMOL = 22.414

ADSORBATE_CROSS_SECTIONS_NM2: dict[str, float] = {
    "N2 (77 K)": 0.162,
    "Ar (87 K)": 0.142,
    "CO2 (273 K)": 0.170,
    "Kr (77 K)": 0.202,
    "H2O (298 K)": 0.125,
}

QUANTITY_TO_MMOL_PER_G: dict[str, float] = {
    "cm3/g": 1.0 / STP_MOLAR_VOLUME_CM3_PER_MMOL,
    "mmol/g": 1.0,
    "mol/g": 1000.0,
}


@dataclass(frozen=True)
class BetCriteriaConfig:
    """Configurable parameters for Rouquerol-Osterrieth screening."""

    adsorbate_area_nm2: float = 0.162
    quantity_unit: str = "cm3/g"
    min_points: int = 10
    min_r2: float = 0.995
    max_p_rel: float = 0.50
    max_nm_p_error_pct: float = 20.0
    max_endpoint_error_pct: float = 20.0
    enforce_c1_positive_c: bool = True
    enforce_c2_monotonic: bool = True
    enforce_c3_nm_in_range: bool = True
    enforce_c4_p_agreement: bool = True
    enforce_c5_r2_and_endpoint: bool = True


@dataclass(frozen=True)
class BetRegionResult:
    """BET fit and diagnostic metrics for one candidate linear window [start_idx, end_idx]."""

    start_idx: int
    end_idx: int
    num_points: int
    p_min: float
    p_max: float
    slope: float
    intercept: float
    r_squared: float
    c_constant: float
    nm_mmol_g: float
    nm_display_unit: float
    bet_area_m2_g: float
    p_nm_calc: float
    p_nm_interp: float | None
    p_nm_error_pct: float | None
    endpoint_error_pct: float | None
    pass_c1: bool
    pass_c2: bool
    pass_c3: bool
    pass_c4: bool
    pass_c5: bool

    @property
    def passes_all_enabled(self) -> bool:
        return self.pass_c1 and self.pass_c2 and self.pass_c3 and self.pass_c4 and self.pass_c5


@dataclass(frozen=True)
class BetAnalysisSummary:
    """Complete BET screening output for an isotherm."""

    p_rel: np.ndarray
    n_display: np.ndarray
    n_mmol_g: np.ndarray
    rouquerol_y: np.ndarray  # n * (1 - p/p0)
    bet_y: np.ndarray  # (p/p0) / (n * (1 - p/p0))
    knee_idx: int
    valid_regions: list[BetRegionResult]
    optimal_region: BetRegionResult | None
    total_evaluated: int
    config: BetCriteriaConfig


def _compute_pchip_slopes(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Compute Fritsch–Carlson shape-preserving monotonic cubic Hermite derivatives."""
    n = len(x)
    h = np.diff(x)
    delta = np.diff(y) / np.maximum(h, 1e-30)
    d = np.zeros(n, dtype=float)
    if n == 2:
        d[:] = delta[0]
        return h, d

    for k in range(1, n - 1):
        if delta[k - 1] * delta[k] > 0.0:
            w1 = 2.0 * h[k] + h[k - 1]
            w2 = h[k] + 2.0 * h[k - 1]
            d[k] = (w1 + w2) / (w1 / delta[k - 1] + w2 / delta[k])
        else:
            d[k] = 0.0

    # Non-centered shape-preserving three-point endpoint formulas
    d0 = ((2.0 * h[0] + h[1]) * delta[0] - h[0] * delta[1]) / (h[0] + h[1])
    if d0 * delta[0] <= 0.0:
        d0 = 0.0
    elif abs(d0) > 3.0 * abs(delta[0]):
        d0 = 3.0 * delta[0]
    d[0] = d0

    dn = ((2.0 * h[-1] + h[-2]) * delta[-1] - h[-1] * delta[-2]) / (h[-1] + h[-2])
    if dn * delta[-1] <= 0.0:
        dn = 0.0
    elif abs(dn) > 3.0 * abs(delta[-1]):
        dn = 3.0 * delta[-1]
    d[-1] = dn

    return h, d


def _interp_x_at_n_pchip(
    p_rel: np.ndarray,
    n_vals: np.ndarray,
    pchip_h: np.ndarray,
    pchip_d: np.ndarray,
    target_n: float,
) -> float | None:
    """Invert monotonic PCHIP curve n(p/p0) = target_n via exact bisection."""
    if not np.isfinite(target_n):
        return None
    if target_n < float(np.min(n_vals)) or target_n > float(np.max(n_vals)):
        return None

    for k in range(len(n_vals) - 1):
        n0, n1 = float(n_vals[k]), float(n_vals[k + 1])
        if (n0 <= target_n <= n1) or (n1 <= target_n <= n0):
            if abs(n1 - n0) < 1e-15:
                return float(p_rel[k])
            hk = float(pchip_h[k])
            dk = float(pchip_d[k])
            dk1 = float(pchip_d[k + 1])
            increasing = n1 >= n0
            lo, hi = 0.0, 1.0
            for _ in range(36):
                t = 0.5 * (lo + hi)
                one_minus_t = 1.0 - t
                val = (
                    (1.0 + 2.0 * t) * one_minus_t * one_minus_t * n0
                    + t * one_minus_t * one_minus_t * hk * dk
                    + t * t * (3.0 - 2.0 * t) * n1
                    + t * t * (t - 1.0) * hk * dk1
                )
                if (val < target_n) == increasing:
                    lo = t
                else:
                    hi = t
            return float(p_rel[k] + 0.5 * (lo + hi) * hk)
    return None


def _find_rouquerol_knee(rouquerol_y: np.ndarray) -> int:
    """Index of the first local maximum where n*(1 - p/p0) stops increasing."""
    diffs = np.diff(rouquerol_y)
    drops = np.where(diffs < 0.0)[0]
    if len(drops) > 0:
        return int(drops[0])
    return len(rouquerol_y) - 1


def evaluate_bet_window(
    p_rel: np.ndarray,
    n_mmol: np.ndarray,
    n_display: np.ndarray,
    rouquerol_y: np.ndarray,
    bet_y: np.ndarray,
    start_idx: int,
    end_idx: int,
    config: BetCriteriaConfig,
    pchip_hd: tuple[np.ndarray, np.ndarray] | None = None,
) -> BetRegionResult:
    """Compute BET linear regression and all 5 Rouquerol criteria on [start_idx, end_idx]."""
    xs = p_rel[start_idx : end_idx + 1]
    ys = bet_y[start_idx : end_idx + 1]
    ns = n_mmol[start_idx : end_idx + 1]
    rs = rouquerol_y[start_idx : end_idx + 1]
    count = len(xs)

    x_mean = float(np.mean(xs))
    y_mean = float(np.mean(ys))
    dx = xs - x_mean
    dy = ys - y_mean
    ss_xx = float(np.dot(dx, dx))
    ss_yy = float(np.dot(dy, dy))
    ss_xy = float(np.dot(dx, dy))

    if ss_xx <= 1e-30:
        slope = 0.0
        intercept = y_mean
        r2 = 0.0
    else:
        slope = ss_xy / ss_xx
        intercept = y_mean - slope * x_mean
        r2 = (ss_xy * ss_xy) / (ss_xx * ss_yy) if ss_yy > 1e-30 else 1.0

    # Criterion 1: C > 0 (requires slope > 0 and intercept > 0)
    if slope > 0.0 and intercept > 0.0:
        c_const = 1.0 + slope / intercept
        nm_mmol = 1.0 / (slope + intercept)
        p_nm_calc = 1.0 / (np.sqrt(c_const) + 1.0)
        c1_ok = True
    else:
        c_const = float("nan")
        nm_mmol = float("nan")
        p_nm_calc = float("nan")
        c1_ok = False

    unit_factor = QUANTITY_TO_MMOL_PER_G[config.quantity_unit]
    nm_disp = nm_mmol / unit_factor if np.isfinite(nm_mmol) else float("nan")
    bet_area = (
        nm_mmol * 1e-3 * AVOGADRO * config.adsorbate_area_nm2 * 1e-18
        if np.isfinite(nm_mmol)
        else float("nan")
    )

    # Criterion 2: Rouquerol transform n*(1 - p/p0) increases monotonically with p/p0
    c2_ok = bool(np.all(np.diff(rs) >= 0.0) and rs[-1] > rs[0])

    # Interpolate experimental pressure corresponding to nm via monotonic PCHIP
    if c1_ok:
        if pchip_hd is None:
            pchip_hd = _compute_pchip_slopes(p_rel, n_mmol)
        p_nm_interp = _interp_x_at_n_pchip(p_rel, n_mmol, pchip_hd[0], pchip_hd[1], nm_mmol)
    else:
        p_nm_interp = None

    # Criterion 3: Corresponding monolayer pressure lies inside [x_start, x_end]
    if c1_ok and p_nm_interp is not None:
        c3_ok = float(xs[0]) <= p_nm_interp <= float(xs[-1])
    else:
        c3_ok = False

    # Criterion 4: Calculated p/p0(nm) matches PCHIP-interpolated experimental p/p0(nm)
    if p_nm_interp is not None and p_nm_interp > 0.0 and np.isfinite(p_nm_calc):
        p_err_pct = abs(p_nm_calc - p_nm_interp) / p_nm_interp * 100.0
        c4_ok = p_err_pct <= config.max_nm_p_error_pct
    else:
        p_err_pct = None
        c4_ok = False

    # Criterion 5: R^2 >= min_r2 and upper-endpoint BET consistency
    if c1_ok and float(ns[-1]) > 0.0:
        x_end = float(xs[-1])
        n_pred_end = (nm_mmol * c_const * x_end) / ((1.0 - x_end) * (1.0 + (c_const - 1.0) * x_end))
        end_err_pct = abs(n_pred_end - float(ns[-1])) / float(ns[-1]) * 100.0
        c5_ok = (r2 >= config.min_r2) and (end_err_pct <= config.max_endpoint_error_pct)
    else:
        end_err_pct = None
        c5_ok = False

    return BetRegionResult(
        start_idx=start_idx,
        end_idx=end_idx,
        num_points=count,
        p_min=float(xs[0]),
        p_max=float(xs[-1]),
        slope=slope,
        intercept=intercept,
        r_squared=r2,
        c_constant=c_const,
        nm_mmol_g=nm_mmol,
        nm_display_unit=nm_disp,
        bet_area_m2_g=bet_area,
        p_nm_calc=p_nm_calc,
        p_nm_interp=p_nm_interp,
        p_nm_error_pct=p_err_pct,
        endpoint_error_pct=end_err_pct,
        pass_c1=c1_ok if config.enforce_c1_positive_c else True,
        pass_c2=c2_ok if config.enforce_c2_monotonic else True,
        pass_c3=c3_ok if config.enforce_c3_nm_in_range else True,
        pass_c4=c4_ok if config.enforce_c4_p_agreement else True,
        pass_c5=c5_ok if config.enforce_c5_r2_and_endpoint else True,
    )


def run_bet_screening(
    relative_pressure: np.ndarray,
    adsorbed_quantity: np.ndarray,
    config: BetCriteriaConfig | None = None,
) -> BetAnalysisSummary:
    """Screen all contiguous linear windows and identify the optimal Rouquerol BET region."""
    cfg = config or BetCriteriaConfig()
    p_rel = np.asarray(relative_pressure, dtype=float)
    n_disp = np.asarray(adsorbed_quantity, dtype=float)

    mask = (p_rel > 0.0) & (p_rel < 1.0) & (n_disp > 0.0)
    p_rel = p_rel[mask]
    n_disp = n_disp[mask]

    unit_factor = QUANTITY_TO_MMOL_PER_G[cfg.quantity_unit]
    n_mmol = n_disp * unit_factor
    rouquerol_y = n_mmol * (1.0 - p_rel)
    bet_y = p_rel / rouquerol_y
    knee_idx = _find_rouquerol_knee(rouquerol_y)
    pchip_hd = _compute_pchip_slopes(p_rel, n_mmol)

    valid_idx = np.where(p_rel <= cfg.max_p_rel)[0]
    max_end = int(valid_idx[-1]) if len(valid_idx) > 0 else len(p_rel) - 1

    valid_regions: list[BetRegionResult] = []
    evaluated = 0
    min_pts = max(3, int(cfg.min_points))

    for i in range(0, max_end + 1):
        for j in range(i + min_pts - 1, max_end + 1):
            evaluated += 1
            res = evaluate_bet_window(
                p_rel, n_mmol, n_disp, rouquerol_y, bet_y, i, j, cfg, pchip_hd=pchip_hd
            )
            if res.passes_all_enabled and np.isfinite(res.bet_area_m2_g):
                valid_regions.append(res)

    optimal: BetRegionResult | None = None
    if valid_regions:
        # Following Osterrieth et al. (BETSI): when C5 is active, prefer windows ending at the
        # highest valid pressure (isotherm knee), then minimize p/p0(nm) relative error.
        if cfg.enforce_c5_r2_and_endpoint:
            highest_end = max(r.end_idx for r in valid_regions)
            pool = [r for r in valid_regions if r.end_idx == highest_end]
        else:
            pool = valid_regions

        optimal = min(
            pool,
            key=lambda r: (
                r.p_nm_error_pct if r.p_nm_error_pct is not None else 999.0,
                -(r.r_squared),
                -r.num_points,
            ),
        )

    return BetAnalysisSummary(
        p_rel=p_rel,
        n_display=n_disp,
        n_mmol_g=n_mmol,
        rouquerol_y=rouquerol_y,
        bet_y=bet_y,
        knee_idx=knee_idx,
        valid_regions=valid_regions,
        optimal_region=optimal,
        total_evaluated=evaluated,
        config=cfg,
    )


def fit_manual_range(
    relative_pressure: np.ndarray,
    adsorbed_quantity: np.ndarray,
    p_min: float,
    p_max: float,
    config: BetCriteriaConfig | None = None,
) -> BetRegionResult:
    """Fit BET over a user-specified [p_min, p_max] interval and report criteria status."""
    cfg = config or BetCriteriaConfig()
    p_rel = np.asarray(relative_pressure, dtype=float)
    n_disp = np.asarray(adsorbed_quantity, dtype=float)
    unit_factor = QUANTITY_TO_MMOL_PER_G[cfg.quantity_unit]
    n_mmol = n_disp * unit_factor
    rouquerol_y = n_mmol * (1.0 - p_rel)
    bet_y = p_rel / rouquerol_y
    pchip_hd = _compute_pchip_slopes(p_rel, n_mmol)

    indices = np.where((p_rel >= p_min) & (p_rel <= p_max))[0]
    if len(indices) < 3:
        raise ValueError("所选 p/p0 区间内的数据点少于 3 个，无法进行 BET 线性拟合")
    return evaluate_bet_window(
        p_rel,
        n_mmol,
        n_disp,
        rouquerol_y,
        bet_y,
        int(indices[0]),
        int(indices[-1]),
        cfg,
        pchip_hd=pchip_hd,
    )
