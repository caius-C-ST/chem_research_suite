"""PySide6 UI for the Stoichiometry & Equivalent Calculator plugin.

Features instant offline name->formula autocomplete, automatic recognition and
filling of formula/MW/density on name entry, and optional non-blocking PubChem
online fallback when networking is enabled.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QCompleter,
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

from core.chemical_resolver import ChemicalEntry
from core.formula_parser import FormulaParseError
from core.plugin_base import AppContext
from plugins.stoichiometry.engine import (
    AMOUNT_UNITS,
    CONCENTRATION_UNITS,
    DENSITY_UNITS,
    MASS_UNITS,
    VOLUME_UNITS,
    ReagentMode,
    ReagentRecord,
    format_sig,
    synchronize_equivalents,
)


class _LookupSignals(QObject):
    finished = Signal(int, str, object)  # row_id, query, ChemicalEntry | None


class _OnlineLookupTask(QRunnable):
    """Background PubChem query so the UI never freezes."""

    def __init__(self, row_id: int, query: str, resolver) -> None:
        super().__init__()
        self.row_id = row_id
        self.query = query
        self.resolver = resolver
        self.signals = _LookupSignals()

    def run(self) -> None:
        entry = None
        try:
            entry = self.resolver.resolve_online_pubchem(self.query)
        except Exception:
            entry = None
        self.signals.finished.emit(self.row_id, self.query, entry)


@dataclass
class _RowWidgets:
    record: ReagentRecord
    ref_radio: QRadioButton
    name_edit: QLineEdit
    formula_edit: QLineEdit
    mw_edit: QLineEdit
    amount_edit: QLineEdit
    amount_unit: QComboBox
    mass_edit: QLineEdit
    mass_unit: QComboBox
    eq_edit: QLineEdit
    delete_btn: QPushButton


class StoichiometryWidget(QWidget):
    """Main widget for multi-reagent stoichiometry and equivalent calculations."""

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self._next_row_id = 1
        self._rows: dict[int, _RowWidgets] = {}
        self._row_order: list[int] = []
        self._selected_row_id: int | None = None
        self._reference_row_id: int | None = None
        self._guard = False
        self._pool = QThreadPool.globalInstance()
        self._ref_group = QButtonGroup(self)
        self._completer_strings = self.ctx.chemical_resolver.completion_strings()

        self._build_ui()
        self.load_uio66_example()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Toolbar
        toolbar = QHBoxLayout()
        add_btn = QPushButton("+ 添加物质")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(lambda: self.add_row(select=True))

        example_btn = QPushButton("载入 UiO-66 配方示例")
        example_btn.clicked.connect(self.load_uio66_example)

        copy_btn = QPushButton("复制配方表 (Excel/TSV)")
        copy_btn.clicked.connect(self.copy_table_tsv)

        clear_btn = QPushButton("清空全部")
        clear_btn.clicked.connect(self.clear_all_rows)

        hint = QLabel("提示：在“物质名称”输入中英文或缩写（如 对苯二甲酸 / ZrCl4 / DMF）即可自动识别填充化学式与分子量")
        hint.setObjectName("MutedLabel")

        toolbar.addWidget(add_btn)
        toolbar.addWidget(example_btn)
        toolbar.addWidget(copy_btn)
        toolbar.addWidget(clear_btn)
        toolbar.addStretch(1)
        toolbar.addWidget(hint)
        root.addLayout(toolbar)

        # Main splitter: Left table, Right detail card
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Left card: table
        table_card = QFrame()
        table_card.setObjectName("Card")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(10, 10, 10, 10)

        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            ["1 eq", "物质名称（自动联想）", "化学式", "MW (g/mol)", "摩尔数", "单位", "质量", "单位", "当量 (eq)", ""]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        header = self.table.horizontalHeader()
        widths = [46, 185, 130, 92, 90, 68, 90, 62, 78, 38]
        for idx, w in enumerate(widths):
            self.table.setColumnWidth(idx, w)
            mode = QHeaderView.ResizeMode.Stretch if idx in (1, 2) else QHeaderView.ResizeMode.Fixed
            header.setSectionResizeMode(idx, mode)
        table_layout.addWidget(self.table)
        splitter.addWidget(table_card)

        # Right card: detail panel for selected row
        detail_card = QFrame()
        detail_card.setObjectName("Card")
        detail_card.setMinimumWidth(295)
        detail_card.setMaximumWidth(350)
        detail_layout = QVBoxLayout(detail_card)
        detail_layout.setContentsMargins(14, 14, 14, 14)
        detail_layout.setSpacing(10)

        self.detail_title = QLabel("当前物质参数")
        self.detail_title.setObjectName("SectionTitle")
        detail_layout.addWidget(self.detail_title)

        self.detail_source_label = QLabel("选中左侧任意行以设置纯度、液体密度或溶液浓度。")
        self.detail_source_label.setObjectName("MutedLabel")
        self.detail_source_label.setWordWrap(True)
        detail_layout.addWidget(self.detail_source_label)

        form = QFormLayout()
        form.setSpacing(10)

        self.mode_combo = QComboBox()
        for m in ReagentMode:
            self.mode_combo.addItem(m.value, m)
        self.mode_combo.currentIndexChanged.connect(self._on_detail_changed)
        form.addRow("投料形态：", self.mode_combo)

        self.purity_edit = QLineEdit("100")
        self.purity_edit.editingFinished.connect(self._on_detail_changed)
        form.addRow("纯度 (%)：", self.purity_edit)

        density_row = QHBoxLayout()
        self.density_edit = QLineEdit()
        self.density_edit.setPlaceholderText("如 0.944")
        self.density_edit.editingFinished.connect(self._on_detail_changed)
        self.density_unit = QComboBox()
        self.density_unit.addItems(list(DENSITY_UNITS.keys()))
        self.density_unit.currentIndexChanged.connect(self._on_detail_changed)
        density_row.addWidget(self.density_edit, 1)
        density_row.addWidget(self.density_unit)
        form.addRow("密度：", density_row)

        conc_row = QHBoxLayout()
        self.conc_edit = QLineEdit()
        self.conc_edit.setPlaceholderText("如 1.0")
        self.conc_edit.editingFinished.connect(self._on_detail_changed)
        self.conc_unit = QComboBox()
        self.conc_unit.addItems(list(CONCENTRATION_UNITS.keys()))
        self.conc_unit.currentIndexChanged.connect(self._on_detail_changed)
        conc_row.addWidget(self.conc_edit, 1)
        conc_row.addWidget(self.conc_unit)
        form.addRow("溶液浓度：", conc_row)

        vol_row = QHBoxLayout()
        self.vol_edit = QLineEdit()
        self.vol_edit.setPlaceholderText("自动换算或输入体积")
        self.vol_edit.editingFinished.connect(self._on_volume_edited)
        self.vol_unit = QComboBox()
        self.vol_unit.addItems(list(VOLUME_UNITS.keys()))
        self.vol_unit.setCurrentText("mL")
        self.vol_unit.currentIndexChanged.connect(self._render_detail_panel)
        vol_row.addWidget(self.vol_edit, 1)
        vol_row.addWidget(self.vol_unit)
        form.addRow("体积：", vol_row)

        detail_layout.addLayout(form)

        # Manual online query button for current row
        self.online_lookup_btn = QPushButton("联网查询当前名称 (PubChem)")
        self.online_lookup_btn.clicked.connect(self._trigger_manual_online_lookup)
        detail_layout.addWidget(self.online_lookup_btn)

        # Quick summary box
        summary_frame = QFrame()
        summary_frame.setObjectName("SummaryCard")
        sum_lay = QVBoxLayout(summary_frame)
        sum_lay.setContentsMargins(10, 10, 10, 10)
        self.summary_label = QLabel("总览：等待输入数据")
        self.summary_label.setWordWrap(True)
        sum_lay.addWidget(self.summary_label)
        detail_layout.addWidget(summary_frame)

        detail_layout.addStretch(1)
        splitter.addWidget(detail_card)
        splitter.setSizes([860, 310])
        root.addWidget(splitter, 1)

    def _make_completer(self, row_id: int) -> QCompleter:
        comp = QCompleter(self._completer_strings, self)
        comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        comp.setMaxVisibleItems(10)
        comp.activated.connect(lambda text, rid=row_id: self._on_name_selected_from_completer(rid, text))
        return comp

    def add_row(
        self,
        *,
        name: str = "",
        formula: str = "",
        amount: float | None = None,
        amount_unit: str = "mmol",
        eq: float | None = None,
        mode: ReagentMode = ReagentMode.SOLID,
        density_g_ml: float | None = None,
        select: bool = False,
    ) -> int:
        row_id = self._next_row_id
        self._next_row_id += 1
        rec = ReagentRecord(row_id=row_id, name=name, mode=mode, density_g_ml=density_g_ml)

        row_idx = self.table.rowCount()
        self.table.insertRow(row_idx)
        self.table.setRowHeight(row_idx, 38)

        ref_radio = QRadioButton()
        self._ref_group.addButton(ref_radio, row_id)
        ref_wrap = QWidget()
        ref_lay = QHBoxLayout(ref_wrap)
        ref_lay.setContentsMargins(0, 0, 0, 0)
        ref_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ref_lay.addWidget(ref_radio)
        ref_radio.toggled.connect(lambda checked, rid=row_id: checked and self._set_reference(rid))

        name_edit = QLineEdit(name)
        name_edit.setPlaceholderText("输入名称/缩写自动填化学式")
        name_edit.setCompleter(self._make_completer(row_id))

        formula_edit = QLineEdit(formula)
        formula_edit.setPlaceholderText("如 C8H6O4")

        mw_edit = QLineEdit()
        mw_edit.setAlignment(Qt.AlignmentFlag.AlignRight)

        amount_edit = QLineEdit()
        amount_edit.setAlignment(Qt.AlignmentFlag.AlignRight)

        amount_unit_cb = QComboBox()
        amount_unit_cb.addItems(list(AMOUNT_UNITS.keys()))
        amount_unit_cb.setCurrentText(amount_unit)

        mass_edit = QLineEdit()
        mass_edit.setAlignment(Qt.AlignmentFlag.AlignRight)

        mass_unit_cb = QComboBox()
        mass_unit_cb.addItems(list(MASS_UNITS.keys()))
        mass_unit_cb.setCurrentText("mg")

        eq_edit = QLineEdit()
        eq_edit.setAlignment(Qt.AlignmentFlag.AlignRight)

        del_btn = QPushButton("×")
        del_btn.setObjectName("DangerButton")
        del_btn.setFixedWidth(28)
        del_btn.clicked.connect(lambda _=False, rid=row_id: self.remove_row(rid))

        widgets = _RowWidgets(
            record=rec,
            ref_radio=ref_radio,
            name_edit=name_edit,
            formula_edit=formula_edit,
            mw_edit=mw_edit,
            amount_edit=amount_edit,
            amount_unit=amount_unit_cb,
            mass_edit=mass_edit,
            mass_unit=mass_unit_cb,
            eq_edit=eq_edit,
            delete_btn=del_btn,
        )
        self._rows[row_id] = widgets
        self._row_order.append(row_id)

        self.table.setCellWidget(row_idx, 0, ref_wrap)
        self.table.setCellWidget(row_idx, 1, name_edit)
        self.table.setCellWidget(row_idx, 2, formula_edit)
        self.table.setCellWidget(row_idx, 3, mw_edit)
        self.table.setCellWidget(row_idx, 4, amount_edit)
        self.table.setCellWidget(row_idx, 5, amount_unit_cb)
        self.table.setCellWidget(row_idx, 6, mass_edit)
        self.table.setCellWidget(row_idx, 7, mass_unit_cb)
        self.table.setCellWidget(row_idx, 8, eq_edit)
        self.table.setCellWidget(row_idx, 9, del_btn)

        # Bindings
        name_edit.editingFinished.connect(lambda rid=row_id: self._on_name_committed(rid))
        formula_edit.editingFinished.connect(lambda rid=row_id: self._on_formula_committed(rid))
        mw_edit.editingFinished.connect(lambda rid=row_id: self._on_mw_committed(rid))
        amount_edit.editingFinished.connect(lambda rid=row_id: self._on_amount_committed(rid))
        mass_edit.editingFinished.connect(lambda rid=row_id: self._on_mass_committed(rid))
        eq_edit.editingFinished.connect(lambda rid=row_id: self._on_eq_committed(rid))
        amount_unit_cb.currentIndexChanged.connect(lambda _=0, rid=row_id: self._render_row(rid))
        mass_unit_cb.currentIndexChanged.connect(lambda _=0, rid=row_id: self._render_row(rid))

        # Track row selection on focus
        for w in (name_edit, formula_edit, mw_edit, amount_edit, mass_edit, eq_edit):
            orig_focus = w.focusInEvent

            def _make_focus(orig, rid):
                def _handler(ev):
                    self._select_row(rid)
                    orig(ev)
                return _handler

            w.focusInEvent = _make_focus(orig_focus, row_id)

        if self._reference_row_id is None:
            self._reference_row_id = row_id
            ref_radio.setChecked(True)

        if formula:
            try:
                rec.set_formula(formula)
            except FormulaParseError:
                pass
        elif name:
            entry = self.ctx.chemical_resolver.resolve_offline(name)
            if entry:
                self._apply_chemical_entry(row_id, entry, update_name=False)

        if amount is not None:
            rec.set_moles(amount, amount_unit)
        elif eq is not None:
            ref_rec = self._rows[self._reference_row_id].record if self._reference_row_id else None
            rec.set_equivalents(eq, ref_rec.moles_mol if ref_rec else None)

        self._sync_all_rows()
        if select or self._selected_row_id is None:
            self._select_row(row_id)
        return row_id

    def remove_row(self, row_id: int) -> None:
        if row_id not in self._rows:
            return
        idx = self._row_order.index(row_id)
        self.table.removeRow(idx)
        self._row_order.remove(row_id)
        del self._rows[row_id]

        if self._reference_row_id == row_id:
            self._reference_row_id = self._row_order[0] if self._row_order else None
            if self._reference_row_id is not None:
                self._rows[self._reference_row_id].ref_radio.setChecked(True)
        if self._selected_row_id == row_id:
            self._selected_row_id = self._row_order[0] if self._row_order else None
        self._sync_all_rows()
        self._render_detail_panel()

    def clear_all_rows(self) -> None:
        self.table.setRowCount(0)
        self._rows.clear()
        self._row_order.clear()
        self._reference_row_id = None
        self._selected_row_id = None
        self.add_row(select=True)
        self.ctx.notify_status("已清空配方表", False)

    def load_uio66_example(self) -> None:
        self.table.setRowCount(0)
        self._rows.clear()
        self._row_order.clear()
        self._reference_row_id = None
        self._selected_row_id = None

        self.add_row(name="四氯化锆", amount=1.0, amount_unit="mmol")
        self.add_row(name="对苯二甲酸", eq=1.0)
        self.add_row(name="冰醋酸", eq=30.0, mode=ReagentMode.LIQUID, density_g_ml=1.049)
        self.add_row(name="N,N-二甲基甲酰胺", eq=200.0, mode=ReagentMode.LIQUID, density_g_ml=0.944)
        self._select_row(self._row_order[0])
        self.ctx.notify_status("已载入 UiO-66 溶剂热合成示例配方（可任意修改或测试自动化学式识别）", False)

    def _select_row(self, row_id: int) -> None:
        if row_id not in self._rows:
            return
        self._selected_row_id = row_id
        self._render_detail_panel()

    def _set_reference(self, row_id: int) -> None:
        if row_id not in self._rows:
            return
        self._reference_row_id = row_id
        self._sync_all_rows(changed_id=row_id)
        self.ctx.notify_status(f"已将「{self._rows[row_id].record.name or '当前行'}」设为 1 eq 基准物", False)

    def _on_name_selected_from_completer(self, row_id: int, text: str) -> None:
        if row_id not in self._rows:
            return
        entry = self.ctx.chemical_resolver.resolve_offline(text)
        if entry is not None:
            self._apply_chemical_entry(row_id, entry, update_name=True)

    def _on_name_committed(self, row_id: int) -> None:
        if self._guard or row_id not in self._rows:
            return
        rw = self._rows[row_id]
        raw_name = rw.name_edit.text().strip()
        rw.record.name = raw_name
        if not raw_name:
            return

        # 1. Offline-first instant recognition
        entry = self.ctx.chemical_resolver.resolve_offline(raw_name)
        if entry is not None:
            self._apply_chemical_entry(row_id, entry, update_name=(entry.source != "formula"))
            return

        # 2. Online PubChem fallback ONLY if network is actively enabled
        if self.ctx.network.enabled:
            self.ctx.notify_status(f"本地词库未命中「{raw_name}」，正在联网查询 PubChem...", False)
            task = _OnlineLookupTask(row_id, raw_name, self.ctx.chemical_resolver)
            task.signals.finished.connect(self._on_online_lookup_finished)
            self._pool.start(task)
        else:
            self.ctx.notify_status(
                f"未在离线词库中找到「{raw_name}」（可手动输入化学式，或打开右上角联网开关查询 PubChem）",
                False,
            )

    def _trigger_manual_online_lookup(self) -> None:
        if self._selected_row_id is None or self._selected_row_id not in self._rows:
            return
        rw = self._rows[self._selected_row_id]
        query = rw.name_edit.text().strip()
        if not query:
            self.ctx.notify_status("请先在选中行输入物质名称", True)
            return
        if not self.ctx.network.enabled:
            self.ctx.notify_status("联网功能已关闭，请先开启右上角「联网开关」后再查询 PubChem", True)
            return
        self.ctx.notify_status(f"正在通过 PubChem 查询「{query}」...", False)
        task = _OnlineLookupTask(self._selected_row_id, query, self.ctx.chemical_resolver)
        task.signals.finished.connect(self._on_online_lookup_finished)
        self._pool.start(task)

    def _on_online_lookup_finished(self, row_id: int, query: str, entry: ChemicalEntry | None) -> None:
        if row_id not in self._rows:
            return
        if entry is None:
            self.ctx.notify_status(f"PubChem 未找到「{query}」对应的化学式，请检查拼写（建议使用英文名）或手动输入", True)
            return
        self._apply_chemical_entry(row_id, entry, update_name=False)
        self.ctx.notify_status(
            f"已通过 PubChem 识别「{query}」→ {entry.formula} (MW={format_sig(entry.molar_mass)}) 并写入本地缓存",
            False,
        )

    def _apply_chemical_entry(self, row_id: int, entry: ChemicalEntry, *, update_name: bool) -> None:
        rw = self._rows[row_id]
        rec = rw.record
        self._guard = True
        try:
            if update_name and entry.name_zh:
                rec.name = entry.name_zh
                rw.name_edit.setText(entry.name_zh)
            rec.formula = entry.formula
            rec.molar_mass = entry.molar_mass
            if entry.density is not None and rec.density_g_ml is None:
                rec.density_g_ml = entry.density
                rec.mode = ReagentMode.LIQUID
            rec.recompute_from_driver()
            self._set_invalid(rw.formula_edit, False)
            self._set_invalid(rw.mw_edit, False)
        finally:
            self._guard = False

        self._sync_all_rows(changed_id=row_id)
        if self._selected_row_id == row_id:
            self._render_detail_panel()
        src_map = {"offline": "离线词库", "cache": "本地缓存", "pubchem": "PubChem在线", "formula": "直接化学式"}
        self.ctx.notify_status(
            f"已自动识别 [{src_map.get(entry.source, entry.source)}]：{entry.formula}，MW = {format_sig(entry.molar_mass)} g/mol",
            False,
        )

    def _on_formula_committed(self, row_id: int) -> None:
        if self._guard or row_id not in self._rows:
            return
        rw = self._rows[row_id]
        text = rw.formula_edit.text().strip()
        if not text:
            self._set_invalid(rw.formula_edit, False)
            return
        try:
            mw = rw.record.set_formula(text)
        except FormulaParseError as exc:
            self._set_invalid(rw.formula_edit, True)
            self.ctx.notify_status(str(exc), True)
            return
        self._set_invalid(rw.formula_edit, False)
        self._set_invalid(rw.mw_edit, False)
        self._sync_all_rows(changed_id=row_id)
        self.ctx.notify_status(f"已解析化学式 {text}，MW = {format_sig(mw)} g/mol", False)

    def _on_mw_committed(self, row_id: int) -> None:
        if self._guard or row_id not in self._rows:
            return
        rw = self._rows[row_id]
        val = self._parse_float(rw.mw_edit, positive=True)
        if val == "ERR":
            return
        try:
            rw.record.set_molar_mass(val)
        except ValueError as exc:
            self._set_invalid(rw.mw_edit, True)
            self.ctx.notify_status(str(exc), True)
            return
        self._sync_all_rows(changed_id=row_id)

    def _on_amount_committed(self, row_id: int) -> None:
        if self._guard or row_id not in self._rows:
            return
        rw = self._rows[row_id]
        val = self._parse_float(rw.amount_edit, positive=False)
        if val == "ERR":
            return
        rw.record.set_moles(val, rw.amount_unit.currentText())
        self._sync_all_rows(changed_id=row_id)

    def _on_mass_committed(self, row_id: int) -> None:
        if self._guard or row_id not in self._rows:
            return
        rw = self._rows[row_id]
        val = self._parse_float(rw.mass_edit, positive=False)
        if val == "ERR":
            return
        rw.record.set_mass(val, rw.mass_unit.currentText())
        self._sync_all_rows(changed_id=row_id)

    def _on_eq_committed(self, row_id: int) -> None:
        if self._guard or row_id not in self._rows:
            return
        rw = self._rows[row_id]
        if row_id == self._reference_row_id:
            rw.record.equivalents = 1.0
            self._render_row(row_id)
            return
        val = self._parse_float(rw.eq_edit, positive=False)
        if val == "ERR":
            return
        ref = self._rows[self._reference_row_id].record if self._reference_row_id else None
        rw.record.set_equivalents(val, ref.moles_mol if ref else None)
        self._sync_all_rows(changed_id=row_id)

    def _on_detail_changed(self) -> None:
        if self._guard or self._selected_row_id not in self._rows:
            return
        rec = self._rows[self._selected_row_id].record
        rec.mode = self.mode_combo.currentData()

        purity = self._parse_float(self.purity_edit, positive=True)
        if purity != "ERR" and purity is not None and purity <= 100:
            rec.purity_percent = purity
        elif purity != "ERR" and purity is not None:
            self._set_invalid(self.purity_edit, True)
            self.ctx.notify_status("纯度不能超过 100%", True)
            return

        dens = self._parse_float(self.density_edit, positive=True)
        if dens == "ERR":
            return
        rec.density_g_ml = (
            dens * DENSITY_UNITS[self.density_unit.currentText()] if dens is not None else None
        )

        conc = self._parse_float(self.conc_edit, positive=True)
        if conc == "ERR":
            return
        rec.concentration_mol_l = (
            conc * CONCENTRATION_UNITS[self.conc_unit.currentText()] if conc is not None else None
        )

        rec.recompute_from_driver()
        self._sync_all_rows(changed_id=self._selected_row_id)

    def _on_volume_edited(self) -> None:
        if self._guard or self._selected_row_id not in self._rows:
            return
        rec = self._rows[self._selected_row_id].record
        vol = self._parse_float(self.vol_edit, positive=False)
        if vol == "ERR":
            return
        rec.set_volume(vol, self.vol_unit.currentText())
        self._sync_all_rows(changed_id=self._selected_row_id)

    def _sync_all_rows(self, changed_id: int | None = None) -> None:
        records = [self._rows[rid].record for rid in self._row_order]
        synchronize_equivalents(records, self._reference_row_id, changed_id=changed_id)
        for rid in self._row_order:
            self._render_row(rid)
        self._render_detail_panel()
        self._render_summary()

    def _render_row(self, row_id: int) -> None:
        if row_id not in self._rows:
            return
        rw = self._rows[row_id]
        rec = rw.record
        self._guard = True
        try:
            if rw.formula_edit.text().strip() != rec.formula:
                rw.formula_edit.setText(rec.formula)
            rw.mw_edit.setText(format_sig(rec.molar_mass))
            if rec.moles_mol is not None:
                disp_mol = rec.moles_mol / AMOUNT_UNITS[rw.amount_unit.currentText()]
                rw.amount_edit.setText(format_sig(disp_mol))
            else:
                rw.amount_edit.setText("")
            if rec.mass_g is not None:
                disp_mass = rec.mass_g / MASS_UNITS[rw.mass_unit.currentText()]
                rw.mass_edit.setText(format_sig(disp_mass))
            else:
                rw.mass_edit.setText("")
            rw.eq_edit.setText(format_sig(rec.equivalents))
        finally:
            self._guard = False

    def _render_detail_panel(self) -> None:
        if self._selected_row_id not in self._rows:
            self.detail_title.setText("当前物质参数")
            return
        rec = self._rows[self._selected_row_id].record
        self._guard = True
        try:
            title = rec.name or rec.formula or f"物质 {rec.row_id}"
            self.detail_title.setText(f"参数设置：{title}")
            self.detail_source_label.setText(
                f"化学式：{rec.formula or '未填写'}  |  MW：{format_sig(rec.molar_mass) or '—'} g/mol"
            )
            idx = self.mode_combo.findData(rec.mode)
            if idx >= 0:
                self.mode_combo.setCurrentIndex(idx)
            self.purity_edit.setText(format_sig(rec.purity_percent))
            if rec.density_g_ml is not None:
                d_val = rec.density_g_ml / DENSITY_UNITS[self.density_unit.currentText()]
                self.density_edit.setText(format_sig(d_val))
            else:
                self.density_edit.setText("")
            if rec.concentration_mol_l is not None:
                c_val = rec.concentration_mol_l / CONCENTRATION_UNITS[self.conc_unit.currentText()]
                self.conc_edit.setText(format_sig(c_val))
            else:
                self.conc_edit.setText("")
            if rec.volume_l is not None:
                v_val = rec.volume_l / VOLUME_UNITS[self.vol_unit.currentText()]
                self.vol_edit.setText(format_sig(v_val))
            else:
                self.vol_edit.setText("")
        finally:
            self._guard = False

    def _render_summary(self) -> None:
        total_mass_g = sum(
            self._rows[rid].record.mass_g or 0.0
            for rid in self._row_order
        )
        total_vol_ml = sum(
            (self._rows[rid].record.volume_l or 0.0) * 1000.0
            for rid in self._row_order
            if self._rows[rid].record.mode != ReagentMode.SOLID
        )
        ref_name = "未指定"
        if self._reference_row_id in self._rows:
            r = self._rows[self._reference_row_id].record
            ref_name = r.name or r.formula or f"物质 {r.row_id}"
        self.summary_label.setText(
            f"共 {len(self._row_order)} 种组分\n"
            f"1 eq 基准：{ref_name}\n"
            f"累计称量总质量：{format_sig(total_mass_g)} g ({format_sig(total_mass_g * 1000)} mg)\n"
            f"累计液体/溶液体积：{format_sig(total_vol_ml)} mL"
        )

    def copy_table_tsv(self) -> None:
        lines = ["名称\t化学式\tMW(g/mol)\t摩尔数\t质量\t体积(mL)\t当量(eq)\t纯度(%)"]
        for rid in self._row_order:
            rw = self._rows[rid]
            rec = rw.record
            vol_ml = format_sig(rec.volume_l * 1000.0) if rec.volume_l is not None else ""
            lines.append(
                "\t".join(
                    [
                        rec.name,
                        rec.formula,
                        format_sig(rec.molar_mass),
                        f"{rw.amount_edit.text()} {rw.amount_unit.currentText()}".strip(),
                        f"{rw.mass_edit.text()} {rw.mass_unit.currentText()}".strip(),
                        vol_ml,
                        format_sig(rec.equivalents),
                        format_sig(rec.purity_percent),
                    ]
                )
            )
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.ctx.notify_status("已复制配方表到剪贴板，可直接粘贴至 Excel / Word", False)

    def _parse_float(self, edit: QLineEdit, *, positive: bool) -> float | None | str:
        raw = edit.text().strip().replace(",", "")
        if not raw:
            self._set_invalid(edit, False)
            return None
        try:
            val = float(raw)
        except ValueError:
            self._set_invalid(edit, True)
            self.ctx.notify_status("请输入有效数字", True)
            return "ERR"
        if (positive and val <= 0) or (not positive and val < 0):
            self._set_invalid(edit, True)
            self.ctx.notify_status("数值必须大于 0" if positive else "数值不能为负数", True)
            return "ERR"
        self._set_invalid(edit, False)
        return val

    @staticmethod
    def _set_invalid(widget: QLineEdit, invalid: bool) -> None:
        widget.setProperty("invalid", "true" if invalid else "false")
        widget.style().unpolish(widget)
        widget.style().polish(widget)
