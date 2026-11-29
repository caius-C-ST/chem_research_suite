"""Multi-format gas adsorption isotherm file parser.

Supports:
- Legacy Excel 97-2003 (.xls) via xlrd (with fallback for text/TSV disguised as .xls)
- Modern Excel (.xlsx) across all worksheets (stdlib zipfile + XML)
- CSV / TSV / TXT / DAT / ASC files
- Instrument report tables (Micromeritics ASAP 2020/3Flex/TriStar, Quantachrome/
  Anton Paar, BSD 贝士德 BSD-PM1/PM2/VVS) with multi-section headers and leading blank columns
- Automatic extraction of the adsorption branch when a desorption branch is appended
"""

from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np


class IsothermParseError(ValueError):
    """Raised when an isotherm data file cannot be parsed."""


@dataclass(frozen=True)
class IsothermDataset:
    """Cleaned adsorption isotherm ready for BET analysis."""

    name: str
    relative_pressure: np.ndarray  # p/p0 in (0, 1)
    adsorbed_quantity: np.ndarray  # in original file unit
    unit_hint: str  # "cm3/g", "mmol/g", "mol/g"
    raw_point_count: int
    desorption_trimmed: bool
    source_path: str = ""


_FLOAT_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

_P_REL_TOKENS = (
    "relative pressure",
    "p/p0",
    "p/p°",
    "p/po",
    "p / p0",
    "p / p°",
    "p/p_0",
    "相对压力",
    "相对压强",
    "比压",
)

_QTY_TOKENS = (
    "quantity adsorbed",
    "volume adsorbed",
    "adsorbed",
    "uptake",
    "volume @ stp",
    "volume at stp",
    "v(stp)",
    "(stp)",
    "∑v",
    "吸附量",
    "吸附体积",
    "cm3/g",
    "cm³/g",
    "ml/g",
    "cc/g",
    "mmol/g",
    "mol/g",
)

_QTY_EXCLUDE_TOKENS = (
    "1/[",
    "1/(",
    "bet",
    "bjh",
    "pore",
    "dv/d",
    "da/d",
    "desorption",
    "脱附",
    "孔径",
    "孔容",
    "p/bar",
    "p/kpa",
    "p/mpa",
    "p/pa",
    "p/mmhg",
    "p/torr",
    "pressure",
    "压力",
    "压强",
)


def _try_float(cell: str) -> float | None:
    cleaned = cell.strip().replace(",", "")
    if not cleaned or not _FLOAT_RE.match(cleaned):
        return None
    val = float(cleaned)
    return val if np.isfinite(val) else None


def _detect_unit_hint(header_text: str) -> str:
    lower = header_text.lower()
    if "mmol" in lower:
        return "mmol/g"
    if "mol/g" in lower or "mol g" in lower:
        return "mol/g"
    return "cm3/g"


def _read_xls_sheets(path: Path) -> list[list[list[str]]]:
    """Read all worksheets from a legacy binary .xls file using xlrd."""
    try:
        import xlrd  # type: ignore
    except ImportError as exc:
        raise IsothermParseError("缺少 xlrd 依赖，无法解析 .xls 文件") from exc

    try:
        book = xlrd.open_workbook(str(path), formatting_info=False)
    except Exception:
        return [_read_text_rows(path)]

    sheets: list[list[list[str]]] = []
    for sheet in book.sheets():
        rows: list[list[str]] = []
        for r_idx in range(sheet.nrows):
            row_vals: list[str] = []
            for c_idx in range(sheet.ncols):
                val = sheet.cell_value(r_idx, c_idx)
                if isinstance(val, float):
                    row_vals.append(repr(val))
                else:
                    row_vals.append(str(val).strip())
            if any(v.strip() for v in row_vals):
                rows.append(row_vals)
        if rows:
            sheets.append(rows)
    return sheets


def _read_xlsx_sheets(path: Path) -> list[list[list[str]]]:
    """Lightweight stdlib .xlsx reader scanning all worksheets."""
    ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall("main:si", ns):
                text_parts = [t.text or "" for t in si.findall(".//main:t", ns)]
                shared_strings.append("".join(text_parts))

        sheet_names = [
            n for n in zf.namelist()
            if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
        ]
        if not sheet_names:
            raise IsothermParseError("Excel 文件中未找到有效工作表")
        sheet_names.sort()

        all_sheets: list[list[list[str]]] = []
        for sname in sheet_names:
            sheet_root = ET.fromstring(zf.read(sname))
            rows: list[list[str]] = []
            for row_el in sheet_root.findall(".//main:sheetData/main:row", ns):
                row_vals: list[str] = []
                for cell in row_el.findall("main:c", ns):
                    c_type = cell.attrib.get("t", "")
                    val_el = cell.find("main:v", ns)
                    if val_el is None or val_el.text is None:
                        row_vals.append("")
                    elif c_type == "s":
                        idx = int(val_el.text)
                        row_vals.append(shared_strings[idx] if 0 <= idx < len(shared_strings) else "")
                    else:
                        row_vals.append(val_el.text)
                if any(v.strip() for v in row_vals):
                    rows.append(row_vals)
            if rows:
                all_sheets.append(rows)
        return all_sheets


def _read_text_rows(path: Path) -> list[list[str]]:
    raw_bytes = path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "gbk", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise IsothermParseError("无法识别文件文本编码")

    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise IsothermParseError("文件内容为空")

    comma_hits = sum(1 for ln in lines[:40] if "," in ln)
    tab_hits = sum(1 for ln in lines[:40] if "\t" in ln)
    semicolon_hits = sum(1 for ln in lines[:40] if ";" in ln)

    rows: list[list[str]] = []
    if tab_hits >= max(comma_hits, semicolon_hits) and tab_hits > 0:
        for ln in lines:
            rows.append([c.strip() for c in ln.split("\t")])
    elif semicolon_hits > comma_hits and semicolon_hits > 0:
        for ln in lines:
            rows.append([c.strip() for c in ln.split(";")])
    elif comma_hits > 0:
        reader = csv.reader(lines)
        rows = [[c.strip() for c in r] for r in reader]
    else:
        for ln in lines:
            rows.append(re.split(r"\s+", ln.strip()))
    return rows


def _is_p_rel_header(text: str) -> bool:
    low = text.strip().lower()
    if any(ex in low for ex in ("desorption", "脱附", "百分比", "%")):
        return False
    return any(tok in low for tok in _P_REL_TOKENS)


def _is_qty_header(text: str) -> bool:
    low = text.strip().lower()
    if any(ex in low for ex in _QTY_EXCLUDE_TOKENS):
        return False
    return any(tok in low for tok in _QTY_TOKENS)


def _extract_from_headered_table(rows: list[list[str]]) -> list[tuple[list[tuple[float, float]], str]]:
    """Find explicit (Relative Pressure, Quantity Adsorbed) tables inside a sheet."""
    candidates: list[tuple[list[tuple[float, float]], str]] = []

    for r_idx, row in enumerate(rows):
        p_col: int | None = None
        q_col: int | None = None
        for c_idx, cell in enumerate(row):
            if not cell:
                continue
            if p_col is None and _is_p_rel_header(cell):
                p_col = c_idx
            elif p_col is not None and q_col is None and _is_qty_header(cell):
                q_col = c_idx
                break

        if p_col is None or q_col is None:
            continue

        header_text = " ".join(row)
        if r_idx + 1 < len(rows):
            header_text += " " + " ".join(rows[r_idx + 1])
        unit_hint = _detect_unit_hint(header_text)

        pairs: list[tuple[float, float]] = []
        misses_after_start = 0
        for scan_idx in range(r_idx + 1, len(rows)):
            srow = rows[scan_idx]
            p_val = _try_float(srow[p_col]) if p_col < len(srow) else None
            q_val = _try_float(srow[q_col]) if q_col < len(srow) else None

            if p_val is not None and q_val is not None and 0.0 < p_val < 1.02 and q_val > 0.0:
                pairs.append((p_val, q_val))
                misses_after_start = 0
            else:
                if not pairs:
                    if scan_idx - r_idx > 3:
                        break
                else:
                    misses_after_start += 1
                    if misses_after_start >= 2:
                        break

        if len(pairs) >= 4:
            candidates.append((pairs, unit_hint))

    return candidates


def _select_columns_from_numeric_block(block: list[list[float]]) -> list[tuple[float, float]]:
    """Given a block of numeric rows, identify which two columns are (P/P0, Quantity)."""
    min_cols = min(len(r) for r in block)
    if min_cols < 2:
        return []
    if min_cols == 2:
        return [(r[0], r[1]) for r in block if 0.0 < r[0] < 1.02 and r[1] > 0.0]

    # When >= 3 numeric columns exist (e.g. [P_abs, P/P0, V_ads]):
    # Case A: col 0 is P_abs in mmHg/kPa (> 1.5), col 1 is P/P0 in (0, 1.02)
    col0 = np.array([r[0] for r in block], dtype=float)
    col1 = np.array([r[1] for r in block], dtype=float)
    col2 = np.array([r[2] for r in block], dtype=float)

    col1_is_prel = bool(np.all((col1 > 0.0) & (col1 < 1.05)) and np.max(col1) <= 1.05)
    if col1_is_prel:
        # Check if col 0 is P_abs (either > 1.05 in mmHg/kPa, OR nearly proportional to col 1 like P/bar!)
        if np.max(col0) > 1.05:
            return [(float(r[1]), float(r[2])) for r in block if 0.0 < r[1] < 1.02 and r[2] > 0.0]
        ratios = col0 / np.maximum(col1, 1e-30)
        # If col0 / col1 is nearly constant (e.g. P_sat ~ 1.013 bar), col0 is P/bar and col1 is P/P0!
        med_ratio = float(np.median(ratios))
        if med_ratio > 0 and float(np.median(np.abs(ratios - med_ratio) / med_ratio)) < 0.08:
            return [(float(r[1]), float(r[2])) for r in block if 0.0 < r[1] < 1.02 and r[2] > 0.0]

    return [(float(r[0]), float(r[1])) for r in block if 0.0 < r[0] < 1.02 and r[1] > 0.0]


def _extract_fallback_contiguous_blocks(rows: list[list[str]]) -> list[tuple[list[tuple[float, float]], str]]:
    """Fallback for headerless numeric tables: group contiguous numeric rows and identify columns."""
    header_notes: list[str] = []
    raw_blocks: list[list[list[float]]] = []
    current: list[list[float]] = []

    for row in rows:
        nums = [val for cell in row if (val := _try_float(cell)) is not None]
        if len(nums) >= 2:
            if not current or len(nums) == len(current[-1]):
                current.append(nums)
            else:
                if len(current) >= 4:
                    raw_blocks.append(current)
                current = [nums]
        else:
            header_notes.append(" ".join(row))
            if len(current) >= 4:
                raw_blocks.append(current)
            current = []

    if len(current) >= 4:
        raw_blocks.append(current)

    unit_hint = _detect_unit_hint(" ".join(header_notes))
    results: list[tuple[list[tuple[float, float]], str]] = []
    for blk in raw_blocks:
        pairs = _select_columns_from_numeric_block(blk)
        if len(pairs) >= 4:
            results.append((pairs, unit_hint))
    return results


def extract_adsorption_pairs(rows: list[list[str]]) -> tuple[list[tuple[float, float]], str]:
    """Extract the best valid (p/p0, quantity) isotherm block from one table."""
    headered = _extract_from_headered_table(rows)
    if headered:
        return max(headered, key=lambda item: len(item[0]))
    fallback = _extract_fallback_contiguous_blocks(rows)
    if fallback:
        return max(fallback, key=lambda item: len(item[0]))
    return [], "cm3/g"


def load_isotherm_file(file_path: str | Path) -> IsothermDataset:
    """Load and sanitize an adsorption isotherm from CSV, TXT, TSV, XLS, or XLSX."""
    path = Path(file_path)
    if not path.exists():
        raise IsothermParseError(f"文件不存在: {path}")

    suffix = path.suffix.lower()
    if suffix == ".xls":
        sheets = _read_xls_sheets(path)
    elif suffix == ".xlsx":
        sheets = _read_xlsx_sheets(path)
    else:
        sheets = [_read_text_rows(path)]

    best_headered: list[tuple[list[tuple[float, float]], str]] = []
    best_fallback: list[tuple[list[tuple[float, float]], str]] = []
    for rows in sheets:
        best_headered.extend(_extract_from_headered_table(rows))
        best_fallback.extend(_extract_fallback_contiguous_blocks(rows))

    if best_headered:
        pairs, unit_hint = max(best_headered, key=lambda item: len(item[0]))
    elif best_fallback:
        pairs, unit_hint = max(best_fallback, key=lambda item: len(item[0]))
    else:
        pairs, unit_hint = [], "cm3/g"

    if len(pairs) < 4:
        raise IsothermParseError(
            "未能从文件中解析出足够的有效吸附等温线数据（至少需要 4 个 p/p0 在 0~1 之间的正值数据点）"
        )

    raw_count = len(pairs)

    # Detect desorption branch: once p/p0 drops significantly after reaching > 0.45
    ads_pairs: list[tuple[float, float]] = [pairs[0]]
    desorption_trimmed = False
    peak_p = pairs[0][0]
    for p_rel, q in pairs[1:]:
        if peak_p > 0.45 and p_rel < peak_p - 0.02:
            desorption_trimmed = True
            break
        if p_rel > peak_p:
            peak_p = p_rel
        ads_pairs.append((p_rel, q))

    ads_pairs = [(p, q) for p, q in ads_pairs if 0.0 < p < 1.0 and q > 0.0]
    ads_pairs.sort(key=lambda item: item[0])

    dedup_p: list[float] = []
    dedup_q: list[float] = []
    for p, q in ads_pairs:
        if not dedup_p or abs(p - dedup_p[-1]) > 1e-12:
            dedup_p.append(p)
            dedup_q.append(q)
        else:
            dedup_q[-1] = 0.5 * (dedup_q[-1] + q)

    if len(dedup_p) < 4:
        raise IsothermParseError("清洗后的有效吸附分支点数不足 4 个")

    return IsothermDataset(
        name=path.stem,
        relative_pressure=np.asarray(dedup_p, dtype=float),
        adsorbed_quantity=np.asarray(dedup_q, dtype=float),
        unit_hint=unit_hint,
        raw_point_count=raw_count,
        desorption_trimmed=desorption_trimmed,
        source_path=str(path),
    )
