"""Original stoichiometry, unit conversion, and multi-reagent equivalent engine."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from core.formula_parser import calculate_molar_mass


class ReagentMode(str, Enum):
    SOLID = "固体/纯品"
    LIQUID = "液体（按密度）"
    SOLUTION = "溶液（按浓度）"


AMOUNT_UNITS: dict[str, float] = {
    "mol": 1.0,
    "mmol": 1e-3,
    "μmol": 1e-6,
    "nmol": 1e-9,
}

MASS_UNITS: dict[str, float] = {
    "kg": 1e3,
    "g": 1.0,
    "mg": 1e-3,
    "μg": 1e-6,
}

VOLUME_UNITS: dict[str, float] = {
    "L": 1.0,
    "mL": 1e-3,
    "μL": 1e-6,
}

DENSITY_UNITS: dict[str, float] = {
    "g/mL": 1.0,
    "kg/L": 1.0,
    "g/L": 1e-3,
    "mg/mL": 1e-3,
}

CONCENTRATION_UNITS: dict[str, float] = {
    "mol/L": 1.0,
    "mmol/L": 1e-3,
    "μmol/L": 1e-6,
    "M": 1.0,
    "mM": 1e-3,
}


def format_sig(value: float | None, sig_figs: int = 6) -> str:
    """Format a float cleanly without scientific notation for typical lab ranges."""
    if value is None or not math.isfinite(value):
        return ""
    if value == 0:
        return "0"
    mag = abs(value)
    if mag >= 1e7 or mag < 1e-5:
        return f"{value:.{sig_figs}g}"
    int_digits = max(1, int(math.floor(math.log10(mag))) + 1)
    decimals = max(0, sig_figs - int_digits)
    return f"{value:.{decimals}f}".rstrip("0").rstrip(".")


def validate_purity(purity_percent: float) -> float:
    if not math.isfinite(purity_percent) or not (0.0 < purity_percent <= 100.0):
        raise ValueError("纯度必须大于 0 且不超过 100%")
    return purity_percent / 100.0


@dataclass
class ReagentRecord:
    """Canonical SI-like internal state for one reagent row."""

    row_id: int
    name: str = ""
    formula: str = ""
    molar_mass: float | None = None  # g/mol
    mode: ReagentMode = ReagentMode.SOLID
    purity_percent: float = 100.0
    density_g_ml: float | None = None
    concentration_mol_l: float | None = None

    moles_mol: float | None = None
    mass_g: float | None = None
    volume_l: float | None = None
    equivalents: float | None = None
    driver: str | None = None  # "moles" | "mass" | "volume" | "eq"

    def set_formula(self, formula: str) -> float:
        mw = calculate_molar_mass(formula)
        self.formula = formula.strip()
        self.molar_mass = mw
        self.recompute_from_driver()
        return mw

    def set_molar_mass(self, mw: float | None) -> None:
        if mw is not None and (not math.isfinite(mw) or mw <= 0):
            raise ValueError("相对分子质量必须大于 0")
        self.molar_mass = mw
        self.recompute_from_driver()

    def set_moles(self, value: float | None, unit: str = "mol") -> None:
        if value is None:
            self.moles_mol = None
            self.driver = None
            return
        if not math.isfinite(value) or value < 0:
            raise ValueError("摩尔数不能为负数")
        self.moles_mol = value * AMOUNT_UNITS[unit]
        self.driver = "moles"
        self._sync_from_moles()

    def set_mass(self, value: float | None, unit: str = "g") -> None:
        if value is None:
            self.mass_g = None
            self.driver = None
            return
        if not math.isfinite(value) or value < 0:
            raise ValueError("质量不能为负数")
        self.mass_g = value * MASS_UNITS[unit]
        self.driver = "mass"
        self._sync_from_mass()

    def set_volume(self, value: float | None, unit: str = "mL") -> None:
        if value is None:
            self.volume_l = None
            return
        if not math.isfinite(value) or value < 0:
            raise ValueError("体积不能为负数")
        self.volume_l = value * VOLUME_UNITS[unit]
        self.driver = "volume"
        self._sync_from_volume()

    def set_equivalents(self, eq: float | None, ref_moles_mol: float | None) -> None:
        if eq is None:
            self.equivalents = None
            self.driver = None
            return
        if not math.isfinite(eq) or eq < 0:
            raise ValueError("当量不能为负数")
        self.equivalents = eq
        self.driver = "eq"
        if ref_moles_mol is not None and ref_moles_mol > 0:
            self.moles_mol = eq * ref_moles_mol
            self._sync_from_moles()

    def recompute_from_driver(self) -> None:
        if self.driver == "mass" and self.mass_g is not None:
            self._sync_from_mass()
        elif self.driver == "volume" and self.volume_l is not None:
            self._sync_from_volume()
        elif self.moles_mol is not None:
            self._sync_from_moles()

    def _sync_from_moles(self) -> None:
        if self.moles_mol is None:
            return
        pf = validate_purity(self.purity_percent)
        if self.molar_mass is not None and self.molar_mass > 0:
            self.mass_g = self.moles_mol * self.molar_mass / pf
        if self.mode == ReagentMode.LIQUID:
            if self.mass_g is not None and self.density_g_ml is not None and self.density_g_ml > 0:
                self.volume_l = (self.mass_g / self.density_g_ml) / 1000.0
        elif self.mode == ReagentMode.SOLUTION:
            if self.concentration_mol_l is not None and self.concentration_mol_l > 0:
                self.volume_l = self.moles_mol / self.concentration_mol_l

    def _sync_from_mass(self) -> None:
        if self.mass_g is None:
            return
        pf = validate_purity(self.purity_percent)
        if self.molar_mass is not None and self.molar_mass > 0:
            self.moles_mol = self.mass_g * pf / self.molar_mass
        if self.mode == ReagentMode.LIQUID and self.density_g_ml is not None and self.density_g_ml > 0:
            self.volume_l = (self.mass_g / self.density_g_ml) / 1000.0
        elif self.mode == ReagentMode.SOLUTION and self.moles_mol is not None:
            if self.concentration_mol_l is not None and self.concentration_mol_l > 0:
                self.volume_l = self.moles_mol / self.concentration_mol_l

    def _sync_from_volume(self) -> None:
        if self.volume_l is None:
            return
        pf = validate_purity(self.purity_percent)
        if self.mode == ReagentMode.LIQUID:
            if self.density_g_ml is not None and self.density_g_ml > 0:
                self.mass_g = self.volume_l * 1000.0 * self.density_g_ml
                if self.molar_mass is not None and self.molar_mass > 0:
                    self.moles_mol = self.mass_g * pf / self.molar_mass
        elif self.mode == ReagentMode.SOLUTION:
            if self.concentration_mol_l is not None and self.concentration_mol_l > 0:
                self.moles_mol = self.volume_l * self.concentration_mol_l
                if self.molar_mass is not None and self.molar_mass > 0:
                    self.mass_g = self.moles_mol * self.molar_mass / pf


def synchronize_equivalents(
    records: list[ReagentRecord],
    reference_id: int | None,
    changed_id: int | None = None,
) -> None:
    """Propagate equivalent ratios across all reagent rows."""
    ref = next((r for r in records if r.row_id == reference_id), None)
    if ref is None:
        return
    ref.equivalents = 1.0
    if ref.moles_mol is None or ref.moles_mol <= 0:
        for r in records:
            if r.row_id != ref.row_id and r.driver != "eq":
                r.equivalents = None
        return

    ref_mol = ref.moles_mol
    for r in records:
        if r.row_id == ref.row_id:
            continue
        if changed_id == ref.row_id and r.driver == "eq" and r.equivalents is not None:
            r.moles_mol = r.equivalents * ref_mol
            r._sync_from_moles()
        elif r.moles_mol is not None:
            r.equivalents = r.moles_mol / ref_mol
        elif r.driver != "eq":
            r.equivalents = None
