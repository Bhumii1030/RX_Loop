from __future__ import annotations

import difflib
from pathlib import Path
import re
import pandas as pd

# Keep "forte" and "plus" intact; fix % pattern (no trailing \b after %)
DOSAGE_FORM_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu)\b|\b\d+(?:\.\d+)?\s*%|"
    r"\b(?:tablets?|capsules?|syrup|suspension|drops|pr|sr|xr|er|cr|mr|od|bd)\b)",
    re.I,
)

UNIT_SPACING_RE = re.compile(r"(\d)\s+(mg|mcg|g|ml|iu|%)\b", re.I)

GENERIC_SYNONYMS: dict[str, str] = {
    "ferrous sulfate": "iron",
    "ferrous sulphate": "iron",
    "ferrous ascorbate": "iron",
    "ferrous fumarate": "iron",
    "ferrous gluconate": "iron",
    "ferrous bisglycinate": "iron",
    "ferric citrate": "iron",
    "ferric ammonium citrate": "iron",
    "sodium feredetate": "iron",
    "elemental iron": "iron",
    "iron hydroxide polymaltose": "iron",
    "thyroxine": "levothyroxine",
    "l-thyroxine": "levothyroxine",
    "levothyroxine sodium": "levothyroxine",
    "paracetamol": "paracetamol",
    "acetaminophen": "paracetamol",
}


def _split_pipes(val: object) -> list[str]:
    if pd.isna(val):
        return []
    return [part.strip().lower() for part in str(val).split("|") if part.strip()]


def _normalize_text(text: str) -> str:
    s = re.sub(r"\s+", " ", text.strip().lower())
    s = UNIT_SPACING_RE.sub(r"\1\2", s)
    return s


def _strip_dosage_form(text: str) -> str:
    cleaned = DOSAGE_FORM_RE.sub(" ", _normalize_text(text))
    return re.sub(r"\s+", " ", cleaned).strip()


class BrandResolver:
    def __init__(self, csv_path: str | Path = "data_clean/brand_aliases.csv") -> None:
        df = pd.read_csv(csv_path)
        self._exact_map: dict[str, list[dict]] = {}
        self._records: list[dict] = []
        self._known_salts: set[str] = set()

        for row in df.itertuples(index=False):
            raw_key = str(row.name_key).strip().lower()
            norm_key = _normalize_text(raw_key)
            components = _split_pipes(row.components)
            generic_keys = _split_pipes(row.generic_keys)

            rec = {
                "id": int(row.id),
                "brand": str(row.name).strip(),
                "name_key": norm_key,
                "base_key": _strip_dosage_form(norm_key),
                "pack_size_label": str(row.pack_size_label).strip(),
                "components": components,
                "generic_keys": generic_keys,
            }
            self._exact_map.setdefault(norm_key, []).append(rec)
            self._records.append(rec)
            self._known_salts.update(components)
            self._known_salts.update(generic_keys)

        self._suggestion_vocab: list[str] = sorted(
            {r["base_key"] for r in self._records if r["base_key"]}
            | self._known_salts
            | set(GENERIC_SYNONYMS.keys())
        )

    def _matched(self, rec: dict, query: str, match_type: str) -> dict:
        return {
            "query": query,
            "status": "matched",
            "match_type": match_type,
            "id": rec["id"],
            "brand": rec["brand"],
            "pack_size_label": rec["pack_size_label"],
            "components": rec["components"],
            "generic_keys": rec["generic_keys"],
        }

    def _ambiguous(self, query: str, candidates: list[dict], reason: str) -> dict:
        seen = set()
        options = []
        for c in candidates:
            if c["brand"] not in seen:
                seen.add(c["brand"])
                options.append(
                    {
                        "id": c["id"],
                        "brand": c["brand"],
                        "components": c["components"],
                        "pack_size_label": c["pack_size_label"],
                    }
                )
        return {
            "query": query,
            "status": "ambiguous",
            "reason": reason,
            "options": options[:15],
            "total_options": len(options),
            "components": [],
            "generic_keys": [],
        }

    def _decide_candidates(self, query: str, hits: list[dict], match_type: str) -> dict:
        if len(hits) == 1:
            return self._matched(hits[0], query, match_type)

        # Only auto-accept multiple rows if they share the exact same normalized name AND components
        distinct_products = {
            (h["name_key"], tuple(sorted(h["components"]))) for h in hits
        }
        if len(distinct_products) == 1:
            return self._matched(hits[0], query, match_type)

        return self._ambiguous(
            query,
            sorted(hits, key=lambda r: r["name_key"]),
            f"Multiple distinct products match '{query}'. Please confirm the exact product.",
        )

    def _get_suggestions(self, q: str) -> list[str]:
        q_base = _strip_dosage_form(q) or q
        matches = difflib.get_close_matches(q_base, self._suggestion_vocab, n=5, cutoff=0.72)
        return matches

    def resolve(self, query: str) -> dict:
        q = _normalize_text(query)
        if not q:
            return {
                "query": query,
                "status": "not_found",
                "suggestions": [],
                "components": [],
                "generic_keys": [],
            }

        # 1. Exact normalized brand name match
        if q in self._exact_map:
            return self._decide_candidates(query, self._exact_map[q], "exact")

        # 2. Direct generic salt or synonym match (e.g., "ferrous sulfate", "thyroxine")
        canonical_salt = GENERIC_SYNONYMS.get(q) or (q if q in self._known_salts else None)
        if canonical_salt:
            return {
                "query": query,
                "status": "matched",
                "match_type": "generic_direct",
                "id": None,
                "brand": canonical_salt,
                "pack_size_label": None,
                "components": [canonical_salt],
                "generic_keys": [canonical_salt],
            }

        # 3. Word-bounded prefix match (e.g., "ciplox 500" -> "ciplox 500 tablet", "glycomet" -> ambiguous)
        prefix_re = re.compile(rf"^{re.escape(q)}(?:\b|$)")
        prefix_hits = [r for r in self._records if prefix_re.search(r["name_key"])]
        if prefix_hits:
            return self._decide_candidates(query, prefix_hits, "prefix")

        # 4. Base-name match after stripping strength & dosage form (preserving forte/plus)
        q_base = _strip_dosage_form(q)
        if q_base and q_base != q:
            base_hits = [r for r in self._records if r["base_key"] == q_base]
            if base_hits:
                return self._decide_candidates(query, base_hits, "normalized_base")

        # 5. Not found -> provide typo suggestions without auto-accepting
        return {
            "query": query,
            "status": "not_found",
            "suggestions": self._get_suggestions(q),
            "components": [],
            "generic_keys": [],
        }