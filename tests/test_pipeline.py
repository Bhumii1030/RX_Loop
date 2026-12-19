import pytest
from src.pipeline import RxPlatePipeline


@pytest.fixture(scope="module")
def pipeline() -> RxPlatePipeline:
    return RxPlatePipeline()


def test_amaryl_m_not_flagged_against_itself(pipeline: RxPlatePipeline) -> None:
    review = pipeline.review_regimen([{"query": "Amaryl M 1mg Tablet PR", "times": ["08:00"]}])
    med = review["medications"][0]
    assert med["status"] == "matched"
    assert sorted(med["components"]) == ["glimepiride", "metformin"]
    assert review["ddi"]["pair_count"] == 0
    assert review["ddi"]["highest_graded"] is None


def test_glycomet_returns_ambiguous_never_guesses(pipeline: RxPlatePipeline) -> None:
    res = pipeline.resolver.resolve("glycomet")
    assert res["status"] == "ambiguous"
    assert res["components"] == []
    assert len(res["options"]) > 1


def test_ciplox_and_thyronorm_match(pipeline: RxPlatePipeline) -> None:
    ciplox = pipeline.resolver.resolve("ciplox 500")
    thyronorm = pipeline.resolver.resolve("Thyronorm 50mcg")
    assert ciplox["status"] == "matched"
    assert ciplox["components"] == ["ciprofloxacin"]
    assert thyronorm["status"] == "matched"
    assert thyronorm["components"] == ["levothyroxine"]


def test_generics_resolve_and_typos_suggest_without_accepting(pipeline: RxPlatePipeline) -> None:
    iron = pipeline.resolver.resolve("ferrous sulfate")
    thyroxine = pipeline.resolver.resolve("thyroxine")
    typo = pipeline.resolver.resolve("glycomt")

    assert iron["status"] == "matched" and iron["components"] == ["iron"]
    assert thyroxine["status"] == "matched" and thyroxine["components"] == ["levothyroxine"]
    assert typo["status"] == "not_found"
    assert typo["components"] == []
    assert any("glycomet" in s for s in typo["suggestions"])


def test_duplicate_ingredients_flagged(pipeline: RxPlatePipeline) -> None:
    review = pipeline.review_regimen(
        [
            {"query": "Amaryl M 1mg Tablet PR", "times": ["08:00"]},
            {"query": "Glycomet 500 Tablet", "times": ["20:00"]},
        ]
    )
    dups = {d["ingredient"]: d for d in review["ddi"]["duplicate_ingredients"]}
    assert "metformin" in dups
    assert dups["metformin"]["count"] == 2


def test_emissions_grams_and_whole_word_safety(pipeline: RxPlatePipeline) -> None:
    # 150g of beef (beef herd) at 99.48 kg CO2e/kg = 14.922 kg CO2e
    exact = pipeline.emissions.evaluate([("beef (beef herd)", 150)])
    assert exact["total_kg_co2e"] == pytest.approx(14.922, rel=1e-4)

    # "beef" alone must be ambiguous across beef herd vs dairy herd
    amb = pipeline.emissions.evaluate([("beef", 100)])
    assert amb["items"][0]["status"] == "ambiguous"
    assert len(amb["items"][0]["candidates"]) >= 2

    # "rice pudding" must NOT match "rice"
    no_partial = pipeline.emissions.evaluate([("rice pudding", 200)])
    assert no_partial["items"][0]["status"] == "not_found"


def test_can_i_eat_dose_times_and_cipro_calcium_conflict(pipeline: RxPlatePipeline) -> None:
    missing = pipeline.can_i_eat([{"query": "Ciplox 500"}], "calcium tablet", "07:00")
    assert missing["verdict"] == "NEEDS_DOSE_TIMES"

    blocked = pipeline.can_i_eat(
        [{"query": "Ciplox 500", "times": ["08:00", "20:00"]}],
        "calcium tablet",
        "07:00",
    )
    assert blocked["verdict"] == "AVOID"
    assert blocked["conflicts"][0]["rule_id"] == "R001"