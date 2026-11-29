"""Unit tests for the stoichiometry & equivalent engine."""

from __future__ import annotations

import unittest

from plugins.stoichiometry.engine import ReagentMode, ReagentRecord, synchronize_equivalents


class TestStoichiometryEngine(unittest.TestCase):
    def test_solid_mass_and_moles_with_purity(self) -> None:
        r = ReagentRecord(row_id=1, name="对苯二甲酸", purity_percent=98.0)
        r.set_formula("C8H6O4")
        r.set_moles(1.0, "mmol")
        expected_mass_g = 1e-3 * r.molar_mass / 0.98
        self.assertAlmostEqual(r.mass_g, expected_mass_g, places=6)

    def test_liquid_density_and_volume(self) -> None:
        r = ReagentRecord(row_id=2, name="冰醋酸", mode=ReagentMode.LIQUID, density_g_ml=1.049)
        r.set_formula("C2H4O2")
        r.set_moles(30.0, "mmol")
        expected_ml = (30e-3 * r.molar_mass) / 1.049
        self.assertAlmostEqual(r.volume_l * 1000.0, expected_ml, places=4)

    def test_solution_concentration(self) -> None:
        r = ReagentRecord(row_id=3, name="HCl", mode=ReagentMode.SOLUTION, concentration_mol_l=2.0)
        r.set_volume(25.0, "mL")
        self.assertAlmostEqual(r.moles_mol, 0.05, places=6)

    def test_equivalent_synchronization(self) -> None:
        r1 = ReagentRecord(row_id=1, name="ZrCl4")
        r1.set_formula("ZrCl4")
        r1.set_moles(1.0, "mmol")

        r2 = ReagentRecord(row_id=2, name="H2BDC")
        r2.set_formula("C8H6O4")
        r2.set_equivalents(1.5, r1.moles_mol)

        synchronize_equivalents([r1, r2], reference_id=1, changed_id=1)
        self.assertAlmostEqual(r1.equivalents, 1.0)
        self.assertAlmostEqual(r2.equivalents, 1.5)
        self.assertAlmostEqual(r2.moles_mol, 1.5e-3, places=6)

        # Updating reference moles should scale eq-driven row r2
        r1.set_moles(2.0, "mmol")
        synchronize_equivalents([r1, r2], reference_id=1, changed_id=1)
        self.assertAlmostEqual(r2.moles_mol, 3.0e-3, places=6)


if __name__ == "__main__":
    unittest.main()
