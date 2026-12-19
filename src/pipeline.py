import json
from src.ddi_engine import DDIEngine
from src.emissions import EmissionCalculator
from src.resolver import BrandResolver


class RXLoopPipeline:
    def __init__(self) -> None:
        self.resolver = BrandResolver("data_clean/brand_aliases.csv")
        self.ddi = DDIEngine("data_clean/ddi_pairs.csv")
        self.emissions = EmissionCalculator("data_clean/emission_factors.csv")

    def run(self, brand_queries: list[str], food_items: list[str] | None = None) -> dict:
        resolved = [self.resolver.resolve(q) for q in brand_queries]
        matched_meds = [m for m in resolved if m["status"] == "matched"]
        unresolved_queries = [m["query"] for m in resolved if m["status"] != "matched"]

        ddi_report = self.ddi.evaluate_medications(matched_meds)
        emission_report = self.emissions.evaluate(food_items or [])

        return {
            "medications": resolved,
            "unresolved_queries": unresolved_queries,
            "ddi": ddi_report,
            "emissions": emission_report,
        }


if __name__ == "__main__":
    pipeline = RXLoopPipeline()
    sample = pipeline.run(
        brand_queries=["Amaryl M 1mg Tablet PR"],
        food_items=["beef (beef herd)", "dark chocolate"],
    )
    print(json.dumps(sample, indent=2))