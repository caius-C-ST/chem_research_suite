"""Unit tests for the BET isotherm parser and Rouquerol screening engine."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from plugins.bet_analysis.engine import BetCriteriaConfig, fit_manual_range, run_bet_screening
from plugins.bet_analysis.exporter import PLOT_KEYS, build_origin_txt
from plugins.bet_analysis.parser import load_isotherm_file


class TestBetEngine(unittest.TestCase):
    def test_synthetic_type_i_bet_recovery(self) -> None:
        # Pure BET isotherm with C = 150, nm = 250 cm3/g => BET area ~ 1088.1 m2/g
        p_rel = np.concatenate([np.geomspace(1e-3, 0.02, 10), np.linspace(0.025, 0.35, 25)])
        c_true = 150.0
        qm_true = 250.0
        q_ads = (qm_true * c_true * p_rel) / ((1.0 - p_rel) * (1.0 + (c_true - 1.0) * p_rel))

        cfg = BetCriteriaConfig(adsorbate_area_nm2=0.162, quantity_unit="cm3/g", min_points=8)
        summary = run_bet_screening(p_rel, q_ads, cfg)
        self.assertIsNotNone(summary.optimal_region)
        opt = summary.optimal_region
        expected_area = (qm_true / 22.414) * 602.214076 * 0.162
        self.assertAlmostEqual(opt.bet_area_m2_g, expected_area, delta=2.0)
        self.assertAlmostEqual(opt.c_constant, c_true, delta=1.0)
        self.assertTrue(opt.passes_all_enabled)

    def test_parser_trims_desorption_and_reads_csv(self) -> None:
        content = "Relative Pressure,Quantity Adsorbed (cm3/g STP)\n"
        pts = [(0.01, 100), (0.05, 180), (0.10, 220), (0.20, 260), (0.50, 300), (0.90, 340), (0.60, 320), (0.30, 280)]
        for p, q in pts:
            content += f"{p},{q}\n"
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "sample.csv"
            fp.write_text(content, encoding="utf-8")
            ds = load_isotherm_file(fp)
            self.assertTrue(ds.desorption_trimmed)
            self.assertEqual(len(ds.relative_pressure), 6)
            self.assertAlmostEqual(ds.relative_pressure[-1], 0.90)

    def test_real_uio66_isotherm_if_available(self) -> None:
        sample_path = (
            Path(__file__).resolve().parent.parent.parent
            / "BETSI"
            / "betsi-gui-master"
            / "betsi"
            / "data"
            / "UiO-66.csv"
        )
        if not sample_path.exists():
            self.skipTest("BETSI UiO-66.csv sample not present")
        ds = load_isotherm_file(sample_path)
        summary = run_bet_screening(ds.relative_pressure, ds.adsorbed_quantity)
        self.assertIsNotNone(summary.optimal_region)
        # Literature BET area for standard UiO-66 is ~1000-1400 m2/g
        self.assertGreater(summary.optimal_region.bet_area_m2_g, 900.0)
        self.assertLess(summary.optimal_region.bet_area_m2_g, 1600.0)

    def test_manual_range_fit(self) -> None:
        p_rel = np.linspace(0.02, 0.35, 20)
        q_ads = (200.0 * 100.0 * p_rel) / ((1.0 - p_rel) * (1.0 + 99.0 * p_rel))
        res = fit_manual_range(p_rel, q_ads, 0.05, 0.30)
        self.assertGreater(res.r_squared, 0.9999)

    def test_micromeritics_multi_section_and_disguised_xls(self) -> None:
        content = (
            "ASAP 2020 V4.03\t\t\n"
            "Summary Report\t\t\n"
            "BET Surface Area:\t1100.0\tm2/g\n"
            "\n"
            "Isotherm Tabular Report\t\t\n"
            "Relative Pressure (p/p°)\tAbsolute Pressure (mmHg)\tQuantity Adsorbed (cm³/g STP)\n"
            "\t\t\n"
            "0.010\t7.6\t120.5\n"
            "0.030\t22.8\t180.2\n"
            "0.060\t45.6\t210.4\n"
            "0.100\t76.0\t235.0\n"
            "0.150\t114.0\t255.1\n"
            "0.200\t152.0\t272.3\n"
            "0.300\t228.0\t301.8\n"
            "\n"
            "BET Surface Area Report\t\t\n"
            "Relative Pressure (p/p°)\tQuantity Adsorbed (cm³/g STP)\t1/[Q(p°/p - 1)]\n"
            "0.060\t210.4\t0.00030\n"
            "0.100\t235.0\t0.00047\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "legacy_asap.xls"
            fp.write_text(content, encoding="utf-8")
            ds = load_isotherm_file(fp)
            self.assertEqual(len(ds.relative_pressure), 7)
            self.assertAlmostEqual(ds.relative_pressure[0], 0.010)
            self.assertAlmostEqual(ds.adsorbed_quantity[-1], 301.8)
            self.assertEqual(ds.unit_hint, "cm3/g")

    def test_bsd_pm1_ultramicroporous_report(self) -> None:
        """Regression test for Beishide BSD-PM1 report with P/bar, P/P0, ∑V(STP)/(ml/g)."""
        bsd_csv = (
            ",,,,,,,\n"
            "等温线报告,,,,,,,\n"
            "原理:,,静态容量法等温线,,,吸附质:,,N2(氮气)\n"
            "样品质量/mg:,,155.6,,,平衡时长:,,60\n"
            "吸附脱附等温线 数据表,,,,,,,\n"
            ",,P/bar,P/P0,∑V(STP)/(ml/g),T/(h:m),,\n"
            ",,2e-09,2.1635216839900211e-09,0.00019853514059831905,00:02:00,,\n"
            ",,9.59e-07,9.4673923652501188e-07,2.8963986474680885,00:12:00,,\n"
            ",,1.671e-06,1.6490491751405084e-06,5.7781858849578622,00:19:00,,\n"
            ",,2.181e-06,2.1524171814846975e-06,8.6268826445320421,00:25:00,,\n"
            ",,2.658e-06,2.62289384141548e-06,11.446504474709389,00:30:00,,\n"
            ",,3.116e-06,3.0754034222481994e-06,14.274923660651123,00:36:00,,\n"
            ",,3.749e-06,3.6999043167051519e-06,17.105077260327327,00:43:00,,\n"
            ",,4.304e-06,4.2476104375977836e-06,19.938631171731117,00:56:00,,\n"
            ",,4.815e-06,4.7515580271386676e-06,22.788003796180892,01:08:00,,\n"
            ",,5.302e-06,5.2329018720078032e-06,25.650339182261451,01:24:00,,\n"
            ",,5.954e-06,5.8756596371611687e-06,28.539846639672174,01:42:00,,\n"
            ",,6.647e-06,6.5598576008794294e-06,31.437070343329538,02:10:00,,\n"
            ",,7.339e-06,7.2431861898026206e-06,34.343658755221107,02:45:00,,\n"
            ",,7.898e-06,7.794369809875519e-06,37.259257829079779,03:28:00,,\n"
            ",,8.174e-06,8.0667739123300581e-06,40.185168216554153,04:26:00,,\n"
            ",,9.149e-06,9.029751393666679e-06,43.128753472255376,05:44:00,,\n"
            ",,1.011e-05,9.9782392950855067e-06,46.091476634204412,07:41:00,,\n"
            ",,9.5501e-05,9.4251809533966069e-05,49.049074560549,09:41:00,,\n"
            ",,0.00417326,0.0041186870885213545,50.983616772861104,11:42:00,,\n"
            ",,0.020726295,0.020455262513723687,51.164947069020251,11:47:00,,\n"
            ",,0.037357447,0.03686893394147385,51.240633643248771,11:50:00,,\n"
            ",,0.057605425,0.056852135074012593,51.2714567420006,11:53:00,,\n"
            ",,0.99110599,0.97814556786110152,54.962016996955647,12:47:00,,\n"
            ",,0.908950129,0.89706403610796881,53.123211867989248,13:09:00,,\n"
            "仪器型号:,BSD-PM1型,,,,设备制造商：贝士德仪器科技（北京）有限公司 ,,\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "bsd_pm1.csv"
            fp.write_text(bsd_csv, encoding="utf-8")
            ds = load_isotherm_file(fp)
            self.assertTrue(ds.desorption_trimmed)
            self.assertAlmostEqual(ds.adsorbed_quantity[18], 50.9836, places=3)
            summary = run_bet_screening(ds.relative_pressure, ds.adsorbed_quantity)
            self.assertIsNotNone(summary.optimal_region)
            self.assertAlmostEqual(summary.optimal_region.bet_area_m2_g, 221.33, delta=0.5)

            # Verify all 4 Origin-ready .txt exports have valid 3-row headers + tab-delimited data
            for key in PLOT_KEYS:
                txt = build_origin_txt(key, summary, summary.optimal_region, sample_name="BSD_Sample")
                lines = [ln for ln in txt.splitlines() if ln]
                self.assertGreaterEqual(len(lines), 4, f"Missing data rows in {key}")
                col_count = len(lines[0].split("\t"))
                self.assertGreaterEqual(col_count, 3)
                for row_line in lines[1:]:
                    self.assertEqual(len(row_line.split("\t")), col_count, f"Column mismatch in {key}")


if __name__ == "__main__":
    unittest.main()
