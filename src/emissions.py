from pathlib import Path
import pandas as pd


class EmissionCalculator:
    def __init__(self, csv_path: str | Path = "data_clean/emission_factors.csv") -> None:
        df = pd.read_csv(csv_path)
        self._records: dict[str, dict] = {}

        for row in df.itertuples(index=False):
            key = str(row.entity_key).strip().lower()
            self._records[key] = {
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

    def lookup_item(self, query: str) -> dict:
        q = query.strip().lower()
        if not q:
            return {"query": query, "status": "not_found", "match_type": None, "data": None}

        # 1. Exact match on canonical entity_key
        if q in self._records:
            return {
                "query": query,
                "status": "matched",
                "match_type": "exact",
                "data": self._records[q],
            }

        # 2. Substring fallback (prefer shortest matching entity_key)
        candidates = [
            key for key in self._records if q in key or key in q
        ]
        if candidates:
            best_key = min(candidates, key=len)
            return {
                "query": query,
                "status": "matched",
                "match_type": "partial",
                "data": self._records[best_key],
            }

        return {"query": query, "status": "not_found", "match_type": None, "data": None}

    def evaluate(self, items: list[str]) -> dict:
        lookups = [self.lookup_item(item) for item in items]
        matched = [entry["data"] for entry in lookups if entry["status"] == "matched"]

        boundaries = sorted({item["system_boundary"] for item in matched})
        boundary_mismatch = len(boundaries) > 1

        if not matched:
            total_kg_co2e = 0.0
            warning = None
        elif boundary_mismatch:
            total_kg_co2e = None
            warning = (
                "Mixed system boundaries detected across matched items; "
                "combined total suppressed to avoid comparing farm-gate and supply-chain figures."
            )
        else:
            total_kg_co2e = round(sum(item["kg_co2e_per_kg"] for item in matched), 4)
            warning = None

        return {
            "items": lookups,
            "matched_count": len(matched),
            "system_boundaries": boundaries,
            "boundary_mismatch": boundary_mismatch,
            "total_kg_co2e_per_kg": total_kg_co2e,
            "warning": warning,
        }


if __name__ == "__main__":
    calc = EmissionCalculator()
    print(calc.evaluate(["beef (beef herd)", "dark chocolate"]))