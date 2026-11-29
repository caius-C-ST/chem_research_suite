"""Unit tests for formula parser, offline chemical resolver, and network gating."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.chemical_resolver import ChemicalResolver
from core.formula_parser import FormulaParseError, analyze_formula, calculate_molar_mass
from core.settings import NetworkController, NetworkDisabledError, SettingsStore


class TestFormulaParser(unittest.TestCase):
    def test_standard_formulas_and_hydrates(self) -> None:
        self.assertAlmostEqual(calculate_molar_mass("H2O"), 18.015, places=3)
        self.assertAlmostEqual(calculate_molar_mass("C8H6O4"), 166.132, places=2)
        self.assertAlmostEqual(calculate_molar_mass("CuSO4·5H2O"), 249.677, places=2)
        self.assertAlmostEqual(calculate_molar_mass("K4[Fe(CN)6]"), 368.34, places=1)
        self.assertAlmostEqual(calculate_molar_mass("Zr6O6(C8H4O4)6"), 1628.03, places=1)
        self.assertAlmostEqual(calculate_molar_mass("6ZrO2"), 739.33, places=1)

    def test_unicode_subscripts_and_composition(self) -> None:
        info = analyze_formula("Ca(OH)₂")
        self.assertEqual(info.composition["Ca"], 1.0)
        self.assertEqual(info.composition["O"], 2.0)
        self.assertEqual(info.composition["H"], 2.0)

    def test_invalid_formula_raises(self) -> None:
        for bad in ("", "Xx2O", "Ca(OH2", "H2O)"):
            with self.assertRaises(FormulaParseError):
                calculate_molar_mass(bad)


class TestChemicalResolverAndNetworkGate(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = SettingsStore(Path(self._tmp.name))
        self.net = NetworkController(initial_enabled=False)
        self.resolver = ChemicalResolver(self.net, self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_offline_chinese_english_and_alias_resolution(self) -> None:
        e1 = self.resolver.resolve_offline("对苯二甲酸")
        self.assertIsNotNone(e1)
        self.assertEqual(e1.formula, "C8H6O4")

        e2 = self.resolver.resolve_offline("H2BDC")
        self.assertIsNotNone(e2)
        self.assertEqual(e2.formula, "C8H6O4")

        e3 = self.resolver.resolve_offline("DMF")
        self.assertIsNotNone(e3)
        self.assertEqual(e3.formula, "C3H7NO")
        self.assertAlmostEqual(e3.density, 0.944, places=3)

        e4 = self.resolver.resolve_offline("四氯化锆")
        self.assertIsNotNone(e4)
        self.assertEqual(e4.formula, "ZrCl4")

    def test_network_gate_blocks_online_when_disabled(self) -> None:
        self.assertFalse(self.net.enabled)
        with self.assertRaises(NetworkDisabledError):
            self.resolver.resolve_online_pubchem("caffeine")

        # Toggling works and notifies listeners
        events: list[bool] = []
        self.net.subscribe(events.append)
        self.net.set_enabled(True)
        self.assertTrue(self.net.enabled)
        self.assertEqual(events, [True])
        self.net.toggle()
        self.assertFalse(self.net.enabled)
        self.assertEqual(events, [True, False])


if __name__ == "__main__":
    unittest.main()
