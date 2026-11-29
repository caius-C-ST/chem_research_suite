"""Original MOF defect quantification engine supporting TGA plateau & 1H NMR methods."""

from __future__ import annotations

import math
from dataclasses import dataclass

from core.formula_parser import calculate_molar_mass


@dataclass(frozen=True)
class MofTemplate:
    """Reusable structural definition for TGA defect quantification."""

    template_id: str
    name: str
    ideal_formula: str
    residue_formula: str
    ideal_linkers: float
    linker_name: str
    linker_charge: int
    cluster_prefix: str
    oxygen_base: float
    notes: str

    @property
    def ideal_molar_mass(self) -> float:
        return calculate_molar_mass(self.ideal_formula)

    @property
    def residue_molar_mass(self) -> float:
        return calculate_molar_mass(self.residue_formula)


MOF_TEMPLATES: list[MofTemplate] = [
    MofTemplate(
        template_id="uio66",
        name="UiO-66 (Zr6-BDC)",
        ideal_formula="Zr6O6(C8H4O4)6",
        residue_formula="6ZrO2",
        ideal_linkers=6.0,
        linker_name="BDC",
        linker_charge=2,
        cluster_prefix="Zr6",
        oxygen_base=6.0,
        notes="去羟基后理想组成 Zr6O6(BDC)6，空气中高温残渣为 6 ZrO2（Shearer et al., Chem. Mater. 2016）。",
    ),
    MofTemplate(
        template_id="uio66_nh2",
        name="UiO-66-NH2 (Zr6-BDC-NH2)",
        ideal_formula="Zr6O6(C8H5NO4)6",
        residue_formula="6ZrO2",
        ideal_linkers=6.0,
        linker_name="BDC-NH2",
        linker_charge=2,
        cluster_prefix="Zr6",
        oxygen_base=6.0,
        notes="氨基修饰 UiO-66，去羟基理想组成 Zr6O6(BDC-NH2)6，最终残渣为 6 ZrO2。",
    ),
    MofTemplate(
        template_id="uio66_oh2",
        name="UiO-66-(OH)2",
        ideal_formula="Zr6O6(C8H4O6)6",
        residue_formula="6ZrO2",
        ideal_linkers=6.0,
        linker_name="BDC-(OH)2",
        linker_charge=2,
        cluster_prefix="Zr6",
        oxygen_base=6.0,
        notes="2,5-二羟基对苯二甲酸构筑的 UiO-66 衍生物。",
    ),
    MofTemplate(
        template_id="uio67",
        name="UiO-67 (Zr6-BPDC)",
        ideal_formula="Zr6O6(C14H8O4)6",
        residue_formula="6ZrO2",
        ideal_linkers=6.0,
        linker_name="BPDC",
        linker_charge=2,
        cluster_prefix="Zr6",
        oxygen_base=6.0,
        notes="4,4'-联苯二甲酸构筑的 UiO-67，去羟基理想组成 Zr6O6(BPDC)6。",
    ),
    MofTemplate(
        template_id="uio68",
        name="UiO-68 (Zr6-TPDC)",
        ideal_formula="Zr6O6(C20H12O4)6",
        residue_formula="6ZrO2",
        ideal_linkers=6.0,
        linker_name="TPDC",
        linker_charge=2,
        cluster_prefix="Zr6",
        oxygen_base=6.0,
        notes="三联苯二甲酸构筑的 UiO-68。",
    ),
    MofTemplate(
        template_id="mof808",
        name="MOF-808 (Zr6-BTC)",
        ideal_formula="Zr6O9(C9H3O6)2",
        residue_formula="6ZrO2",
        ideal_linkers=2.0,
        linker_name="BTC",
        linker_charge=3,
        cluster_prefix="Zr6",
        oxygen_base=9.0,
        notes="6连接 Zr6 簇 + 三羧酸均苯三甲酸 (BTC)，去羟基理想组成按 Zr6O9(BTC)2 估算。",
    ),
    MofTemplate(
        template_id="nu1000",
        name="NU-1000 (Zr6-TBAPy)",
        ideal_formula="Zr6O8(C44H22O8)2",
        residue_formula="6ZrO2",
        ideal_linkers=2.0,
        linker_name="TBAPy",
        linker_charge=4,
        cluster_prefix="Zr6",
        oxygen_base=8.0,
        notes="8连接 Zr6 簇 + 四羧酸 TBAPy 配体，去羟基理想组成 Zr6O8(TBAPy)2。",
    ),
]


@dataclass(frozen=True)
class TgaDefectOutput:
    """Quantified MOF missing-linker results from TGA plateau weights."""

    ideal_molar_mass: float
    residue_molar_mass: float
    ideal_plateau_weight: float
    weight_per_linker: float
    remaining_linkers: float
    missing_linkers: float
    defect_percent: float
    coordination_number: float
    composition_formula: str
    warning_note: str = ""


def compute_tga_defects(
    *,
    end_weight: float,
    plateau_weight: float,
    ideal_molar_mass: float,
    residue_molar_mass: float,
    ideal_linkers: float,
    linker_name: str = "Linker",
    cluster_prefix: str = "Zr6",
    oxygen_base: float = 6.0,
    linker_charge: int = 2,
) -> TgaDefectOutput:
    """Compute missing linkers per formula unit using the normalized TGA plateau method."""
    checks = {
        "终点残重 W_end": end_weight,
        "实验平台重量 W_exp": plateau_weight,
        "理想骨架摩尔质量": ideal_molar_mass,
        "最终残渣摩尔质量": residue_molar_mass,
        "理想配体数": ideal_linkers,
    }
    for label, val in checks.items():
        if not math.isfinite(val) or val <= 0:
            raise ValueError(f"{label} 必须是大于 0 的有限数值")

    if plateau_weight < end_weight:
        raise ValueError("实验平台重量 W_exp 不能低于终点残重 W_end")
    if ideal_molar_mass <= residue_molar_mass:
        raise ValueError("理想骨架摩尔质量必须大于最终氧化物残渣摩尔质量")

    w_ideal = (ideal_molar_mass / residue_molar_mass) * end_weight
    wt_per_linker = (w_ideal - end_weight) / ideal_linkers
    remaining = (plateau_weight - end_weight) / wt_per_linker
    missing = ideal_linkers - remaining
    defect_pct = (missing / ideal_linkers) * 100.0
    coord_num = remaining * linker_charge

    # Charge-balanced oxygen count per cluster: O_(base + (z/2)*x)
    ox_count = oxygen_base + (linker_charge / 2.0) * missing
    comp_str = f"{cluster_prefix}O{ox_count:.2f}({linker_name}){remaining:.2f}"

    warning = ""
    if missing < -0.05:
        warning = "注意：计算得到 x < 0（实验平台高于理想值），可能存在未完全脱除的溶剂、调节剂或孔道残留客体分子。"
    elif missing > ideal_linkers:
        warning = "注意：缺失配体数超过理想总数，请检查 TGA 平台取值与终点残渣假设。"

    return TgaDefectOutput(
        ideal_molar_mass=ideal_molar_mass,
        residue_molar_mass=residue_molar_mass,
        ideal_plateau_weight=w_ideal,
        weight_per_linker=wt_per_linker,
        remaining_linkers=remaining,
        missing_linkers=missing,
        defect_percent=defect_pct,
        coordination_number=coord_num,
        composition_formula=comp_str,
        warning_note=warning,
    )


@dataclass(frozen=True)
class NmrDefectOutput:
    """Quantified MOF defect & modulator substitution results from 1H NMR."""

    modulator_to_linker_ratio: float  # R = mol modulator / mol linker
    nmr_only_missing_linkers: float
    nmr_only_remaining_linkers: float
    nmr_only_modulators_per_cluster: float
    nmr_only_defect_percent: float
    # Joint TGA + NMR outputs (optional when tga_missing_linkers is provided)
    joint_modulators_per_cluster: float | None = None
    joint_modulator_capped_defects: float | None = None
    joint_oh_capped_defects: float | None = None
    joint_modulator_capping_pct: float | None = None


def compute_nmr_defects(
    *,
    linker_integral: float,
    linker_protons: float,
    modulator_integral: float,
    modulator_protons: float,
    ideal_linkers: float = 6.0,
    linker_charge: float = 2.0,
    modulator_charge: float = 1.0,
    tga_missing_linkers: float | None = None,
) -> NmrDefectOutput:
    """Calculate modulator-to-linker molar ratio and missing linkers from 1H NMR integrals.

    For charge balance, each missing linker of charge z_L can be compensated by
    alpha = z_L / z_M modulators of charge z_M (e.g., alpha = 2 for dicarboxylate
    replaced by monocarboxylate like formate/acetate/benzoate).
    """
    for label, val in (
        ("配体峰面积", linker_integral),
        ("配体质子数", linker_protons),
        ("调节剂质子数", modulator_protons),
        ("理想配体数", ideal_linkers),
        ("配体羧基/电荷数", linker_charge),
        ("调节剂羧基/电荷数", modulator_charge),
    ):
        if not math.isfinite(val) or val <= 0:
            raise ValueError(f"{label} 必须大于 0")
    if not math.isfinite(modulator_integral) or modulator_integral < 0:
        raise ValueError("调节剂峰面积不能为负数")

    ratio_r = (modulator_integral / modulator_protons) / (linker_integral / linker_protons)
    alpha = linker_charge / modulator_charge

    # Pure NMR model (assuming 100% of defects are modulator-capped):
    # y / (N_ideal - x) = R, y = alpha * x => x = N_ideal * R / (alpha + R)
    x_nmr = (ideal_linkers * ratio_r) / (alpha + ratio_r) if (alpha + ratio_r) > 0 else 0.0
    rem_nmr = ideal_linkers - x_nmr
    y_nmr = alpha * x_nmr
    def_pct = (x_nmr / ideal_linkers) * 100.0

    joint_y = None
    joint_mod_def = None
    joint_oh_def = None
    joint_cap_pct = None
    if tga_missing_linkers is not None and math.isfinite(tga_missing_linkers):
        rem_tga = ideal_linkers - tga_missing_linkers
        if rem_tga > 0:
            joint_y = ratio_r * rem_tga
            joint_mod_def = joint_y / alpha
            joint_oh_def = tga_missing_linkers - joint_mod_def
            if tga_missing_linkers > 1e-9:
                joint_cap_pct = (joint_mod_def / tga_missing_linkers) * 100.0

    return NmrDefectOutput(
        modulator_to_linker_ratio=ratio_r,
        nmr_only_missing_linkers=x_nmr,
        nmr_only_remaining_linkers=rem_nmr,
        nmr_only_modulators_per_cluster=y_nmr,
        nmr_only_defect_percent=def_pct,
        joint_modulators_per_cluster=joint_y,
        joint_modulator_capped_defects=joint_mod_def,
        joint_oh_capped_defects=joint_oh_def,
        joint_modulator_capping_pct=joint_cap_pct,
    )
