"""PySide6 + Matplotlib interactive UI for BET & Rouquerol Surface Area Analysis."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

from core.plugin_base import AppContext
from core.version import APP_VERSION
from plugins.bet_analysis.engine import (
    ADSORBATE_CROSS_SECTIONS_NM2,
    QUANTITY_TO_MMOL_PER_G,
    BetAnalysisSummary,
    BetCriteriaConfig,
    BetRegionResult,
    fit_manual_range,
    run_bet_screening,
)
from plugins.bet_analysis.exporter import PLOT_KEYS, PLOT_TITLES_ZH, build_origin_txt
from plugins.bet_analysis.parser import IsothermDataset, IsothermParseError, load_isotherm_file

# Configure Matplotlib fonts for clean Chinese + ASCII rendering
matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False


class BetAnalysisWidget(QWidget):
    """Interactive BET + Rouquerol analysis dashboard."""

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self.dataset: IsothermDataset | None = None
        self.summary: BetAnalysisSummary | None = None
        self.active_region: BetRegionResult | None = None
        self._scatter_artist = None

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Top action bar
        top = QHBoxLayout()
        import_btn = QPushButton("导入等温线 (CSV / TXT / XLS / XLSX)")
        import_btn.setObjectName("PrimaryButton")
        import_btn.clicked.connect(self.open_isotherm_dialog)

        sample_btn = QPushButton("载入内置 UiO-66 演示数据")
        sample_btn.clicked.connect(self.load_builtin_demo)

        run_btn = QPushButton("重新筛选 Rouquerol 区间")
        run_btn.clicked.connect(self.run_analysis)

        export_fig_btn = QPushButton("导出图片 ▾")
        fig_menu = QMenu(export_fig_btn)
        fig_menu.addAction("导出四联组合总图 (PNG/PDF/SVG)", self.export_combined_figure)
        fig_menu.addSeparator()
        fig_menu.addAction("1. 单独导出：吸附等温线图", lambda: self.export_single_figure("isotherm"))
        fig_menu.addAction("2. 单独导出：Rouquerol 曲线图", lambda: self.export_single_figure("rouquerol"))
        fig_menu.addAction("3. 单独导出：BET 线性拟合图", lambda: self.export_single_figure("bet_fit"))
        fig_menu.addAction("4. 单独导出：合格候选区分布图", lambda: self.export_single_figure("candidates"))
        fig_menu.addSeparator()
        fig_menu.addAction("批量导出全部 4 张独立图到文件夹...", self.export_all_single_figures)
        export_fig_btn.setMenu(fig_menu)

        export_txt_btn = QPushButton("导出 Origin 数据 (TXT) ▾")
        txt_menu = QMenu(export_txt_btn)
        txt_menu.addAction("1. 导出：吸附等温线数据 (.txt)", lambda: self.export_single_txt("isotherm"))
        txt_menu.addAction("2. 导出：Rouquerol 曲线数据 (.txt)", lambda: self.export_single_txt("rouquerol"))
        txt_menu.addAction("3. 导出：BET 线性拟合数据 (.txt)", lambda: self.export_single_txt("bet_fit"))
        txt_menu.addAction("4. 导出：合格候选区分布数据 (.txt)", lambda: self.export_single_txt("candidates"))
        txt_menu.addSeparator()
        txt_menu.addAction("批量导出全部 4 组 Origin 数据 (.txt) 到文件夹...", self.export_all_origin_txt)
        export_txt_btn.setMenu(txt_menu)

        export_report_btn = QPushButton("导出报告 (JSON/TXT)")
        export_report_btn.clicked.connect(self.export_report)

        self.file_label = QLabel("尚未导入数据")
        self.file_label.setObjectName("MutedLabel")

        top.addWidget(import_btn)
        top.addWidget(sample_btn)
        top.addWidget(run_btn)
        top.addWidget(export_fig_btn)
        top.addWidget(export_txt_btn)
        top.addWidget(export_report_btn)
        top.addStretch(1)
        top.addWidget(self.file_label)
        root.addLayout(top)

        # Splitter: Left controls + metrics, Right 4-panel Matplotlib canvas
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Left panel inside scroll area
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setMinimumWidth(310)
        left_scroll.setMaximumWidth(370)

        left_container = QWidget()
        left_lay = QVBoxLayout(left_container)
        left_lay.setContentsMargins(0, 0, 6, 0)
        left_lay.setSpacing(10)

        # Metrics summary card
        metrics_card = QFrame()
        metrics_card.setObjectName("SummaryCard")
        m_grid = QGridLayout(metrics_card)
        m_grid.setContentsMargins(12, 12, 12, 12)
        m_grid.setSpacing(8)

        self.lbl_area = self._make_metric(m_grid, 0, 0, "BET 比表面积 (m²/g)")
        self.lbl_c = self._make_metric(m_grid, 0, 1, "BET 常数 C")
        self.lbl_nm = self._make_metric(m_grid, 1, 0, "单层吸附量 nm")
        self.lbl_r2 = self._make_metric(m_grid, 1, 1, "线性相关系数 R²")
        self.lbl_range = self._make_metric(m_grid, 2, 0, "线性区间 p/p₀")
        self.lbl_err = self._make_metric(m_grid, 2, 1, "p/p₀(nm) 相对误差")
        left_lay.addWidget(metrics_card)

        # Criteria pass/fail badges
        self.criteria_status_label = QLabel("判据状态：等待计算")
        self.criteria_status_label.setWordWrap(True)
        self.criteria_status_label.setObjectName("MutedLabel")
        left_lay.addWidget(self.criteria_status_label)

        # Parameters card
        param_card = QFrame()
        param_card.setObjectName("Card")
        p_form = QFormLayout(param_card)
        p_form.setContentsMargins(12, 12, 12, 12)
        p_form.setSpacing(8)

        self.adsorbate_cb = QComboBox()
        for name in ADSORBATE_CROSS_SECTIONS_NM2:
            self.adsorbate_cb.addItem(name)
        self.adsorbate_cb.addItem("自定义截面积")
        self.adsorbate_cb.currentIndexChanged.connect(self._on_adsorbate_changed)
        p_form.addRow("吸附质：", self.adsorbate_cb)

        self.sigma_spin = QDoubleSpinBox()
        self.sigma_spin.setRange(0.05, 2.0)
        self.sigma_spin.setDecimals(4)
        self.sigma_spin.setSingleStep(0.005)
        self.sigma_spin.setValue(0.162)
        p_form.addRow("分子截面积 (nm²)：", self.sigma_spin)

        self.unit_cb = QComboBox()
        self.unit_cb.addItems(list(QUANTITY_TO_MMOL_PER_G.keys()))
        p_form.addRow("吸附量单位：", self.unit_cb)

        self.min_pts_spin = QSpinBox()
        self.min_pts_spin.setRange(3, 50)
        self.min_pts_spin.setValue(10)
        p_form.addRow("最少线性点数：", self.min_pts_spin)

        self.min_r2_spin = QDoubleSpinBox()
        self.min_r2_spin.setRange(0.90, 0.99999)
        self.min_r2_spin.setDecimals(4)
        self.min_r2_spin.setSingleStep(0.001)
        self.min_r2_spin.setValue(0.995)
        p_form.addRow("最低 R²：", self.min_r2_spin)

        self.max_p_spin = QDoubleSpinBox()
        self.max_p_spin.setRange(0.05, 0.95)
        self.max_p_spin.setDecimals(2)
        self.max_p_spin.setSingleStep(0.05)
        self.max_p_spin.setValue(0.40)
        p_form.addRow("筛选上限 p/p₀：", self.max_p_spin)

        self.tol_p_spin = QDoubleSpinBox()
        self.tol_p_spin.setRange(1.0, 100.0)
        self.tol_p_spin.setDecimals(1)
        self.tol_p_spin.setValue(20.0)
        p_form.addRow("p/p₀(nm) 误差容限 (%)：", self.tol_p_spin)

        self.chk_c1 = QCheckBox("C1: C > 0 且斜率/截距为正")
        self.chk_c2 = QCheckBox("C2: Rouquerol 曲线单调递增")
        self.chk_c3 = QCheckBox("C3: nm 与 p/p₀(nm) 落在线性区间内")
        self.chk_c4 = QCheckBox("C4: p/p₀(nm) 计算值与插值一致")
        self.chk_c5 = QCheckBox("C5: R² 与端点误差满足要求")
        for chk in (self.chk_c1, self.chk_c2, self.chk_c3, self.chk_c4, self.chk_c5):
            chk.setChecked(True)
            p_form.addRow(chk)

        left_lay.addWidget(param_card)

        # Manual range card
        manual_card = QFrame()
        manual_card.setObjectName("Card")
        man_lay = QVBoxLayout(manual_card)
        man_lay.setContentsMargins(12, 12, 12, 12)
        man_title = QLabel("手动指定 p/p₀ 区间拟合")
        man_title.setObjectName("SectionTitle")
        man_lay.addWidget(man_title)

        man_row = QHBoxLayout()
        self.man_pmin = QDoubleSpinBox()
        self.man_pmin.setRange(0.0001, 0.90)
        self.man_pmin.setDecimals(4)
        self.man_pmin.setValue(0.05)
        self.man_pmax = QDoubleSpinBox()
        self.man_pmax.setRange(0.001, 0.95)
        self.man_pmax.setDecimals(4)
        self.man_pmax.setValue(0.30)
        man_btn = QPushButton("应用手动区间")
        man_btn.clicked.connect(self.apply_manual_range)
        man_row.addWidget(self.man_pmin)
        man_row.addWidget(QLabel("—"))
        man_row.addWidget(self.man_pmax)
        man_row.addWidget(man_btn)
        man_lay.addLayout(man_row)
        left_lay.addWidget(manual_card)

        left_lay.addStretch(1)
        left_scroll.setWidget(left_container)
        splitter.addWidget(left_scroll)

        # Right panel: Matplotlib 2x2 interactive figure
        plot_card = QFrame()
        plot_card.setObjectName("Card")
        plot_lay = QVBoxLayout(plot_card)
        plot_lay.setContentsMargins(8, 8, 8, 8)

        self.figure = Figure(figsize=(9, 6.5), dpi=100, facecolor="#FCFBF8")
        self.canvas = FigureCanvas(self.figure)
        self.toolbar = NavigationToolbar(self.canvas, self)
        self.canvas.mpl_connect("pick_event", self._on_scatter_picked)

        plot_lay.addWidget(self.toolbar)
        plot_lay.addWidget(self.canvas, 1)
        splitter.addWidget(plot_card)
        splitter.setSizes([330, 880])
        root.addWidget(splitter, 1)

    @staticmethod
    def _make_metric(grid: QGridLayout, row: int, col: int, title: str) -> QLabel:
        box = QVBoxLayout()
        lbl_t = QLabel(title)
        lbl_t.setObjectName("MetricLabel")
        lbl_v = QLabel("—")
        lbl_v.setObjectName("MetricValue")
        box.addWidget(lbl_t)
        box.addWidget(lbl_v)
        grid.addLayout(box, row, col)
        return lbl_v

    def _on_adsorbate_changed(self) -> None:
        name = self.adsorbate_cb.currentText()
        if name in ADSORBATE_CROSS_SECTIONS_NM2:
            self.sigma_spin.setValue(ADSORBATE_CROSS_SECTIONS_NM2[name])

    def _build_config(self) -> BetCriteriaConfig:
        return BetCriteriaConfig(
            adsorbate_area_nm2=self.sigma_spin.value(),
            quantity_unit=self.unit_cb.currentText(),
            min_points=self.min_pts_spin.value(),
            min_r2=self.min_r2_spin.value(),
            max_p_rel=self.max_p_spin.value(),
            max_nm_p_error_pct=self.tol_p_spin.value(),
            max_endpoint_error_pct=self.tol_p_spin.value(),
            enforce_c1_positive_c=self.chk_c1.isChecked(),
            enforce_c2_monotonic=self.chk_c2.isChecked(),
            enforce_c3_nm_in_range=self.chk_c3.isChecked(),
            enforce_c4_p_agreement=self.chk_c4.isChecked(),
            enforce_c5_r2_and_endpoint=self.chk_c5.isChecked(),
        )

    def open_isotherm_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择吸附等温线数据文件",
            "",
            "等温线数据 (*.csv *.txt *.tsv *.xls *.xlsx *.dat);;Excel 表格 (*.xls *.xlsx);;所有文件 (*.*)",
        )
        if not path:
            return
        self.load_file(path)

    def load_file(self, path: str | Path) -> None:
        try:
            ds = load_isotherm_file(path)
        except IsothermParseError as exc:
            self.ctx.notify_status(str(exc), True)
            return
        self.dataset = ds
        self.unit_cb.setCurrentText(ds.unit_hint if ds.unit_hint in QUANTITY_TO_MMOL_PER_G else "cm3/g")
        trim_note = "（已自动截取吸附分支）" if ds.desorption_trimmed else ""
        self.file_label.setText(f"{ds.name} · {len(ds.relative_pressure)} 点 {trim_note}")
        self.run_analysis()

    def load_builtin_demo(self) -> None:
        # Check if workspace BETSI sample UiO-66.csv exists; otherwise generate a realistic Type-I MOF isotherm
        candidate = (
            Path(__file__).resolve().parent.parent.parent.parent
            / "BETSI"
            / "betsi-gui-master"
            / "betsi"
            / "data"
            / "UiO-66.csv"
        )
        if candidate.exists():
            self.load_file(candidate)
            return

        # Synthetic Type-I(a) microporous MOF isotherm (BET area ~ 1250 m2/g)
        p_rel = np.concatenate(
            [
                np.geomspace(1e-4, 0.01, 12),
                np.linspace(0.012, 0.25, 24),
                np.linspace(0.28, 0.95, 14),
            ]
        )
        c_true, qm_true = 420.0, 285.0
        q_ads = (qm_true * c_true * p_rel) / ((1.0 - 0.55 * p_rel) * (1.0 + (c_true - 1.0) * p_rel))
        self.dataset = IsothermDataset(
            name="UiO-66 (内置演示等温线)",
            relative_pressure=p_rel,
            adsorbed_quantity=q_ads,
            unit_hint="cm3/g",
            raw_point_count=len(p_rel),
            desorption_trimmed=False,
        )
        self.unit_cb.setCurrentText("cm3/g")
        self.file_label.setText(f"{self.dataset.name} · {len(p_rel)} 点")
        self.run_analysis()

    def run_analysis(self) -> None:
        if self.dataset is None:
            self.ctx.notify_status("请先导入等温线数据或载入演示数据", True)
            return
        cfg = self._build_config()
        self.summary = run_bet_screening(
            self.dataset.relative_pressure,
            self.dataset.adsorbed_quantity,
            cfg,
        )
        relaxed_note = ""
        # If strict min_points (e.g. 10) yields no region on older low-resolution isotherms,
        # automatically search down to 4 points so the user gets an immediate valid fit.
        if self.summary.optimal_region is None and cfg.min_points > 4:
            for try_pts in range(cfg.min_points - 1, 3, -1):
                alt_cfg = BetCriteriaConfig(
                    adsorbate_area_nm2=cfg.adsorbate_area_nm2,
                    quantity_unit=cfg.quantity_unit,
                    min_points=try_pts,
                    min_r2=cfg.min_r2,
                    max_p_rel=cfg.max_p_rel,
                    max_nm_p_error_pct=cfg.max_nm_p_error_pct,
                    max_endpoint_error_pct=cfg.max_endpoint_error_pct,
                    enforce_c1_positive_c=cfg.enforce_c1_positive_c,
                    enforce_c2_monotonic=cfg.enforce_c2_monotonic,
                    enforce_c3_nm_in_range=cfg.enforce_c3_nm_in_range,
                    enforce_c4_p_agreement=cfg.enforce_c4_p_agreement,
                    enforce_c5_r2_and_endpoint=cfg.enforce_c5_r2_and_endpoint,
                )
                alt_summary = run_bet_screening(
                    self.dataset.relative_pressure,
                    self.dataset.adsorbed_quantity,
                    alt_cfg,
                )
                if alt_summary.optimal_region is not None:
                    self.summary = alt_summary
                    relaxed_note = f"（已自动将最少点数从 {cfg.min_points} 放宽至 {try_pts}）"
                    break

        self.active_region = self.summary.optimal_region
        self._update_metrics()
        self._draw_plots()

        n_valid = len(self.summary.valid_regions)
        if self.active_region is not None:
            self.ctx.notify_status(
                f"BET 筛选完成{relaxed_note}：共评估 {self.summary.total_evaluated} 个区间，找到 {n_valid} 个满足 Rouquerol 判据的区间，"
                f"最佳 BET = {self.active_region.bet_area_m2_g:.1f} m²/g",
                False,
            )
        else:
            self.ctx.notify_status(
                f"在当前严格判据下未找到合格区间（已评估 {self.summary.total_evaluated} 个），可尝试使用左侧「手动指定 p/p₀ 区间拟合」或放宽误差容限。",
                True,
            )

    def apply_manual_range(self) -> None:
        if self.dataset is None:
            self.ctx.notify_status("请先导入等温线数据", True)
            return
        p_min, p_max = self.man_pmin.value(), self.man_pmax.value()
        if p_min >= p_max:
            self.ctx.notify_status("手动区间下限必须小于上限", True)
            return
        cfg = self._build_config()
        try:
            res = fit_manual_range(
                self.dataset.relative_pressure,
                self.dataset.adsorbed_quantity,
                p_min,
                p_max,
                cfg,
            )
        except ValueError as exc:
            self.ctx.notify_status(str(exc), True)
            return
        if self.summary is None:
            self.summary = run_bet_screening(
                self.dataset.relative_pressure, self.dataset.adsorbed_quantity, cfg
            )
        self.active_region = res
        self._update_metrics()
        self._draw_plots()
        self.ctx.notify_status(
            f"已应用手动区间 [{res.p_min:.4f}, {res.p_max:.4f}]，BET = {res.bet_area_m2_g:.1f} m²/g",
            False,
        )

    def _update_metrics(self) -> None:
        r = self.active_region
        if r is None:
            for lbl in (self.lbl_area, self.lbl_c, self.lbl_nm, self.lbl_r2, self.lbl_range, self.lbl_err):
                lbl.setText("—")
            self.criteria_status_label.setText("判据状态：无满足条件的候选区间")
            return

        self.lbl_area.setText(f"{r.bet_area_m2_g:.1f}" if np.isfinite(r.bet_area_m2_g) else "无效")
        self.lbl_c.setText(f"{r.c_constant:.1f}" if np.isfinite(r.c_constant) else "无效")
        unit = self.summary.config.quantity_unit if self.summary else "cm3/g"
        self.lbl_nm.setText(f"{r.nm_display_unit:.2f} {unit}" if np.isfinite(r.nm_display_unit) else "—")
        self.lbl_r2.setText(f"{r.r_squared:.5f}")
        self.lbl_range.setText(f"{r.p_min:.4f} – {r.p_max:.4f}")
        self.lbl_err.setText(f"{r.p_nm_error_pct:.2f}%" if r.p_nm_error_pct is not None else "—")

        flags = [
            ("C1(C>0)", r.pass_c1),
            ("C2(单调)", r.pass_c2),
            ("C3(nm在区内)", r.pass_c3),
            ("C4(p一致)", r.pass_c4),
            ("C5(R²/端点)", r.pass_c5),
        ]
        badge_str = "  ".join(f"{'✔' if ok else '✘'}{name}" for name, ok in flags)
        self.criteria_status_label.setText(f"判据核验：{badge_str}")

    def _plot_panel(self, ax, plot_key: str, *, interactive: bool = False) -> None:
        s = self.summary
        r = self.active_region
        if s is None:
            return

        if plot_key == "isotherm":
            ax.plot(s.p_rel, s.n_display, "-o", color="#4A7C62", markersize=3.8, lw=1.5, label="吸附分支")
            if r is not None:
                sl = slice(r.start_idx, r.end_idx + 1)
                ax.plot(s.p_rel[sl], s.n_display[sl], "o", color="#D97736", markersize=5.2, label="选定 BET 区间")
                if np.isfinite(r.nm_display_unit):
                    ax.axhline(r.nm_display_unit, color="#888", ls="--", lw=1.0, label=f"nm = {r.nm_display_unit:.1f}")
            ax.set_title("1. 吸附等温线 (Adsorption Isotherm)", fontsize=10, fontweight="bold")
            ax.set_xlabel("相对压力 $p/p_0$")
            ax.set_ylabel(f"吸附量 ({s.config.quantity_unit})")
            ax.grid(alpha=0.25)
            ax.legend(fontsize=8, frameon=False)

        elif plot_key == "rouquerol":
            ax.plot(s.p_rel, s.rouquerol_y, "-o", color="#3A6B7C", markersize=3.8, lw=1.5)
            if r is not None:
                sl = slice(r.start_idx, r.end_idx + 1)
                ax.plot(s.p_rel[sl], s.rouquerol_y[sl], "o", color="#D97736", markersize=5.2, label="单调递增选区")
                ax.axvline(r.p_min, color="#D97736", ls=":", lw=1.0)
                ax.axvline(r.p_max, color="#D97736", ls=":", lw=1.0)
                ax.legend(fontsize=8, frameon=False)
            ax.set_title("2. Rouquerol 曲线 $n(1 - p/p_0)$", fontsize=10, fontweight="bold")
            ax.set_xlabel("相对压力 $p/p_0$")
            ax.set_ylabel("$n(1 - p/p_0)$ (mmol/g)")
            ax.set_xlim(0, min(1.0, max(s.config.max_p_rel * 1.4, 0.5)))
            ax.grid(alpha=0.25)

        elif plot_key == "bet_fit":
            if r is not None and np.isfinite(r.slope):
                sl = slice(r.start_idx, r.end_idx + 1)
                xs = s.p_rel[sl]
                ys = s.bet_y[sl]
                ax.scatter(xs, ys, color="#4A7C62", s=30, zorder=3, label="实验点")
                x_line = np.linspace(xs[0], xs[-1], 50)
                ax.plot(x_line, r.slope * x_line + r.intercept, "-", color="#C04A3E", lw=1.8, label=f"拟合 R²={r.r_squared:.5f}")
                ax.set_title(f"3. BET 线性拟合 (Area = {r.bet_area_m2_g:.1f} m²/g)", fontsize=10, fontweight="bold")
                ax.legend(fontsize=8, frameon=False)
            else:
                ax.text(0.5, 0.5, "无有效 BET 线性拟合", ha="center", va="center", transform=ax.transAxes, color="#888")
                ax.set_title("3. BET 线性拟合", fontsize=10, fontweight="bold")
            ax.set_xlabel("相对压力 $p/p_0$")
            ax.set_ylabel("$(p/p_0) / [n(1 - p/p_0)]$")
            ax.grid(alpha=0.25)

        elif plot_key == "candidates":
            if interactive:
                self._scatter_artist = None
            if s.valid_regions:
                areas = [reg.bet_area_m2_g for reg in s.valid_regions]
                errs = [reg.p_nm_error_pct or 0.0 for reg in s.valid_regions]
                lbl = f"合格候选区 ({len(s.valid_regions)}个，点击切换)" if interactive else f"合格候选区 ({len(s.valid_regions)}个)"
                sc = ax.scatter(
                    areas,
                    errs,
                    c="#5C8D73",
                    alpha=0.75,
                    s=36,
                    picker=interactive,
                    pickradius=6 if interactive else 0,
                    label=lbl,
                )
                if interactive:
                    self._scatter_artist = sc
                if r is not None and r.p_nm_error_pct is not None:
                    ax.scatter(
                        [r.bet_area_m2_g],
                        [r.p_nm_error_pct],
                        c="#D97736",
                        s=98,
                        marker="*",
                        zorder=5,
                        label="当前选中区间",
                    )
                ax.legend(fontsize=8, frameon=False)
            else:
                ax.text(0.5, 0.5, "当前判据下无候选点", ha="center", va="center", transform=ax.transAxes, color="#888")
            title_txt = "4. 合格候选区分布（点击圆点可切换）" if interactive else "4. 合格候选区分布"
            ax.set_title(title_txt, fontsize=10, fontweight="bold")
            ax.set_xlabel("BET 比表面积 (m²/g)")
            ax.set_ylabel("$p/p_0(n_m)$ 相对误差 (%)")
            ax.grid(alpha=0.25)

    def _draw_plots(self) -> None:
        self.figure.clear()
        if self.summary is None:
            self.canvas.draw()
            return

        for idx, key in enumerate(PLOT_KEYS, start=1):
            ax = self.figure.add_subplot(2, 2, idx)
            self._plot_panel(ax, key, interactive=(key == "candidates"))

        self.figure.tight_layout(pad=1.6)
        self.canvas.draw()

    def _on_scatter_picked(self, event) -> None:
        if self._scatter_artist is None or event.artist != self._scatter_artist or self.summary is None:
            return
        if not len(event.ind):
            return
        idx = int(event.ind[0])
        if 0 <= idx < len(self.summary.valid_regions):
            self.active_region = self.summary.valid_regions[idx]
            self._update_metrics()
            self._draw_plots()
            self.ctx.notify_status(
                f"已切换至候选区间 [{self.active_region.p_min:.4f}, {self.active_region.p_max:.4f}]，"
                f"BET = {self.active_region.bet_area_m2_g:.1f} m²/g",
                False,
            )

    def _save_single_panel_figure(self, plot_key: str, out_path: str | Path) -> None:
        fig = Figure(figsize=(6.2, 4.6), dpi=300, facecolor="#FFFFFF")
        _canvas = FigureCanvas(fig)
        ax = fig.add_subplot(1, 1, 1)
        self._plot_panel(ax, plot_key, interactive=False)
        fig.tight_layout(pad=1.2)
        fig.savefig(out_path, dpi=300, bbox_inches="tight")

    def export_combined_figure(self) -> None:
        if self.summary is None:
            self.ctx.notify_status("没有可导出的图表，请先导入数据完成计算", True)
            return
        stem = self.dataset.name if self.dataset else "BET"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出四联组合总图",
            f"{stem}_BET_组合总图.png",
            "PNG 高清图 (*.png);;PDF 矢量图 (*.pdf);;SVG 矢量图 (*.svg)",
        )
        if not path:
            return
        self.figure.savefig(path, dpi=300, bbox_inches="tight")
        self.ctx.notify_status(f"已导出四联组合图至 {path}", False)

    def export_single_figure(self, plot_key: str) -> None:
        if self.summary is None:
            self.ctx.notify_status("没有可导出的图表，请先导入数据完成计算", True)
            return
        stem = self.dataset.name if self.dataset else "BET"
        title_zh = PLOT_TITLES_ZH[plot_key]
        path, _ = QFileDialog.getSaveFileName(
            self,
            f"导出单张图片 — {title_zh}",
            f"{stem}_{title_zh}.png",
            "PNG 高清图 (*.png);;PDF 矢量图 (*.pdf);;SVG 矢量图 (*.svg)",
        )
        if not path:
            return
        self._save_single_panel_figure(plot_key, path)
        self.ctx.notify_status(f"已单独导出「{title_zh}」至 {path}", False)

    def export_all_single_figures(self) -> None:
        if self.summary is None:
            self.ctx.notify_status("没有可导出的图表，请先导入数据完成计算", True)
            return
        folder = QFileDialog.getExistingDirectory(self, "选择保存 4 张独立高清图的文件夹")
        if not folder:
            return
        stem = self.dataset.name if self.dataset else "BET"
        out_dir = Path(folder)
        for key in PLOT_KEYS:
            self._save_single_panel_figure(key, out_dir / f"{stem}_{PLOT_TITLES_ZH[key]}.png")
        self.ctx.notify_status(f"已批量导出全部 4 张 300 DPI 独立图片至 {out_dir}", False)

    def export_single_txt(self, plot_key: str) -> None:
        if self.summary is None:
            self.ctx.notify_status("没有可导出的数据，请先导入数据完成计算", True)
            return
        stem = self.dataset.name if self.dataset else "BET"
        title_zh = PLOT_TITLES_ZH[plot_key]
        path, _ = QFileDialog.getSaveFileName(
            self,
            f"导出 Origin 绘图数据 — {title_zh}",
            f"{stem}_{title_zh}.txt",
            "Origin 制表符文本 (*.txt)",
        )
        if not path:
            return
        content = build_origin_txt(plot_key, self.summary, self.active_region, sample_name=stem)
        Path(path).write_text(content, encoding="utf-8")
        self.ctx.notify_status(f"已导出 Origin 绘图数据「{title_zh}」至 {path}（可直接拖入 Origin 作图）", False)

    def export_all_origin_txt(self) -> None:
        if self.summary is None:
            self.ctx.notify_status("没有可导出的数据，请先导入数据完成计算", True)
            return
        folder = QFileDialog.getExistingDirectory(self, "选择保存 4 组 Origin 数据 (.txt) 的文件夹")
        if not folder:
            return
        stem = self.dataset.name if self.dataset else "BET"
        out_dir = Path(folder)
        for key in PLOT_KEYS:
            content = build_origin_txt(key, self.summary, self.active_region, sample_name=stem)
            (out_dir / f"{stem}_{PLOT_TITLES_ZH[key]}.txt").write_text(content, encoding="utf-8")
        self.ctx.notify_status(f"已批量导出全部 4 组 Origin 绘图数据 (.txt) 至 {out_dir}", False)

    def export_report(self) -> None:
        if self.summary is None or self.active_region is None:
            self.ctx.notify_status("请先完成有效的 BET 计算后再导出报告", True)
            return
        default_name = f"{self.dataset.name}_BET_report.json" if self.dataset else "BET_report.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 BET 分析报告", default_name, "JSON 报告 (*.json);;文本摘要 (*.txt)"
        )
        if not path:
            return
        r = self.active_region
        payload = {
            "app_version": f"v{APP_VERSION}",
            "sample": self.dataset.name if self.dataset else "",
            "bet_area_m2_g": round(r.bet_area_m2_g, 3),
            "c_constant": round(r.c_constant, 3),
            "nm_mmol_g": round(r.nm_mmol_g, 5),
            "nm_display_unit": round(r.nm_display_unit, 4),
            "quantity_unit": self.summary.config.quantity_unit,
            "adsorbate_area_nm2": self.summary.config.adsorbate_area_nm2,
            "p_min": r.p_min,
            "p_max": r.p_max,
            "num_points": r.num_points,
            "r_squared": round(r.r_squared, 6),
            "p_nm_calc": round(r.p_nm_calc, 6),
            "p_nm_interp": round(r.p_nm_interp, 6) if r.p_nm_interp is not None else None,
            "p_nm_error_pct": round(r.p_nm_error_pct, 3) if r.p_nm_error_pct is not None else None,
            "endpoint_error_pct": round(r.endpoint_error_pct, 3) if r.endpoint_error_pct is not None else None,
            "valid_candidate_count": len(self.summary.valid_regions),
        }
        p = Path(path)
        if p.suffix.lower() == ".txt":
            lines = [f"{k}: {v}" for k, v in payload.items()]
            p.write_text("\n".join(lines), encoding="utf-8")
        else:
            p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.ctx.notify_status(f"已导出 BET 分析报告至 {path}", False)
