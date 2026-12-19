from pathlib import Path
import re
import pandas as pd

DOSAGE_FORM_RE = re.compile(
    r"\b(?:\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)|"
    r"tablets?|capsules?|syrup|suspension|drops|pr|sr|xr|er|cr|mr|od|bd|forte|plus)\b",
    re.I,
)


def _split_pipes(val: object) -> list[str]:
    if pd.isna(val):
        return []
    return [part.strip().lower() for part in str(val).split("|") if part.strip()]


def _strip_dosage_form(text: str) -> str:
    cleaned = DOSAGE_FORM_RE.sub(" ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


class BrandResolver:
    def __init__(self, csv_path: str | Path = "data_clean/brand_aliases.csv") -> None:
        df = pd.read_csv(csv_path)
        self._exact_map: dict[str, dict] = {}
        self._records: list[dict] = []
        self._known_salts: set[str] = set()

        for row in df.itertuples(index=False):
            name_key = str(row.name_key).strip().lower()
            components = _split_pipes(row.components)
            generic_keys = _split_pipes(row.generic_keys)

            rec = {
                "id": int(row.id),
                "brand": str(row.name).strip(),
                "name_key": name_key,
                "base_key": _strip_dosage_form(name_key),
                "pack_size_label": str(row.pack_size_label).strip(),
                "components": components,
                "generic_keys": generic_keys,
            }
            self._exact_map[name_key] = rec
            self._records.append(rec)
            self._known_salts.update(components)
            self._known_salts.update(generic_keys)

    def _format_hit(self, rec: dict, query: str, match_type: str, candidates: list[dict] | None = None) -> dict:
        return {
            "query": query,
            "status": "matched",
            "match_type": match_type,
            "id": rec["id"],
            "brand": rec["brand"],
            "pack_size_label": rec["pack_size_label"],
            "components": rec["components"],
            "generic_keys": rec["generic_keys"],
            "candidate_count": len(candidates) if candidates else 1,
            "other_candidates": [c["brand"] for c in (candidates or [])[1:5]],
        }

    def resolve(self, query: str) -> dict:
        q = re.sub(r"\s+", " ", query.strip().lower())
        if not q:
            return {
                "query": query,
                "status": "not_found",
                "match_type": None,
                "brand": query,
                "components": [],
                "generic_keys": [],
            }

        # 1. Exact match on normalized name_key
        if q in self._exact_map:
            return self._format_hit(self._exact_map[q], query, "exact")

        # 2. Prefix match (e.g., "Amaryl M 1mg" -> "Amaryl M 1mg Tablet PR")
        prefix_hits = sorted(
            [r for r in self._records if r["name_key"].startswith(q)],
            key=lambda r: len(r["name_key"]),
        )
        if prefix_hits:
            return self._format_hit(prefix_hits[0], query, "prefix", prefix_hits)

        # 3. Base-name match after stripping strength & dosage form
        q_base = _strip_dosage_form(q)
        if q_base:
            base_hits = sorted(
                [r for r in self._records if r["base_key"] == q_base or r["base_key"].startswith(q_base + " ")],
                key=lambda r: len(r["name_key"]),
            )
            if base_hits:
                return self._format_hit(base_hits[0], query, "normalized_base", base_hits)

        # 4. Direct generic salt fallback (e.g., user enters "metformin" or "glimepiride")
        if q in self._known_salts:
            return {
                "query": query,
                "status": "matched",
                "match_type": "generic_direct",
                "id": None,
                "brand": q,
                "pack_size_label": None,
                "components": [q],
                "generic_keys": [q],
                "candidate_count": 1,
                "other_candidates": [],
            }

        return {
            "query": query,
            "status": "not_found",
            "match_type": None,
            "brand": query,
            "components": [],
            "generic_keys": [],
        }


if __name__ == "__main__":
    resolver = BrandResolver()
    print(resolver.resolve("Amaryl M 1mg"))
    