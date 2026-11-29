"""PySide6 UI for MOF Defect Quantification (TGA Plateau + 1H NMR Integral Ratio)."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.formula_parser import FormulaParseError, calculate_molar_mass
from core.plugin_base import AppContext
from plugins.mof_defects.engine import (
    MOF_TEMPLATES,
    NmrDefectOutput,
    TgaDefectOutput,
    compute_nmr_defects,
    compute_tga_defects,
)


class MofDefectsWidget(QWidget):
    """Tabbed UI for TGA plateau defect analysis and 1H NMR modulator/linker analysis."""

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self._last_tga: TgaDefectOutput | None = None
        self._last_nmr: NmrDefectOutput | None = None
        self._build_ui()
        self._on_template_changed(0)
        self._load_uio66_100ac_example()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tga_tab(), "TGA 热重平台法 (通用可配置)")
        self.tabs.addTab(self._build_nmr_tab(), "1H NMR 峰面积比法 & TGA-NMR 联用")
        root.addWidget(self.tabs, 1)

    # ------------------------------------------------------------------ TGA Tab
    def _build_tga_tab(self) -> QWidget:
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(14)

        # Left input card
        left = QFrame()
        left.setObjectName("Card")
        l_lay = QVBoxLayout(left)
        l_lay.setContentsMargins(14, 14, 14, 14)
        l_lay.setSpacing(10)

        title = QLabel("MOF 模板与 TGA 平台参数")
        title.setObjectName("SectionTitle")
        l_lay.addWidget(title)

        form = QFormLayout()
        form.setSpacing(9)

        self.tpl_combo = QComboBox()
        for tpl in MOF_TEMPLATES:
            self.tpl_combo.addItem(tpl.name, tpl)
        self.tpl_combo.addItem("自定义 MOF 化学式", None)
        self.tpl_combo.currentIndexChanged.connect(self._on_template_changed)
        form.addRow("选择 MOF 模板：", self.tpl_combo)

        self.ideal_formula_edit = QLineEdit()
        self.ideal_formula_edit.editingFinished.connect(self._update_formula_mws)
        form.addRow("理想去羟基骨架化学式：", self.ideal_formula_edit)

        self.residue_formula_edit = QLineEdit()
        self.residue_formula_edit.editingFinished.connect(self._update_formula_mws)
        form.addRow("高温最终残渣化学式：", self.residue_formula_edit)

        self.mw_preview_label = QLabel("M_ideal = —  |  M_residue = —")
        self.mw_preview_label.setObjectName("MutedLabel")
        form.addRow("自动解析分子量：", self.mw_preview_label)

        self.ideal_linkers_edit = QLineEdit("6")
        form.addRow("理想配体数 (N_ideal)：", self.ideal_linkers_edit)

        self.linker_charge_edit = QLineEdit("2")
        form.addRow("单配体电荷/配位数：", self.linker_charge_edit)

        self.w_end_edit = QLineEdit("100")
        form.addRow("TGA 终点残重 (W_end)：", self.w_end_edit)

        self.w_exp_edit = QLineEdit("200.8")
        form.addRow("配体燃烧前平台重 (W_exp)：", self.w_exp_edit)

        l_lay.addLayout(form)

        self.tpl_note_label = QLabel("")
        self.tpl_note_label.setWordWrap(True)
        self.tpl_note_label.setObjectName("MutedLabel")
        l_lay.addWidget(self.tpl_note_label)

        btns = QHBoxLayout()
        calc_btn = QPushButton("计算 TGA 缺陷数")
        calc_btn.setObjectName("PrimaryButton")
        calc_btn.clicked.connect(self.run_tga_calc)

        ex_btn = QPushButton("载入 UiO-66 100Ac 文献示例")
        ex_btn.clicked.connect(self._load_uio66_100ac_example)

        sync_btn = QPushButton("将结果同步至 NMR 联用 →")
        sync_btn.clicked.connect(self._sync_tga_to_nmr)

        btns.addWidget(calc_btn)
        btns.addWidget(ex_btn)
        btns.addWidget(sync_btn)
        l_lay.addLayout(btns)
        l_lay.addStretch(1)

        # Right results card
        right = QFrame()
        right.setObjectName("SummaryCard")
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(16, 16, 16, 16)
        r_lay.setSpacing(12)

        r_title = QLabel("TGA 缺陷定量结果")
        r_title.setObjectName("SectionTitle")
        r_lay.addWidget(r_title)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.tga_missing = self._make_metric(grid, 0, 0, "每簇缺失配体数 x")
        self.tga_pct = self._make_metric(grid, 0, 1, "配体缺失率 (%)")
        self.tga_rem = self._make_metric(grid, 1, 0, "平均保留配体数 (N - x)")
        self.tga_cn = self._make_metric(grid, 1, 1, "平均簇配位数 (CN)")
        self.tga_wideal = self._make_metric(grid, 2, 0, "理论无缺陷平台 W_ideal")
        self.tga_wlinker = self._make_metric(grid, 2, 1, "单个配体重量贡献 ΔW")
        r_lay.addLayout(grid)

        self.tga_formula_out = QLabel("推算平均组成：—")
        self.tga_formula_out.setStyleSheet("font-size: 14px; font-weight: 700; color: #233029;")
        r_lay.addWidget(self.tga_formula_out)

        self.tga_warning_lbl = QLabel("")
        self.tga_warning_lbl.setWordWrap(True)
        self.tga_warning_lbl.setStyleSheet("color: #B54A44; font-weight: 500;")
        r_lay.addWidget(self.tga_warning_lbl)

        copy_tga_btn = QPushButton("复制 TGA 计算摘要")
        copy_tga_btn.clicked.connect(self._copy_tga_summary)
        r_lay.addWidget(copy_tga_btn)
        r_lay.addStretch(1)

        outer.addWidget(left, 5)
        outer.addWidget(right, 5)
        return page

    # ------------------------------------------------------------------ NMR Tab
    def _build_nmr_tab(self) -> QWidget:
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(14)

        left = QFrame()
        left.setObjectName("Card")
        l_lay = QVBoxLayout(left)
        l_lay.setContentsMargins(14, 14, 14, 14)
        l_lay.setSpacing(10)

        title = QLabel("消解液 1H NMR 积分参数")
        title.setObjectName("SectionTitle")
        l_lay.addWidget(title)

        form = QFormLayout()
        form.setSpacing(9)

        self.nmr_linker_preset = QComboBox()
        self.nmr_linker_preset.addItems(
            [
                "BDC (对苯二甲酸, 苯环 4H)",
                "BDC-NH2 (2-氨基对苯二甲酸, 苯环 3H)",
                "BPDC (联苯二甲酸, 苯环 8H)",
                "BTC (均苯三甲酸, 苯环 3H)",
                "自定义配体质子数",
            ]
        )
        self.nmr_linker_preset.currentIndexChanged.connect(self._on_nmr_preset_changed)
        form.addRow("配体信号预设：", self.nmr_linker_preset)

        self.nmr_mod_preset = QComboBox()
        self.nmr_mod_preset.addItems(
            [
                "甲酸 (Formate, -CHO 1H)",
                "乙酸/冰醋酸 (Acetate, -CH3 3H)",
                "苯甲酸 (Benzoate, 邻位 2H)",
                "苯甲酸 (Benzoate, 苯环总 5H)",
                "自定义调节剂质子数",
            ]
        )
        self.nmr_mod_preset.currentIndexChanged.connect(self._on_nmr_preset_changed)
        form.addRow("调节剂信号预设：", self.nmr_mod_preset)

        self.nmr_i_linker = QLineEdit("4.00")
        form.addRow("配体峰积分面积 (I_linker)：", self.nmr_i_linker)

        self.nmr_h_linker = QLineEdit("4")
        form.addRow("配体对应等效质子数 (H_linker)：", self.nmr_h_linker)

        self.nmr_i_mod = QLineEdit("1.15")
        form.addRow("调节剂峰积分面积 (I_mod)：", self.nmr_i_mod)

        self.nmr_h_mod = QLineEdit("3")
        form.addRow("调节剂对应等效质子数 (H_mod)：", self.nmr_h_mod)

        self.nmr_n_ideal = QLineEdit("6")
        form.addRow("每簇理想配体数 (N_ideal)：", self.nmr_n_ideal)

        self.nmr_z_linker = QLineEdit("2")
        form.addRow("配体配位电荷数 (z_L)：", self.nmr_z_linker)

        self.nmr_z_mod = QLineEdit("1")
        form.addRow("调节剂配位电荷数 (z_M)：", self.nmr_z_mod)

        self.nmr_tga_x = QLineEdit("")
        self.nmr_tga_x.setPlaceholderText("可选：填入 TGA 测得 x 进行联用拆分")
        form.addRow("联用 TGA 缺失配体数 x (可选)：", self.nmr_tga_x)

        l_lay.addLayout(form)

        nmr_calc_btn = QPushButton("计算 1H NMR 缺陷与调节剂封端")
        nmr_calc_btn.setObjectName("PrimaryButton")
        nmr_calc_btn.clicked.connect(self.run_nmr_calc)
        l_lay.addWidget(nmr_calc_btn)
        l_lay.addStretch(1)

        # Right results
        right = QFrame()
        right.setObjectName("SummaryCard")
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(16, 16, 16, 16)
        r_lay.setSpacing(12)

        r_title = QLabel("1H NMR 缺陷定量结果")
        r_title.setObjectName("SectionTitle")
        r_lay.addWidget(r_title)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.nmr_ratio = self._make_metric(grid, 0, 0, "调节剂 / 配体摩尔比 R")
        self.nmr_x = self._make_metric(grid, 0, 1, "纯 NMR 推算缺失配体 x")
        self.nmr_y = self._make_metric(grid, 1, 0, "每簇调节剂数 y")
        self.nmr_pct = self._make_metric(grid, 1, 1, "纯 NMR 缺失率 (%)")
        r_lay.addLayout(grid)

        self.nmr_joint_label = QLabel(
            "TGA + NMR 联用拆分：填入左侧「TGA 缺失配体数 x」后，可自动区分“调节剂封端缺陷”与“-OH/H₂O 封端缺陷”。"
        )
        self.nmr_joint_label.setWordWrap(True)
        self.nmr_joint_label.setStyleSheet(
            "background-color: #FCFBF8; border: 1px solid #CFD9D2; border-radius: 8px; padding: 10px;"
        )
        r_lay.addWidget(self.nmr_joint_label)
        r_lay.addStretch(1)

        outer.addWidget(left, 5)
        outer.addWidget(right, 5)
        return page

    @staticmethod
    def _make_metric(grid: QGridLayout, row: int, col: int, title: str) -> QLabel:
        box = QVBoxLayout()
        lt = QLabel(title)
        lt.setObjectName("MetricLabel")
        lv = QLabel("—")
        lv.setObjectName("MetricValue")
        box.addWidget(lt)
        box.addWidget(lv)
        grid.addLayout(box, row, col)
        return lv

    def _on_template_changed(self, _index: int) -> None:
        tpl = self.tpl_combo.currentData()
        if tpl is not None:
            self.ideal_formula_edit.setText(tpl.ideal_formula)
            self.residue_formula_edit.setText(tpl.residue_formula)
            self.ideal_linkers_edit.setText(f"{tpl.ideal_linkers:g}")
            self.linker_charge_edit.setText(str(tpl.linker_charge))
            self.tpl_note_label.setText(tpl.notes)
        else:
            self.tpl_note_label.setText("自定义模式：输入任意去羟基理想骨架化学式与最终氧化物残渣化学式，程序将自动计算分子量。")
        self._update_formula_mws()

    def _update_formula_mws(self) -> tuple[float | None, float | None]:
        try:
            mw_ideal = calculate_molar_mass(self.ideal_formula_edit.text().strip())
            mw_res = calculate_molar_mass(self.residue_formula_edit.text().strip())
            self.mw_preview_label.setText(f"M_ideal = {mw_ideal:.2f} g/mol  |  M_residue = {mw_res:.2f} g/mol")
            return mw_ideal, mw_res
        except FormulaParseError as exc:
            self.mw_preview_label.setText(f"化学式解析错误：{exc}")
            return None, None

    def _load_uio66_100ac_example(self) -> None:
        self.tpl_combo.setCurrentIndex(0)
        self.w_end_edit.setText("100")
        self.w_exp_edit.setText("200.8")
        self.run_tga_calc()
        self.run_nmr_calc()

    def run_tga_calc(self) -> None:
        mw_ideal, mw_res = self._update_formula_mws()
        if mw_ideal is None or mw_res is None:
            self.ctx.notify_status("请先修正理想骨架或残渣化学式", True)
            return
        try:
            w_end = float(self.w_end_edit.text().strip())
            w_exp = float(self.w_exp_edit.text().strip())
            n_ideal = float(self.ideal_linkers_edit.text().strip())
            z_linker = int(float(self.linker_charge_edit.text().strip()))
        except ValueError:
            self.ctx.notify_status("TGA 参数中存在非数字输入", True)
            return

        tpl = self.tpl_combo.currentData()
        try:
            out = compute_tga_defects(
                end_weight=w_end,
                plateau_weight=w_exp,
                ideal_molar_mass=mw_ideal,
                residue_molar_mass=mw_res,
                ideal_linkers=n_ideal,
                linker_name=tpl.linker_name if tpl else "L",
                cluster_prefix=tpl.cluster_prefix if tpl else "M_cluster",
                oxygen_base=tpl.oxygen_base if tpl else 6.0,
                linker_charge=z_linker,
            )
        except ValueError as exc:
            self.ctx.notify_status(str(exc), True)
            return

        self._last_tga = out
        self.tga_missing.setText(f"{out.missing_linkers:.3f}")
        self.tga_pct.setText(f"{out.defect_percent:.2f}%")
        self.tga_rem.setText(f"{out.remaining_linkers:.3f}")
        self.tga_cn.setText(f"{out.coordination_number:.2f}")
        self.tga_wideal.setText(f"{out.ideal_plateau_weight:.2f}")
        self.tga_wlinker.setText(f"{out.weight_per_linker:.2f}")
        self.tga_formula_out.setText(f"推算平均组成：{out.composition_formula}")
        self.tga_warning_lbl.setText(out.warning_note)
        self.ctx.notify_status(f"TGA 缺陷计算完成：x = {out.missing_linkers:.3f} ({out.defect_percent:.1f}%)", False)

    def _sync_tga_to_nmr(self) -> None:
        if self._last_tga is None:
            self.run_tga_calc()
        if self._last_tga is not None:
            self.nmr_tga_x.setText(f"{self._last_tga.missing_linkers:.4f}")
            self.nmr_n_ideal.setText(self.ideal_linkers_edit.text().strip())
            self.nmr_z_linker.setText(self.linker_charge_edit.text().strip())
            self.tabs.setCurrentIndex(1)
            self.run_nmr_calc()

    def _copy_tga_summary(self) -> None:
        if self._last_tga is None:
            return
        o = self._last_tga
        text = (
            f"MOF 模板: {self.tpl_combo.currentText()}\n"
            f"理想平台 W_ideal: {o.ideal_plateau_weight:.2f}\n"
            f"单配体重量贡献 ΔW: {o.weight_per_linker:.2f}\n"
            f"保留配体数: {o.remaining_linkers:.3f}\n"
            f"缺失配体数 x: {o.missing_linkers:.3f} ({o.defect_percent:.2f}%)\n"
            f"平均配位数 CN: {o.coordination_number:.2f}\n"
            f"推算平均组成: {o.composition_formula}"
        )
        QGuiApplication.clipboard().setText(text)
        self.ctx.notify_status("已复制 TGA 缺陷计算摘要到剪贴板", False)

    def _on_nmr_preset_changed(self) -> None:
        l_map = {0: "4", 1: "3", 2: "8", 3: "3"}
        m_map = {0: "1", 1: "3", 2: "2", 3: "5"}
        if self.nmr_linker_preset.currentIndex() in l_map:
            self.nmr_h_linker.setText(l_map[self.nmr_linker_preset.currentIndex()])
        if self.nmr_mod_preset.currentIndex() in m_map:
            self.nmr_h_mod.setText(m_map[self.nmr_mod_preset.currentIndex()])

    def run_nmr_calc(self) -> None:
        try:
            i_l = float(self.nmr_i_linker.text().strip())
            h_l = float(self.nmr_h_linker.text().strip())
            i_m = float(self.nmr_i_mod.text().strip())
            h_m = float(self.nmr_h_mod.text().strip())
            n_id = float(self.nmr_n_ideal.text().strip())
            z_l = float(self.nmr_z_linker.text().strip())
            z_m = float(self.nmr_z_mod.text().strip())
            tga_text = self.nmr_tga_x.text().strip()
            tga_x = float(tga_text) if tga_text else None
        except ValueError:
            self.ctx.notify_status("NMR 输入参数必须为有效数字", True)
            return

        try:
            out = compute_nmr_defects(
                linker_integral=i_l,
                linker_protons=h_l,
                modulator_integral=i_m,
                modulator_protons=h_m,
                ideal_linkers=n_id,
                linker_charge=z_l,
                modulator_charge=z_m,
                tga_missing_linkers=tga_x,
            )
        except ValueError as exc:
            self.ctx.notify_status(str(exc), True)
            return

        self._last_nmr = out
        self.nmr_ratio.setText(f"{out.modulator_to_linker_ratio:.4f}")
        self.nmr_x.setText(f"{out.nmr_only_missing_linkers:.3f}")
        self.nmr_y.setText(f"{out.nmr_only_modulators_per_cluster:.3f}")
        self.nmr_pct.setText(f"{out.nmr_only_defect_percent:.2f}%")

        if out.joint_modulators_per_cluster is not None:
            cap_str = f"{out.joint_modulator_capping_pct:.1f}%" if out.joint_modulator_capping_pct is not None else "—"
            self.nmr_joint_label.setText(
                f"【TGA + 1H NMR 联用拆分结果】\n"
                f"• 每簇实际调节剂数 y = {out.joint_modulators_per_cluster:.3f}\n"
                f"• 由调节剂封端的配体缺失数 = {out.joint_modulator_capped_defects:.3f} (占总缺陷 {cap_str})\n"
                f"• 由 -OH / H₂O 封端的配体缺失数 = {out.joint_oh_capped_defects:.3f}"
            )
        else:
            self.nmr_joint_label.setText(
                "TGA + NMR 联用拆分：未输入 TGA x 值（当前仅按 100% 调节剂电荷补偿模型推算纯 NMR 缺陷数）。"
            )
        self.ctx.notify_status(f"1H NMR 计算完成：调节剂/配体摩尔比 R = {out.modulator_to_linker_ratio:.4f}", False)
