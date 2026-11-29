"""Offline-first chemical name -> formula resolver with optional PubChem lookup.

Solves the key usability gap of the previous calculator: typing a Chinese name,
English name, or common abbreviation automatically recognizes and fills the
chemical formula, molar mass, and (for common liquids) density.

All online requests are strictly gated by ``NetworkController.require_enabled()``
and cached locally so repeated lookups work completely offline.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.formula_parser import FormulaParseError, calculate_molar_mass
from core.settings import NetworkController, NetworkDisabledError, SettingsStore


@dataclass(frozen=True)
class ChemicalEntry:
    """Resolved chemical substance record."""

    name_zh: str
    name_en: str
    formula: str
    molar_mass: float
    aliases: tuple[str, ...] = ()
    density: float | None = None
    category: str = ""
    source: str = "offline"  # "offline", "cache", "pubchem", "formula"

    @property
    def display_label(self) -> str:
        primary = self.name_zh or self.name_en or self.formula
        if self.name_en and self.name_en != primary:
            return f"{primary} ({self.name_en}) — {self.formula}"
        return f"{primary} — {self.formula}"


def _norm_key(text: str) -> str:
    return "".join(text.strip().lower().split())


class ChemicalResolver:
    """Resolves chemical names/aliases to formulas, MW, and optional density."""

    def __init__(
        self,
        network: NetworkController,
        settings_store: SettingsStore,
        catalog_path: Path | None = None,
    ) -> None:
        self.network = network
        self.settings_store = settings_store
        if catalog_path is None:
            if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
                catalog_path = Path(getattr(sys, "_MEIPASS")) / "core" / "chemical_catalog.json"
            else:
                catalog_path = Path(__file__).resolve().parent / "chemical_catalog.json"

        self._entries: list[ChemicalEntry] = []
        self._exact_index: dict[str, ChemicalEntry] = {}
        self._cache: dict[str, dict[str, Any]] = {}

        self._load_catalog(catalog_path)
        self._load_cache()

    def _load_catalog(self, path: Path) -> None:
        if not path.exists():
            return
        raw_items = json.loads(path.read_text(encoding="utf-8"))
        for item in raw_items:
            formula = str(item["formula"]).strip()
            try:
                mw = calculate_molar_mass(formula)
            except FormulaParseError:
                continue
            entry = ChemicalEntry(
                name_zh=str(item.get("name_zh", "")).strip(),
                name_en=str(item.get("name_en", "")).strip(),
                formula=formula,
                molar_mass=mw,
                aliases=tuple(str(a).strip() for a in item.get("aliases", []) if str(a).strip()),
                density=float(item["density"]) if item.get("density") is not None else None,
                category=str(item.get("category", "")).strip(),
                source="offline",
            )
            self._entries.append(entry)
            self._index_entry(entry)

    def _load_cache(self) -> None:
        self._cache = self.settings_store.load_chemical_cache()
        for key, item in self._cache.items():
            formula = str(item.get("formula", "")).strip()
            if not formula:
                continue
            try:
                mw = float(item.get("molar_mass") or calculate_molar_mass(formula))
            except (FormulaParseError, ValueError):
                continue
            entry = ChemicalEntry(
                name_zh=str(item.get("name_zh", "")).strip(),
                name_en=str(item.get("name_en", "")).strip(),
                formula=formula,
                molar_mass=mw,
                aliases=tuple(item.get("aliases", ())),
                density=item.get("density"),
                category=str(item.get("category", "在线缓存")).strip(),
                source="cache",
            )
            self._exact_index.setdefault(_norm_key(key), entry)
            self._index_entry(entry, overwrite=False)

    def _index_entry(self, entry: ChemicalEntry, overwrite: bool = True) -> None:
        keys = [entry.name_zh, entry.name_en, entry.formula, *entry.aliases]
        for raw_key in keys:
            if not raw_key:
                continue
            nk = _norm_key(raw_key)
            if overwrite or nk not in self._exact_index:
                self._exact_index[nk] = entry

    @property
    def catalog_entries(self) -> list[ChemicalEntry]:
        return list(self._entries)

    def completion_strings(self) -> list[str]:
        """Return deduplicated suggestion strings for QCompleter."""
        seen: set[str] = set()
        results: list[str] = []
        for entry in self._entries:
            candidates = [entry.display_label]
            if entry.name_zh:
                candidates.append(f"{entry.name_zh} ({entry.formula})")
            for alias in entry.aliases[:2]:
                if alias != entry.formula:
                    candidates.append(f"{alias} — {entry.name_zh or entry.name_en} ({entry.formula})")
            for text in candidates:
                if text not in seen:
                    seen.add(text)
                    results.append(text)
        return results

    def search_offline(self, query: str, limit: int = 12) -> list[ChemicalEntry]:
        """Rank offline/cached entries matching query (prefix > substring)."""
        q = _norm_key(query)
        if not q:
            return []

        scored: list[tuple[int, ChemicalEntry]] = []
        seen_formulas: set[tuple[str, str]] = set()
        all_candidates = list(self._entries)
        # Include cached items not already in built-in catalog
        for entry in self._exact_index.values():
            if entry.source == "cache":
                all_candidates.append(entry)

        for entry in all_candidates:
            dedup_key = (entry.formula, entry.name_zh or entry.name_en)
            if dedup_key in seen_formulas:
                continue
            fields = [entry.name_zh, entry.name_en, entry.formula, *entry.aliases]
            best_score = 999
            for f in fields:
                nf = _norm_key(f)
                if not nf:
                    continue
                if nf == q:
                    best_score = min(best_score, 0)
                elif nf.startswith(q):
                    best_score = min(best_score, 1)
                elif q in nf:
                    best_score = min(best_score, 2)
            if best_score < 999:
                seen_formulas.add(dedup_key)
                scored.append((best_score, entry))

        scored.sort(key=lambda pair: (pair[0], len(pair[1].name_zh or pair[1].name_en)))
        return [entry for _, entry in scored[:limit]]

    def resolve_offline(self, text: str) -> ChemicalEntry | None:
        """Resolve an input string strictly offline (exact catalog/cache or raw formula)."""
        cleaned = text.strip()
        if not cleaned:
            return None

        # Handle autocomplete display label format like "对苯二甲酸 (Terephthalic acid) — C8H6O4"
        if "—" in cleaned:
            left, right = cleaned.rsplit("—", 1)
            right_formula = right.strip()
            nk_right = _norm_key(right_formula)
            if nk_right in self._exact_index:
                return self._exact_index[nk_right]
            left_base = left.split("(")[0].strip()
            if _norm_key(left_base) in self._exact_index:
                return self._exact_index[_norm_key(left_base)]

        nk = _norm_key(cleaned)
        if nk in self._exact_index:
            return self._exact_index[nk]

        # If user typed something like "对苯二甲酸 (C8H6O4)", extract prefix before "("
        if "(" in cleaned and cleaned.endswith(")"):
            prefix = _norm_key(cleaned.split("(", 1)[0])
            if prefix in self._exact_index:
                return self._exact_index[prefix]

        # Direct valid chemical formula?
        try:
            mw = calculate_molar_mass(cleaned)
            return ChemicalEntry(
                name_zh="",
                name_en=cleaned,
                formula=cleaned,
                molar_mass=mw,
                source="formula",
            )
        except FormulaParseError:
            pass

        # Single unambiguous prefix/substring hit if query has >= 2 chars
        if len(nk) >= 2:
            matches = self.search_offline(cleaned, limit=2)
            if len(matches) == 1:
                return matches[0]
        return None

    def resolve_online_pubchem(self, query: str, timeout: float = 6.0) -> ChemicalEntry | None:
        """Query PubChem REST API for formula & MW. Strictly gated by NetworkController."""
        self.network.require_enabled()

        cleaned = query.strip()
        if not cleaned:
            return None

        encoded = urllib.parse.quote(cleaned, safe="")
        url = (
            "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
            f"{encoded}/property/MolecularFormula,MolecularWeight,Title/JSON"
        )
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "ChemLabStudio/1.0 (Academic Research Tool)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return None

        props = data.get("PropertyTable", {}).get("Properties", [])
        if not props:
            return None

        prop = props[0]
        formula = str(prop.get("MolecularFormula", "")).strip()
        if not formula:
            return None

        try:
            mw = calculate_molar_mass(formula)
        except FormulaParseError:
            raw_mw = prop.get("MolecularWeight")
            if raw_mw is None:
                return None
            mw = float(raw_mw)

        title = str(prop.get("Title", cleaned)).strip()
        entry = ChemicalEntry(
            name_zh=cleaned if any("\u4e00" <= ch <= "\u9fff" for ch in cleaned) else "",
            name_en=title,
            formula=formula,
            molar_mass=mw,
            aliases=(cleaned,),
            category="PubChem在线查询",
            source="pubchem",
        )

        # Persist into local cache for future offline use
        nk = _norm_key(cleaned)
        self._exact_index[nk] = entry
        self._cache[nk] = {
            "name_zh": entry.name_zh,
            "name_en": entry.name_en,
            "formula": entry.formula,
            "molar_mass": entry.molar_mass,
            "aliases": list(entry.aliases),
            "density": entry.density,
            "category": entry.category,
        }
        try:
            self.settings_store.save_chemical_cache(self._cache)
        except OSError:
            pass

        return entry

    def resolve(self, query: str, allow_online: bool = True) -> ChemicalEntry | None:
        """Offline-first resolution; falls back to PubChem only when enabled."""
        offline = self.resolve_offline(query)
        if offline is not None:
            return offline
        if allow_online and self.network.enabled:
            try:
                return self.resolve_online_pubchem(query)
            except NetworkDisabledError:
                return None
        return None
