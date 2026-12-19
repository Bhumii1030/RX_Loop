from __future__ import annotations

from itertools import combinations
from pathlib import Path
import pandas as pd

GRADED_RANK = {
    "Major": 3,
    "Moderate": 2,
    "Minor": 1,
}

ATC_SCOPE_NOTE = (
    "Pair not found in current DDInter subset (ATC classes A, B, and H only); "
    "absence here does not confirm clinical safety."
)


class DDIEngine:
    def __init__(self, csv_path: str | Path = "data_clean/ddi_pairs.csv") -> None:
        df = pd.read_csv(csv_path)
        self._lookup: dict[tuple[str, str], str] = {}

        for row in df.itertuples(index=False):
            d1 = str(row.drug_1).strip().lower()
            d2 = str(row.drug_2).strip().lower()
            if d1 and d2 and d1 != d2:
                pair = tuple(sorted((d1, d2)))
                self._lookup[pair] = str(row.level).strip()

    def check_pair(self, salt_a: str, salt_b: str) -> dict:
        a, b = salt_a.strip().lower(), salt_b.strip().lower()
        pair = tuple(sorted((a, b)))
        raw_level = self._lookup.get(pair)

        if raw_level is None:
            return {
                "pair": list(pair),
                "state": "not_in_database",
                "severity": None,
                "note": ATC_SCOPE_NOTE,
            }
        if raw_level.lower() == "unknown":
            return {
                "pair": list(pair),
                "state": "reported_ungraded",
                "severity": "Unknown",
                "note": "Interaction documented in DDInter without a graded severity tier.",
            }
        return {
            "pair": list(pair),
            "state": "graded",
            "severity": raw_level,
            "note": None,
        }

    def evaluate_medications(self, resolved_meds: list[dict]) -> dict:
        # Map each salt to list of (med_index, brand_name)
        salt_entries: dict[str, list[tuple[int, str]]] = {}
        for idx, med in enumerate(resolved_meds):
            brand = med.get("brand") or med.get("query") or f"med_{idx}"
            for salt in set(med.get("components", [])):
                key = salt.strip().lower()
                if key:
                    salt_entries.setdefault(key, []).append((idx, brand))

        # Flag duplicate active ingredients across separate products
        duplicate_ingredients = [
            {
                "ingredient": salt,
                "brands": [brand for _, brand in entries],
                "count": len(entries),
            }
            for salt, entries in sorted(salt_entries.items())
            if len(entries) > 1
        ]

        results = []
        counts = {
            "Major": 0,
            "Moderate": 0,
            "Minor": 0,
            "reported_ungraded": 0,
            "not_in_database": 0,
        }
        highest_graded: str | None = None
        highest_rank = 0

        for salt_a, salt_b in combinations(sorted(salt_entries.keys()), 2):
            entries_a = salt_entries[salt_a]
            entries_b = salt_entries[salt_b]

            # Skip pairs that only co-occur inside the exact same single product
            has_cross_product_pair = any(
                idx_a != idx_b for idx_a, _ in entries_a for idx_b, _ in entries_b
            )
            if not has_cross_product_pair:
                continue

            outcome = self.check_pair(salt_a, salt_b)
            outcome["brands_involved"] = {
                salt_a: sorted({brand for _, brand in entries_a}),
                salt_b: sorted({brand for _, brand in entries_b}),
            }
            results.append(outcome)

            if outcome["state"] == "graded":
                sev = outcome["severity"]
                counts[sev] = counts.get(sev, 0) + 1
                rank = GRADED_RANK.get(sev, 0)
                if rank > highest_rank:
                    highest_rank = rank
                    highest_graded = sev
            else:
                state = outcome["state"]
                counts[state] = counts.get(state, 0) + 1

        summary_parts = []
        for label in ("Major", "Moderate", "Minor"):
            if counts[label]:
                summary_parts.append(f"{counts[label]} {label}")
        if counts["reported_ungraded"]:
            summary_parts.append(f"{counts['reported_ungraded']} reported but ungraded")

        summary_text = ", ".join(summary_parts) if summary_parts else "No interactions detected"

        return {
            "highest_graded": highest_graded,
            "counts": counts,
            "summary": summary_text,
            "duplicate_ingredients": duplicate_ingredients,
            "pair_count": len(results),
            "interactions": results,
        }