"""Unit tests for MOF defect quantification (TGA plateau + 1H NMR)."""

from __future__ import annotations

import unittest

from plugins.mof_defects.engine import MOF_TEMPLATES, compute_nmr_defects, compute_tga_defects


class TestMofDefectsEngine(unittest.TestCase):
    def test_uio66_100ac_paper_example(self) -> None:
        uio66 = MOF_TEMPLATES[0]
        res = compute_tga_defects(
            end_weight=100.0,
            plateau_weight=200.8,
            ideal_molar_mass=uio66.ideal_molar_mass,
            residue_molar_mass=uio66.residue_molar_mass,
            ideal_linkers=uio66.ideal_linkers,
            linker_name=uio66.linker_name,
        )
        # Shearer et al. 2016 100Ac example: W_ideal ~ 220.2, x ~ 0.97
        self.assertAlmostEqual(res.ideal_plateau_weight, 220.2, delta=0.2)
        self.assertAlmostEqual(res.missing_linkers, 0.97, delta=0.02)
        self.assertAlmostEqual(res.remaining_linkers, 5.03, delta=0.02)

    def test_all_builtin_templates_have_valid_masses(self) -> None:
        for tpl in MOF_TEMPLATES:
            self.assertGreater(tpl.ideal_molar_mass, tpl.residue_molar_mass)

    def test_nmr_pure_and_joint_tga_nmr(self) -> None:
        # BDC 4H integral = 4.0 -> 1.0 mol equiv; Acetate 3H integral = 1.2 -> 0.4 mol equiv
        # R = 0.4; pure NMR x = 6 * 0.4 / (2 + 0.4) = 1.0
        res = compute_nmr_defects(
            linker_integral=4.0,
            linker_protons=4.0,
            modulator_integral=1.2,
            modulator_protons=3.0,
            ideal_linkers=6.0,
            linker_charge=2.0,
            modulator_charge=1.0,
            tga_missing_linkers=1.2,
        )
        self.assertAlmostEqual(res.modulator_to_linker_ratio, 0.4, places=5)
        self.assertAlmostEqual(res.nmr_only_missing_linkers, 1.0, places=5)
        # Joint with TGA x=1.2 => remaining linkers = 4.8 => modulators/cluster = 0.4*4.8 = 1.92
        self.assertAlmostEqual(res.joint_modulators_per_cluster, 1.92, places=4)
        self.assertAlmostEqual(res.joint_modulator_capped_defects, 0.96, places=4)
        self.assertAlmostEqual(res.joint_oh_capped_defects, 0.24, places=4)


if __name__ == "__main__":
    unittest.main()
