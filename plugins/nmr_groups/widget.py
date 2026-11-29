"""PySide6 UI for Digested MOF 1H-NMR Multi-Peak Functional Group Quantification."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSplitter,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from core.plugin_base import AppContext
from plugins.nmr_groups.engine import (
    NmrPeakInput,
    NmrQuantificationSummary,
    compute_complementary_count,
    quantify_nmr_groups,
)


@dataclass
class _PeakRowWidgets:
    row_id: int
    ref_radio: QRadioButton
    name_edit: QLineEdit
    shift_edit: QLineEdit
    integral_edit: QLineEdit
    protons_edit: QLineEdit
    charge_edit: QLineEdit
    ratio_label: QLabel
    count_label: QLabel
    frac_label: QLabel
    del_btn: QPushButton


class NmrGroupsWidget(QWidget):
    """Multi-peak digested MOF 1H-NMR stoichiometry calculator."""

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self._next_id = 1
        self._rows: dict[int, _PeakRowWidgets] = {}
        self._order: list[int] = []
        self._ref_id: int | None = None
        self._ref_group = QButtonGroup(self)
        self._last_summary: NmrQuantificationSummary | None = None

        self._build_ui()
        self.load_cceg1_example()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Toolbar
        bar = QHBoxLayout()
        add_btn = QPushButton("+ 添加核磁峰")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(lambda: self.add_peak_row(name="新基团", integral="1.0", protons="1"))

        cceg_btn = QPushButton("载入 CCEG-1 文献示例 (Chem. Sci. 2026)")
        cceg_btn.clicked.connect(self.load_cceg1_example)

        calc_btn = QPushButton("重新计算")
        calc_btn.clicked.connect(self.recalculate)

        copy_btn = QPushButton("复制结果表 (TSV)")
        copy_btn.clicked.connect(self.copy_tsv)

        bar.addWidget(add_btn)
        bar.addWidget(cceg_btn)
        bar.addWidget(calc_btn)
        bar.addWidget(copy_btn)
        bar.addStretch(1)

        ref_lbl = QLabel("基准基团在分子式中的个数 N_ref：")
        self.ref_count_edit = QLineEdit("6")
        self.ref_count_edit.setFixedWidth(72)
        self.ref_count_edit.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.ref_count_edit.editingFinished.connect(self.recalculate)
        bar.addWidget(ref_lbl)
        bar.addWidget(self.ref_count_edit)
        root.addLayout(bar)

        # Main horizontal splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Left: multi-peak table
        left_card = QFrame()
        left_card.setObjectName("Card")
        l_lay = QVBoxLayout(left_card)
        l_lay.setContentsMargins(10, 10, 10, 10)

        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            [
                "基准",
                "基团名称",
                "δ (ppm)",
                "峰面积 I",
                "质子数 H",
                "电荷 z",
                "摩尔比 R",
                "基团个数 N",
                "摩尔占比",
                "",
            ]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        hdr = self.table.horizontalHeader()
        widths = [46, 130, 74, 86, 72, 64, 84, 96, 78, 36]
        for idx, w in enumerate(widths):
            self.table.setColumnWidth(idx, w)
            mode = QHeaderView.ResizeMode.Stretch if idx == 1 else QHeaderView.ResizeMode.Fixed
            hdr.setSectionResizeMode(idx, mode)
        l_lay.addWidget(self.table)

        formula_hint = QLabel(
            "计算公式：Rᵢ = (Iᵢ / Hᵢ) ÷ (I_ref / H_ref)，基团个数 Nᵢ = N_ref × Rᵢ。"
            "（如 CCEG-1 中 PTA²⁻ 设为 6，CH₃O⁻ 峰面积 2.17/3H 与 PTA²⁻ 1.00/4H 比值对应 17.36 个 CH₃O⁻）"
        )
        formula_hint.setObjectName("MutedLabel")
        formula_hint.setWordWrap(True)
        l_lay.addWidget(formula_hint)
        splitter.addWidget(left_card)

        # Right: complementary site & charge balance card
        right_card = QFrame()
        right_card.setObjectName("Card")
        right_card.setMinimumWidth(300)
        right_card.setMaximumWidth(370)
        r_lay = QVBoxLayout(right_card)
        r_lay.setContentsMargins(14, 14, 14, 14)
        r_lay.setSpacing(10)

        r_title = QLabel("互补位点与电荷守恒反推（可选）")
        r_title.setObjectName("SectionTitle")
        r_lay.addWidget(r_title)

        r_sub = QLabel(
            "参照文献 CCEG-1 分子式推演流程：当核磁无法直接定量某些无机基团（如 μ-OH⁻、抗衡 Cl⁻）时，"
            "可根据簇的总配位位点或总正电荷自动反推其余互补基团个数。"
        )
        r_sub.setObjectName("MutedLabel")
        r_sub.setWordWrap(True)
        r_lay.addWidget(r_sub)

        form = QFormLayout()
        form.setSpacing(8)

        self.site_total_edit = QLineEdit("56")
        self.site_total_edit.editingFinished.connect(self._update_complementary)
        form.addRow("总互补配位位点数 (如 OR⁻=56)：", self.site_total_edit)

        self.site_group_cb = QComboBox()
        self.site_group_cb.currentIndexChanged.connect(self._update_complementary)
        form.addRow("已测占位数基团 (如 CH3O⁻)：", self.site_group_cb)

        self.site_comp_name = QLineEdit("OH⁻")
        self.site_comp_name.editingFinished.connect(self._update_complementary)
        form.addRow("互补基团名称：", self.site_comp_name)

        self.charge_total_edit = QLineEdit("4")
        self.charge_total_edit.editingFinished.connect(self._update_complementary)
        form.addRow("骨架净正电荷 (如 +4)：", self.charge_total_edit)

        self.anion_group_cb = QComboBox()
        self.anion_group_cb.currentIndexChanged.connect(self._update_complementary)
        form.addRow("已测抗衡阴离子 (如 OAc⁻)：", self.anion_group_cb)

        self.anion_comp_name = QLineEdit("Cl⁻")
        self.anion_comp_name.editingFinished.connect(self._update_complementary)
        form.addRow("互补抗衡离子名称：", self.anion_comp_name)

        r_lay.addLayout(form)

        # Output summary box
        summary_box = QFrame()
        summary_box.setObjectName("SummaryCard")
        s_lay = QVBoxLayout(summary_box)
        s_lay.setContentsMargins(12, 12, 12, 12)
        self.summary_label = QLabel("等待计算...")
        self.summary_label.setWordWrap(True)
        s_lay.addWidget(self.summary_label)
        r_lay.addWidget(summary_box)

        r_lay.addStretch(1)
        splitter.addWidget(right_card)
        splitter.setSizes([840, 330])
        root.addWidget(splitter, 1)

    def add_peak_row(
        self,
        *,
        name: str = "",
        shift: str = "",
        integral: str = "",
        protons: str = "1",
        charge: str = "0",
        is_ref: bool = False,
    ) -> int:
        rid = self._next_id
        self._next_id += 1
        row_idx = self.table.rowCount()
        self.table.insertRow(row_idx)
        self.table.setRowHeight(row_idx, 36)

        radio = QRadioButton()
        self._ref_group.addButton(radio, rid)
        rad_wrap = QWidget()
        rad_lay = QHBoxLayout(rad_wrap)
        rad_lay.setContentsMargins(0, 0, 0, 0)
        rad_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rad_lay.addWidget(radio)
        radio.toggled.connect(lambda checked, i=rid: checked and self._set_ref(i))

        name_e = QLineEdit(name)
        shift_e = QLineEdit(shift)
        shift_e.setAlignment(Qt.AlignmentFlag.AlignRight)
        int_e = QLineEdit(integral)
        int_e.setAlignment(Qt.AlignmentFlag.AlignRight)
        h_e = QLineEdit(protons)
        h_e.setAlignment(Qt.AlignmentFlag.AlignRight)
        z_e = QLineEdit(charge)
        z_e.setAlignment(Qt.AlignmentFlag.AlignRight)

        ratio_l = QLabel("—")
        ratio_l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        count_l = QLabel("—")
        count_l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        count_l.setStyleSheet("font-weight: 700; color: #4A7C62;")
        frac_l = QLabel("—")
        frac_l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        del_b = QPushButton("×")
        del_b.setObjectName("DangerButton")
        del_b.setFixedWidth(28)
        del_b.clicked.connect(lambda _=False, i=rid: self.remove_peak_row(i))

        rw = _PeakRowWidgets(
            row_id=rid,
            ref_radio=radio,
            name_edit=name_e,
            shift_edit=shift_e,
            integral_edit=int_e,
            protons_edit=h_e,
            charge_edit=z_e,
            ratio_label=ratio_l,
            count_label=count_l,
            frac_label=frac_l,
            del_btn=del_b,
        )
        self._rows[rid] = rw
        self._order.append(rid)

        self.table.setCellWidget(row_idx, 0, rad_wrap)
        self.table.setCellWidget(row_idx, 1, name_e)
        self.table.setCellWidget(row_idx, 2, shift_e)
        self.table.setCellWidget(row_idx, 3, int_e)
        self.table.setCellWidget(row_idx, 4, h_e)
        self.table.setCellWidget(row_idx, 5, z_e)
        self.table.setCellWidget(row_idx, 6, ratio_l)
        self.table.setCellWidget(row_idx, 7, count_l)
        self.table.setCellWidget(row_idx, 8, frac_l)
        self.table.setCellWidget(row_idx, 9, del_b)

        for e in (name_e, shift_e, int_e, h_e, z_e):
            e.editingFinished.connect(self.recalculate)

        if is_ref or self._ref_id is None:
            self._ref_id = rid
            radio.setChecked(True)

        return rid

    def remove_peak_row(self, rid: int) -> None:
        if rid not in self._rows:
            return
        idx = self._order.index(rid)
        self.table.removeRow(idx)
        self._order.remove(rid)
        del self._rows[rid]
        if self._ref_id == rid:
            self._ref_id = self._order[0] if self._order else None
            if self._ref_id is not None:
                self._rows[self._ref_id].ref_radio.setChecked(True)
        self.recalculate()

    def _set_ref(self, rid: int) -> None:
        self._ref_id = rid
        self.recalculate()

    def load_cceg1_example(self) -> None:
        """Load the exact NaOH-D2O digested 1H-NMR data of CCEG-1 (Fig. S6, Chem. Sci. 2026)."""
        self.table.setRowCount(0)
        self._rows.clear()
        self._order.clear()
        self._ref_id = None

        self.ref_count_edit.setText("6")
        self.add_peak_row(name="PTA²⁻ (对苯二甲酸)", shift="7.60", integral="1.00", protons="4", charge="-2", is_ref=True)
        self.add_peak_row(name="CH3O⁻ (甲氧基)", shift="3.03", integral="2.17", protons="3", charge="-1")
        self.add_peak_row(name="OAc⁻ (乙酸根)", shift="1.63", integral="0.05", protons="3", charge="-1")

        self.site_total_edit.setText("56")
        self.site_comp_name.setText("OH⁻")
        self.charge_total_edit.setText("4")
        self.anion_comp_name.setText("Cl⁻")

        self.recalculate()
        # Select CH3O- and OAc- in complementary dropdowns
        if self.site_group_cb.count() >= 3:
            self.site_group_cb.setCurrentIndex(2)  # CH3O-
        if self.anion_group_cb.count() >= 4:
            self.anion_group_cb.setCurrentIndex(3)  # OAc-
        self._update_complementary()
        self.ctx.notify_status("已载入 CCEG-1 (Chem. Sci. 2026, Fig. S6) 消解核磁示例：CH3O⁻:PTA²⁻ = 17.36:6，OAc⁻ = 0.40", False)

    def recalculate(self) -> None:
        if not self._order:
            return
        try:
            ref_count = float(self.ref_count_edit.text().strip())
        except ValueError:
            self.ctx.notify_status("基准基团个数 N_ref 必须为有效数字", True)
            return

        peaks: list[NmrPeakInput] = []
        for rid in self._order:
            rw = self._rows[rid]
            name = rw.name_edit.text().strip() or f"基团 {rid}"
            try:
                integral = float(rw.integral_edit.text().strip())
                protons = float(rw.protons_edit.text().strip())
                shift_txt = rw.shift_edit.text().strip()
                shift = float(shift_txt) if shift_txt else None
                charge_txt = rw.charge_edit.text().strip()
                charge = float(charge_txt) if charge_txt else 0.0
            except ValueError:
                self.ctx.notify_status(f"基团「{name}」存在非数字输入", True)
                return
            peaks.append(
                NmrPeakInput(
                    group_name=name,
                    integral=integral,
                    protons=protons,
                    chemical_shift_ppm=shift,
                    charge=charge,
                    is_reference=(rid == self._ref_id),
                )
            )

        try:
            summary = quantify_nmr_groups(peaks, ref_count)
        except ValueError as exc:
            self.ctx.notify_status(str(exc), True)
            return

        self._last_summary = summary
        for rid, res in zip(self._order, summary.results):
            rw = self._rows[rid]
            rw.ratio_label.setText(f"{res.molar_ratio_to_ref:.4f}")
            rw.count_label.setText(f"{res.group_count:.2f}")
            rw.frac_label.setText(f"{res.molar_fraction_pct:.1f}%")

        # Refresh complementary selectors preserving current selection text
        prev_site = self.site_group_cb.currentText()
        prev_anion = self.anion_group_cb.currentText()
        self.site_group_cb.blockSignals(True)
        self.anion_group_cb.blockSignals(True)
        self.site_group_cb.clear()
        self.anion_group_cb.clear()
        self.site_group_cb.addItem("（不使用）", None)
        self.anion_group_cb.addItem("（不使用）", None)
        for res in summary.results:
            self.site_group_cb.addItem(res.group_name, res.group_count)
            self.anion_group_cb.addItem(res.group_name, res.group_count)
        idx_s = self.site_group_cb.findText(prev_site)
        if idx_s >= 0:
            self.site_group_cb.setCurrentIndex(idx_s)
        idx_a = self.anion_group_cb.findText(prev_anion)
        if idx_a >= 0:
            self.anion_group_cb.setCurrentIndex(idx_a)
        self.site_group_cb.blockSignals(False)
        self.anion_group_cb.blockSignals(False)

        self._update_complementary()

    def _update_complementary(self) -> None:
        if self._last_summary is None:
            return
        lines = [f"【1H-NMR 定量汇总（基准 {self._last_summary.reference_name} = {self._last_summary.reference_count:g}）】"]
        for res in self._last_summary.results:
            lines.append(f"• {res.group_name}: {res.group_count:.2f} 个 (比值 {res.molar_ratio_to_ref:.3f})")

        # Optional site balance
        site_occ = self.site_group_cb.currentData()
        if site_occ is not None:
            try:
                total_sites = float(self.site_total_edit.text().strip())
                rem = compute_complementary_count(total_sites, float(site_occ))
                cname = self.site_comp_name.text().strip() or "互补基团"
                lines.append(f"\n【位点守恒反推】")
                lines.append(f"• {cname} = {total_sites:g} - {site_occ:.2f} = {rem:.2f} (取整约 {round(rem)})")
            except ValueError:
                pass

        # Optional counter-ion charge balance
        anion_occ = self.anion_group_cb.currentData()
        if anion_occ is not None:
            try:
                total_q = float(self.charge_total_edit.text().strip())
                rem_q = compute_complementary_count(total_q, float(anion_occ))
                aname = self.anion_comp_name.text().strip() or "互补阴离子"
                lines.append(f"\n【电荷守恒反推】")
                lines.append(f"• {aname} = {total_q:g} - {anion_occ:.2f} = {rem_q:.2f}")
            except ValueError:
                pass

        self.summary_label.setText("\n".join(lines))

    def copy_tsv(self) -> None:
        if self._last_summary is None:
            return
        lines = ["基团名称\tδ(ppm)\t峰面积I\t质子数H\t单质子信号(I/H)\t相对基准摩尔比\t分子式基团个数\t摩尔占比(%)"]
        for r in self._last_summary.results:
            shift_s = f"{r.chemical_shift_ppm:.2f}" if r.chemical_shift_ppm is not None else ""
            lines.append(
                f"{r.group_name}\t{shift_s}\t{r.integral:g}\t{r.protons:g}\t"
                f"{r.normalized_per_proton:.4f}\t{r.molar_ratio_to_ref:.4f}\t"
                f"{r.group_count:.3f}\t{r.molar_fraction_pct:.2f}"
            )
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.ctx.notify_status("已复制 1H-NMR 基团定量表到剪贴板", False)
