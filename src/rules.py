from __future__ import annotations

from pathlib import Path
import re
import pandas as pd

WORD_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(WORD_RE.findall(text.lower()))


def _parse_hhmm(time_str: str) -> int:
    parts = time_str.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time format '{time_str}'; expected HH:MM")
    hours, minutes = int(parts[0]), int(parts[1])
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError(f"Out-of-range time '{time_str}'")
    return hours * 60 + minutes


def _format_hhmm(total_minutes: int) -> str:
    m = total_minutes % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def _forward_hours(from_min: int, to_min: int) -> float:
    """Hours elapsed moving forward on a 24h clock from from_min to to_min."""
    diff = (to_min - from_min) % 1440
    return diff / 60.0


def _split_pipes(val: object) -> list[str]:
    if pd.isna(val):
        return []
    return [p.strip().lower() for p in str(val).split("|") if p.strip()]


class RuleEngine:
    def __init__(
        self,
        rules_path: str | Path = "data/rules.csv",
        foods_path: str | Path = "data/foods.csv",
    ) -> None:
        rules_df = pd.read_csv(rules_path)
        foods_df = pd.read_csv(foods_path)

        self._rules: list[dict] = []
        self.covered_drugs: set[str] = set()

        for row in rules_df.itertuples(index=False):
            drug = str(row.drug).strip().lower()
            self.covered_drugs.add(drug)
            self._rules.append(
                {
                    "rule_id": str(row.rule_id).strip(),
                    "drug": drug,
                    "rule_type": str(row.rule_type).strip().lower(),
                    "trigger_tags": set(_split_pipes(row.trigger_tags)),
                    "min_before_dose_hours": float(row.min_before_dose_hours)
                    if pd.notna(row.min_before_dose_hours)
                    else 0.0,
                    "min_after_dose_hours": float(row.min_after_dose_hours)
                    if pd.notna(row.min_after_dose_hours)
                    else 0.0,
                    "guidance": str(row.guidance).strip(),
                    "status": str(row.status).strip(),
                    "source_url": str(row.source_url).strip(),
                }
            )

        self._foods: list[dict] = []
        for row in foods_df.itertuples(index=False):
            name = str(row.food_name).strip()
            aliases = _split_pipes(getattr(row, "aliases", ""))
            names = [name.lower(), *aliases]
            self._foods.append(
                {
                    "food_id": str(row.food_id).strip(),
                    "food_name": name,
                    "names": names,
                    "token_sets": [_tokens(n) for n in names],
                    "tags": set(_split_pipes(row.tags)),
                    "serving_grams": float(row.serving_grams)
                    if pd.notna(getattr(row, "serving_grams", None))
                    else None,
                    "co2e_per_serving": float(row.co2e_per_serving)
                    if pd.notna(getattr(row, "co2e_per_serving", None))
                    else None,
                }
            )

    def resolve_food(self, query: str) -> dict:
        q = re.sub(r"\s+", " ", query.strip().lower())
        if not q:
            return {"query": query, "status": "not_found"}

        # 1. Exact match against food_name or aliases
        exact = [f for f in self._foods if q in f["names"]]
        if len(exact) == 1:
            return {"query": query, "status": "matched", "food": exact[0]}
        if len(exact) > 1:
            return {
                "query": query,
                "status": "ambiguous",
                "candidates": [f["food_name"] for f in exact],
            }

        # 2. Whole-word token match
        q_tokens = _tokens(q)
        if not q_tokens:
            return {"query": query, "status": "not_found"}

        matches = [
            f
            for f in self._foods
            if any(q_tokens.issubset(tset) for tset in f["token_sets"])
        ]
        if len(matches) == 1:
            return {"query": query, "status": "matched", "food": matches[0]}
        if len(matches) > 1:
            return {
                "query": query,
                "status": "ambiguous",
                "candidates": [f["food_name"] for f in matches],
            }

        return {"query": query, "status": "not_found"}

    def with_food_notes(self, regimen: dict[str, list[str]]) -> list[dict]:
        notes = []
        for drug in sorted(regimen.keys()):
            for rule in self._rules:
                if rule["drug"] == drug and rule["rule_type"] == "meal_timing":
                    notes.append(
                        {
                            "rule_id": rule["rule_id"],
                            "drug": drug,
                            "guidance": rule["guidance"],
                            "status": rule["status"],
                            "source_url": rule["source_url"],
                        }
                    )
        return notes

    def can_i_eat(
        self,
        food_name: str,
        eat_time: str,
        regimen: dict[str, list[str]],
        slot_type: str = "meal",
    ) -> dict:
        food_res = self.resolve_food(food_name)
        if food_res["status"] == "not_found":
            return {
                "verdict": "UNKNOWN_FOOD",
                "food_query": food_name,
                "eat_time": eat_time,
                "slot_type": slot_type,
                "conflicts": [],
            }
        if food_res["status"] == "ambiguous":
            return {
                "verdict": "AMBIGUOUS_FOOD",
                "food_query": food_name,
                "candidates": food_res["candidates"],
                "eat_time": eat_time,
                "slot_type": slot_type,
                "conflicts": [],
            }

        food = food_res["food"]
        eat_min = _parse_hhmm(eat_time)
        conflicts = []

        for drug, dose_times in sorted(regimen.items()):
            drug_rules = [
                r
                for r in self._rules
                if r["drug"] == drug
                and r["rule_type"] == "separation"
                and (r["trigger_tags"] & food["tags"])
            ]
            if not drug_rules:
                continue

            for dose_str in dose_times:
                dose_min = _parse_hhmm(dose_str)
                hours_before_dose = _forward_hours(eat_min, dose_min)
                hours_after_dose = _forward_hours(dose_min, eat_min)

                for rule in drug_rules:
                    req_before = rule["min_before_dose_hours"]
                    req_after = rule["min_after_dose_hours"]

                    too_close_before = req_before > 0 and 0 <= hours_before_dose < req_before
                    too_close_after = req_after > 0 and 0 <= hours_after_dose < req_after

                    if too_close_before or too_close_after:
                        conflicts.append(
                            {
                                "rule_id": rule["rule_id"],
                                "drug": drug,
                                "dose_time": dose_str,
                                "eat_time": eat_time,
                                "matched_tags": sorted(rule["trigger_tags"] & food["tags"]),
                                "min_before_dose_hours": req_before,
                                "min_after_dose_hours": req_after,
                                "safe_before": _format_hhmm(dose_min - int(req_before * 60))
                                if req_before > 0
                                else None,
                                "safe_after": _format_hhmm(dose_min + int(req_after * 60))
                                if req_after > 0
                                else None,
                                "guidance": rule["guidance"],
                                "rule_status": rule["status"],
                                "source_url": rule["source_url"],
                            }
                        )

        return {
            "verdict": "AVOID" if conflicts else "SAFE",
            "food": food["food_name"],
            "tags": sorted(food["tags"]),
            "eat_time": eat_time,
            "slot_type": slot_type,
            "conflicts": conflicts,
        }