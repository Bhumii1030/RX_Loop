from itertools import combinations
from pathlib import Path
import pandas as pd

SEVERITY_RANK = {
    "Major": 4,
    "Moderate": 3,
    "Minor": 2,
    "reported_ungraded": 1,
    "not_in_database": 0,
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
        salt_sources: dict[str, list[str]] = {}
        for med in resolved_meds:
            for salt in med.get("components", []):
                key = salt.strip().lower()
                salt_sources.setdefault(key, []).append(med["brand"])

        results = []
        highest_rank = -1
        highest_label = "no_pairs"

        for salt_a, salt_b in combinations(sorted(salt_sources.keys()), 2):
            outcome = self.check_pair(salt_a, salt_b)
            outcome["brands_involved"] = {
                salt_a: salt_sources[salt_a],
                salt_b: salt_sources[salt_b],
            }
            results.append(outcome)

            rank_key = (
                outcome["severity"]
                if outcome["state"] == "graded"
                else outcome["state"]
            )
            rank = SEVERITY_RANK.get(rank_key, 0)
            if rank > highest_rank:
                highest_rank = rank
                highest_label = rank_key

        return {
            "overall_risk": highest_label,
            "pair_count": len(results),
            "interactions": results,
        }