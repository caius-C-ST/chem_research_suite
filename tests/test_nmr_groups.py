"""Unit tests for digested MOF 1H-NMR multi-peak group quantification."""

from __future__ import annotations

import unittest

from plugins.nmr_groups.engine import (
    NmrPeakInput,
    compute_complementary_count,
    quantify_nmr_groups,
)


class TestNmrGroupsEngine(unittest.TestCase):
    def test_cceg1_chemical_science_2026_example(self) -> None:
        """Reproduce CCEG-1 (Fig. S6): PTA2- (4H, 1.00), CH3O- (3H, 2.17), OAc- (3H, 0.05)."""
        peaks = [
            NmrPeakInput(group_name="PTA2-", integral=1.00, protons=4, chemical_shift_ppm=7.60, charge=-2, is_reference=True),
            NmrPeakInput(group_name="CH3O-", integral=2.17, protons=3, chemical_shift_ppm=3.03, charge=-1),
            NmrPeakInput(group_name="OAc-", integral=0.05, protons=3, chemical_shift_ppm=1.63, charge=-1),
        ]
        summary = quantify_nmr_groups(peaks, reference_count=6.0)
        by_name = {r.group_name: r for r in summary.results}

        self.assertAlmostEqual(by_name["PTA2-"].group_count, 6.0, places=4)
        self.assertAlmostEqual(by_name["CH3O-"].group_count, 17.36, places=2)
        self.assertAlmostEqual(by_name["OAc-"].group_count, 0.40, places=2)

        # Complementary OH- and Cl- from site/charge balance
        oh_count = compute_complementary_count(56.0, round(by_name["CH3O-"].group_count))
        cl_count = compute_complementary_count(4.0, by_name["OAc-"].group_count)
        self.assertAlmostEqual(oh_count, 39.0, places=2)
        self.assertAlmostEqual(cl_count, 3.6, places=2)

    def test_invalid_reference_raises(self) -> None:
        peaks = [NmrPeakInput(group_name="A", integral=1.0, protons=2, is_reference=False)]
        with self.assertRaises(ValueError):
            quantify_nmr_groups(peaks, reference_count=6.0)


if __name__ == "__main__":
    unittest.main()
