"""Original chemical formula parser and elemental mass calculator.

Supports standard IUPAC element symbols (H-Og), nested (), [] and {} groups,
fractional/integer stoichiometric coefficients, Unicode subscripts, hydrates
separated by middle-dot / bullet / asterisk / period, and optional state or
charge suffixes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


class FormulaParseError(ValueError):
    """Raised when a chemical formula cannot be parsed."""


# Standard atomic weights (g/mol, IUPAC conventional values).
ELEMENT_MASSES: dict[str, float] = {
    "H": 1.008, "He": 4.002602, "Li": 6.94, "Be": 9.0121831, "B": 10.81,
    "C": 12.011, "N": 14.007, "O": 15.999, "F": 18.998403163, "Ne": 20.1797,
    "Na": 22.98976928, "Mg": 24.305, "Al": 26.9815385, "Si": 28.085,
    "P": 30.973761998, "S": 32.06, "Cl": 35.45, "Ar": 39.948, "K": 39.0983,
    "Ca": 40.078, "Sc": 44.955908, "Ti": 47.867, "V": 50.9415, "Cr": 51.9961,
    "Mn": 54.938044, "Fe": 55.845, "Co": 58.933194, "Ni": 58.6934, "Cu": 63.546,
    "Zn": 65.38, "Ga": 69.723, "Ge": 72.630, "As": 74.921595, "Se": 78.971,
    "Br": 79.904, "Kr": 83.798, "Rb": 85.4678, "Sr": 87.62, "Y": 88.90584,
    "Zr": 91.224, "Nb": 92.90637, "Mo": 95.95, "Tc": 98.0, "Ru": 101.07,
    "Rh": 102.90550, "Pd": 106.42, "Ag": 107.8682, "Cd": 112.414, "In": 114.818,
    "Sn": 118.710, "Sb": 121.760, "Te": 127.60, "I": 126.90447, "Xe": 131.293,
    "Cs": 132.90545196, "Ba": 137.327, "La": 138.90547, "Ce": 140.116,
    "Pr": 140.90766, "Nd": 144.242, "Pm": 145.0, "Sm": 150.36, "Eu": 151.964,
    "Gd": 157.25, "Tb": 158.92535, "Dy": 162.500, "Ho": 164.93033, "Er": 167.259,
    "Tm": 168.93422, "Yb": 173.045, "Lu": 174.9668, "Hf": 178.49, "Ta": 180.94788,
    "W": 183.84, "Re": 186.207, "Os": 190.23, "Ir": 192.217, "Pt": 195.084,
    "Au": 196.966569, "Hg": 200.592, "Tl": 204.38, "Pb": 207.2, "Bi": 208.98040,
    "Po": 209.0, "At": 210.0, "Rn": 222.0, "Fr": 223.0, "Ra": 226.0, "Ac": 227.0,
    "Th": 232.0377, "Pa": 231.03588, "U": 238.02891, "Np": 237.0, "Pu": 244.0,
    "Am": 243.0, "Cm": 247.0, "Bk": 247.0, "Cf": 251.0, "Es": 252.0, "Fm": 257.0,
    "Md": 258.0, "No": 259.0, "Lr": 266.0, "Rf": 267.0, "Db": 268.0, "Sg": 269.0,
    "Bh": 270.0, "Hs": 277.0, "Mt": 278.0, "Ds": 281.0, "Rg": 282.0, "Cn": 285.0,
    "Nh": 286.0, "Fl": 289.0, "Mc": 290.0, "Lv": 293.0, "Ts": 294.0, "Og": 294.0,
}

_SUBSCRIPT_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_BRACKET_PAIRS = {"(": ")", "[": "]", "{": "}"}
_CLOSE_BRACKETS = set(_BRACKET_PAIRS.values())
_TOKEN_PATTERN = re.compile(
    r"([A-Z][a-z]?)|(\d+(?:\.\d+)?|\.\d+)|([(\[{])|([)\]}])"
)


@dataclass(frozen=True)
class FormulaAnalysis:
    """Parsed representation of a chemical formula."""

    normalized_formula: str
    composition: dict[str, float]
    molar_mass: float


def normalize_formula_text(raw: str) -> str:
    """Normalize whitespace, Unicode subscripts, and trailing state/charge tags."""
    text = raw.strip().translate(_SUBSCRIPT_MAP)
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"\((?:aq|s|l|g)\)$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\^(?:\d+)?[+-]$", "", text)
    return text


def _tokenize_segment(segment: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(segment):
        match = _TOKEN_PATTERN.match(segment, pos)
        if not match:
            raise FormulaParseError(f"化学式包含无法识别的字符: '{segment[pos]}' (位置 {pos + 1})")
        elem, num, opener, closer = match.groups()
        if elem:
            tokens.append(("ELEM", elem))
        elif num:
            tokens.append(("NUM", num))
        elif opener:
            tokens.append(("OPEN", opener))
        elif closer:
            tokens.append(("CLOSE", closer))
        pos = match.end()
    return tokens


def _parse_segment_composition(segment: str) -> dict[str, float]:
    """Parse a single hydrate-free segment into element -> count."""
    if not segment:
        raise FormulaParseError("化学式片段为空")

    # Optional leading stoichiometric multiplier (e.g. 5H2O -> coeff=5, rest=H2O)
    leading_coeff = 1.0
    coeff_match = re.match(r"^(\d+(?:\.\d+)?)(?=[A-Z(\[{])", segment)
    if coeff_match:
        leading_coeff = float(coeff_match.group(1))
        if leading_coeff <= 0:
            raise FormulaParseError("前导系数必须大于 0")
        segment = segment[coeff_match.end():]

    tokens = _tokenize_segment(segment)
    stack: list[tuple[str | None, dict[str, float]]] = [(None, {})]

    idx = 0
    while idx < len(tokens):
        kind, value = tokens[idx]
        if kind == "ELEM":
            if value not in ELEMENT_MASSES:
                raise FormulaParseError(f"未知元素符号: {value}")
            count = 1.0
            if idx + 1 < len(tokens) and tokens[idx + 1][0] == "NUM":
                count = float(tokens[idx + 1][1])
                if count <= 0:
                    raise FormulaParseError("元素计量数必须大于 0")
                idx += 1
            current = stack[-1][1]
            current[value] = current.get(value, 0.0) + count
        elif kind == "OPEN":
            stack.append((_BRACKET_PAIRS[value], {}))
        elif kind == "CLOSE":
            if len(stack) == 1 or stack[-1][0] != value:
                raise FormulaParseError(f"括号不匹配: '{value}'")
            _, group_comp = stack.pop()
            if not group_comp:
                raise FormulaParseError("存在空括号组")
            mult = 1.0
            if idx + 1 < len(tokens) and tokens[idx + 1][0] == "NUM":
                mult = float(tokens[idx + 1][1])
                if mult <= 0:
                    raise FormulaParseError("括号计量数必须大于 0")
                idx += 1
            parent = stack[-1][1]
            for elem, cnt in group_comp.items():
                parent[elem] = parent.get(elem, 0.0) + cnt * mult
        elif kind == "NUM":
            raise FormulaParseError(f"数字 '{value}' 前缺少元素或括号")
        idx += 1

    if len(stack) != 1:
        expected = stack[-1][0]
        raise FormulaParseError(f"缺少闭合括号 '{expected}'")

    comp = stack[0][1]
    if not comp:
        raise FormulaParseError("化学式中未包含有效元素")

    if leading_coeff != 1.0:
        comp = {elem: cnt * leading_coeff for elem, cnt in comp.items()}
    return comp


def analyze_formula(formula: str) -> FormulaAnalysis:
    """Parse a chemical formula and return element composition and molar mass."""
    cleaned = normalize_formula_text(formula)
    if not cleaned:
        raise FormulaParseError("请输入化学式")

    # Split hydrates/adducts separated by ·, ∙, •, *, or . (only when not a decimal)
    segments = re.split(r"[·∙•*]|(?<!\d)\.(?!\d)|(?<=[A-Za-z)\]}])\.(?=\d)", cleaned)
    if any(not seg for seg in segments):
        raise FormulaParseError("水合点或连接符两侧必须包含有效化学式")

    total_comp: dict[str, float] = {}
    for seg in segments:
        seg_comp = _parse_segment_composition(seg)
        for elem, cnt in seg_comp.items():
            total_comp[elem] = total_comp.get(elem, 0.0) + cnt

    mass = sum(ELEMENT_MASSES[elem] * cnt for elem, cnt in total_comp.items())
    if mass <= 0:
        raise FormulaParseError("计算得到的摩尔质量无效")

    return FormulaAnalysis(
        normalized_formula=cleaned,
        composition=total_comp,
        molar_mass=mass,
    )


def calculate_molar_mass(formula: str) -> float:
    """Convenience helper returning molar mass in g/mol."""
    return analyze_formula(formula).molar_mass
