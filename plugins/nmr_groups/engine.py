"""Original engine for digested MOF 1H-NMR multi-peak group quantification.

Implements the general stoichiometry deduction method used in MOF composition
determination (e.g. CCEG-1, Chem. Sci., 2026, DOI: 10.1039/d6sc02845d):
  For a reference group (ref) with known stoichiometric count N_ref per formula
  unit, peak integral I_ref, and equivalent proton count H_ref:
      unit_signal_i = I_i / H_i
      molar_ratio_i = (I_i / H_i) / (I_ref / H_ref)
      group_count_i = N_ref * molar_ratio_i

Also supports optional complementary site balance (e.g. OH- = Total_OR - OCH3-)
and counter-ion charge balance (e.g. Cl- = Net_Cluster_Charge - OAc-).
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class NmrPeakInput:
    """One integrated signal in a digested MOF 1H-NMR spectrum."""

    group_name: str
    integral: float
    protons: float
    chemical_shift_ppm: float | None = None
    charge: float = 0.0
    is_reference: bool = False


@dataclass(frozen=True)
class NmrPeakResult:
    """Computed stoichiometry for a single NMR peak/group."""

    group_name: str
    chemical_shift_ppm: float | None
    integral: float
    protons: float
    charge: float
    is_reference: bool
    normalized_per_proton: float  # I_i / H_i
    molar_ratio_to_ref: float  # (I_i / H_i) / (I_ref / H_ref)
    group_count: float  # N_ref * molar_ratio_to_ref
    molar_fraction_pct: float  # percentage among all listed organic peaks


@dataclass(frozen=True)
class NmrQuantificationSummary:
    """Full result table for a digested 1H-NMR spectrum."""

    reference_name: str
    reference_count: float
    results: list[NmrPeakResult]
    total_detected_charge: float


def quantify_nmr_groups(
    peaks: list[NmrPeakInput],
    reference_count: float,
) -> NmrQuantificationSummary:
    """Calculate group counts per formula unit from 1H-NMR peak integrals."""
    if not math.isfinite(reference_count) or reference_count <= 0:
        raise ValueError("基准基团的分子式个数 (N_ref) 必须大于 0")
    if not peaks:
        raise ValueError("请至少添加一个核磁峰信号")

    ref_peaks = [p for p in peaks if p.is_reference]
    if len(ref_peaks) != 1:
        raise ValueError("请指定且仅指定一个基准峰作为定量参考")
    ref = ref_peaks[0]

    if not math.isfinite(ref.integral) or ref.integral <= 0:
        raise ValueError(f"基准基团「{ref.group_name}」的峰积分面积必须大于 0")
    if not math.isfinite(ref.protons) or ref.protons <= 0:
        raise ValueError(f"基准基团「{ref.group_name}」的等效质子数必须大于 0")

    ref_unit = ref.integral / ref.protons

    per_proton_list: list[float] = []
    for p in peaks:
        if not math.isfinite(p.integral) or p.integral < 0:
            raise ValueError(f"基团「{p.group_name}」的峰积分面积不能为负数")
        if not math.isfinite(p.protons) or p.protons <= 0:
            raise ValueError(f"基团「{p.group_name}」的等效质子数必须大于 0")
        per_proton_list.append(p.integral / p.protons)

    total_unit = sum(per_proton_list)
    results: list[NmrPeakResult] = []
    total_charge = 0.0

    for p, unit_val in zip(peaks, per_proton_list):
        ratio = unit_val / ref_unit
        count = reference_count * ratio
        frac_pct = (unit_val / total_unit * 100.0) if total_unit > 0 else 0.0
        total_charge += count * p.charge
        results.append(
            NmrPeakResult(
                group_name=p.group_name,
                chemical_shift_ppm=p.chemical_shift_ppm,
                integral=p.integral,
                protons=p.protons,
                charge=p.charge,
                is_reference=p.is_reference,
                normalized_per_proton=unit_val,
                molar_ratio_to_ref=ratio,
                group_count=count,
                molar_fraction_pct=frac_pct,
            )
        )

    return NmrQuantificationSummary(
        reference_name=ref.group_name,
        reference_count=reference_count,
        results=results,
        total_detected_charge=total_charge,
    )


def compute_complementary_count(total_sites: float, occupied_count: float) -> float:
    """Compute remaining complementary site count (e.g. OH- = 56 - OCH3-)."""
    if not math.isfinite(total_sites) or total_sites < 0:
        raise ValueError("总位点数/总电荷数不能为负数")
    if not math.isfinite(occupied_count) or occupied_count < 0:
        raise ValueError("已测得基团数不能为负数")
    return total_sites - occupied_count
