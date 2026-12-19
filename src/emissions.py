from __future__ import annotations

from pathlib import Path
import re
import pandas as pd

WORD_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(WORD_RE.findall(text.lower()))


class EmissionCalculator:
    def __init__(self, csv_path: str | Path = "data_clean/emission_factors.csv") -> None:
        df = pd.read_csv(csv_path)
        self._records: dict[str, dict] = {}
        self._token_index: list[tuple[set[str], dict]] = []

        for row in df.itertuples(index=False):
            key = str(row.entity_key).strip().lower()
            rec = {
                "food_entity": str(row.food_entity).strip(),
                "entity_key": key,
                "kg_co2e_per_kg": float(row.kg_co2e_per_kg),
                "impact_band": str(row.impact_band).strip(),
                "source": str(row.source).strip(),
                "data_year": int(row.data_year) if pd.notna(row.data_year) else None,
                "publication_year": (
                    int(row.publication_year) if pd.notna(row.publication_year) else None
                ),
                "system_boundary": str(row.system_boundary).strip(),
            }
            self._records[key] = rec
            self._token_index.append((_tokens(key), rec))

    def lookup_item(self, query: str) -> dict:
        q = re.sub(r"\s+", " ", query.strip().lower())
        if not q:
            return {"query": query, "status": "not_found", "data": None}

        # 1. Exact match on entity_key
        if q in self._records:
            return {
                "query": query,
                "status": "matched",
                "match_type": "exact",
                "data": self._records[q],
            }

        # 2. Whole-word subset match (every query token must appear as a whole word in entity_key)
        q_tokens = _tokens(q)
        if not q_tokens:
            return {"query": query, "status": "not_found", "data": None}

        matches = [
            rec for key_tokens, rec in self._token_index if q_tokens.issubset(key_tokens)
        ]

        if len(matches) == 1:
            return {
                "query": query,
                "status": "matched",
                "match_type": "whole_word",
                "data": matches[0],
            }
        if len(matches) > 1:
            return {
                "query": query,
                "status": "ambiguous",
                "candidates": [
                    {
                        "food_entity": m["food_entity"],
                        "entity_key": m["entity_key"],
                        "kg_co2e_per_kg": m["kg_co2e_per_kg"],
                        "system_boundary": m["system_boundary"],
                    }
                    for m in sorted(matches, key=lambda r: r["entity_key"])
                ],
                "data": None,
            }

        return {"query": query, "status": "not_found", "data": None}

    def evaluate(self, items: list[tuple[str, float] | dict]) -> dict:
        """items: [("beef (beef herd)", 150), ("dark chocolate", 30)] or [{"food": ..., "grams": ...}]"""
        evaluated_items = []
        matched_rows = []

        for entry in items:
            if isinstance(entry, dict):
                food_name = str(entry["food"])
                grams = float(entry["grams"])
            else:
                food_name, grams = str(entry[0]), float(entry[1])

            if grams < 0:
                raise ValueError(f"Grams must be non-negative, got {grams} for '{food_name}'")

            res = self.lookup_item(food_name)
            res["grams"] = grams

            if res["status"] == "matched":
                factor = res["data"]["kg_co2e_per_kg"]
                res["kg_co2e"] = round((grams / 1000.0) * factor, 4)
                matched_rows.append(res)
            else:
                res["kg_co2e"] = None

            evaluated_items.append(res)

        boundaries = sorted({r["data"]["system_boundary"] for r in matched_rows})
        boundary_mismatch = len(boundaries) > 1
        incomplete = any(r["status"] != "matched" for r in evaluated_items)

        if not matched_rows:
            total_kg_co2e = 0.0 if not incomplete else None
            warning = None
        elif boundary_mismatch:
            total_kg_co2e = None
            warning = (
                "Mixed system boundaries detected across matched items; "
                "combined total suppressed to avoid comparing farm-gate and supply-chain figures."
            )
        else:
            total_kg_co2e = round(sum(r["kg_co2e"] for r in matched_rows), 4)
            warning = (
                "Some food items were ambiguous or not found and are excluded from the total."
                if incomplete
                else None
            )

        return {
            "items": evaluated_items,
            "matched_count": len(matched_rows),
            "system_boundaries": boundaries,
            "boundary_mismatch": boundary_mismatch,
            "total_kg_co2e": total_kg_co2e,
            "warning": warning,
        }