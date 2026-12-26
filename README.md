# Medigram

**Clinical medication timing meets planetary health.**

Medigram is an educational medicine-and-food companion for patients and caregivers in India. It resolves Indian brand-name medicines to their active ingredients, screens for drug–drug interactions, checks whether a food or supplement clashes with dose times, suggests safe alternatives, estimates the greenhouse-gas footprint of a meal, and explains how to dispose of medicine packaging. All you need to do is enter your medicines and dose time.

> **Medical disclaimer.** Medigram is an educational prototype and **not medical advice**. The interaction data is a subset and the timing rules are curated by hand, so *no result does not mean safe*. Confirm medicines, food spacing and disposal with a doctor or pharmacist. Do not enter real patient information.

- **Live demo:** https://medigram-hck.streamlit.app/
- **Demo video:** https://youtu.be/--5LPKbHq28?si=zzTTTuk21V2uGEvv
- **GenHacks track:** Healthcare & Environmental
  
## 1. Why Medigram?

- **Timing gaps are easy to miss.** Medicines such as ciprofloxacin and levothyroxine can interact with dairy, calcium, iron, antacids, or meals, yet prescriptions rarely spell out safe windows.
- **Patients need alternatives, not just a "no."** When a food has to wait, people need the earliest clear time and realistic swaps.
- **Disposal varies by format.** Blister strips, plastic bottles, glass bottles, and expired medicines need different handling at home.

## 2. Features
Medigram uses a **single-scroll Streamlit layout** with a **Check My Medicines** trigger (replacing the earlier multi-tab and `Continue` button flow) backed by `RxPlatePipeline`:

1. **Add medicines & live suggestions**
   - Add medicines as cards with strength, 12h/24h clock format, and dose times (plus an optional raw `name @ HH:MM` editor).
   - Live prefix- and substring-based brand suggestion dropdown under the medicine name field.
   - Ambiguous names (such as *Glycomet*) ask you to choose rather than guessing; unrecognised names surface suggestions and are excluded from safety checks.
2. **Medicine check**
   - Recognises Indian brand and generic names, including common interfering products (*Shelcal*, *Digene*, *Gelusil*, *Orofer XT*, *Livogen*).
   - Screens ingredient pairs against a DDInter 2.0 subset (ATC classes A, B, and H), flags duplicate ingredients, and separates ungraded pairs from graded ones.
   - Highlights mineral/antacid spacing warnings (iron, calcium, antacids, zinc) and safety cards (ciprofloxacin, metformin, levothyroxine, iron) with source links, verification badges, and a 24-hour routine view.
3. **Can I eat this now?**
   - Evaluates directional before/after windows (including past midnight) and meal-vs-standalone exemptions.
   - Returns `SAFE`, `AVOID` (with `wait_until` or skip guidance past 12 hours), `CAN'T CHECK`, or a prompt for missing dose times.
   - After an `AVOID`, suggests up to three passing foods (excluding supplements), showing CO₂e only where emission data exists.
4. **Meal carbon footprint**
   - Parses `food, grams` lines for per-item and total kg CO₂e estimates; refuses silent resolution on ambiguous names and suppresses totals when system boundaries conflict.
5. **Packaging, disposal & summary**
   - Infers pack type from pack-size labels (blister strips, plastic bottles, glass droppers) with Indian disposal guidance and leftover/expired medicine warnings.
   - Provides a downloadable/printable session summary for sharing with a clinician.

## Safety by design

- Never reports a food as safe when a medicine is unrecognised, unconfirmed, missing dose times, or lacks a rule on file.
- Never recommends a medicine or dose.
- Marks unverified rules explicitly in the UI and data.

## How it works

```text
medicine names -> resolver -> ingredients -> DDInter subset check
                                   |
dose times + food -> rule engine (before/after windows, midnight wrap) -> verdict + wait_until
meal in grams -> emission factors -> kg CO2e
pack-size label -> packaging guide 
``` 

## 3. Clinical honesty and verification

Facts from drug labels are kept apart from unverified advice in both the data and the interface.

**Timing rules (`data/rules.csv`, 11 rules covering ciprofloxacin, levothyroxine, iron and metformin)**

| Status | Rules | What they say |
|---|---|---|
| Verified against the ciprofloxacin label (2026-12-19) | R001–R003 | Take ciprofloxacin at least 2 hours before or at least 6 hours after calcium, iron, zinc or antacid products; calcium-fortified juice and dairy alone should be avoided, but are fine as part of a meal. |
| `needs_verification` (shown with a ⚠ in the app) | R004–R011 | Iron after milk/calcium/antacids; tea and coffee with iron (advisory); standalone-dairy hours for ciprofloxacin (a conservative assumption, because the label says only "concurrent"); levothyroxine empty-stomach and mineral spacing; metformin with meals; alcohol (advisory). |

Verification here means a student checked each rule against its cited page. It is **not** clinical validation.

**Packaging guide (`data/packaging_guide.csv`).** Expired medicines are "domestic hazardous waste" under the Solid Waste Management Rules 2016. CDSCO's guidance includes a flush list of 17 drugs (mostly opioids and sedatives), none of which are in Medigram's rules. A `verification` column records what was confirmed, for example that EcoVeda runs a blister recycling programme, and what was not (some recyclers and local collection points).

## 4. Known limitations

- **Interactions:** Limited to DDInter ATC classes A, B, and H and ingredients present in the brand lookup table.
- **Rules:** Covers four active ingredients; other medicines show no timing rules on file.
- **Foods and Emission data:** ~40 hand-tagged foods/supplements; emission factors are global raw-commodity averages (Poore & Nemecek, 2018), not Indian recipes or local PIN-code take-back directories.
- **Brands:** the open brand dataset's original source is unclear and it may contain errors.
- **No clinical validation,** and no real patient data is stored or collected.

## 5. Repository layout

```
medigram/
├── app.py                  # Single-scroll Streamlit UI, medicine cards, live brand dropdown, Check My Medicines flow
├── requirements.txt        # Runtime dependencies (Streamlit Community Cloud)
├── requirements-dev.txt    # Dev/test dependencies (pytest, etc.)
├── README.md               # Project overview, safety disclosures, setup, credits
├── assets/                 # Visual assets (e.g., p1.png)
├── src/
│   ├── pipeline.py         # RxPlatePipeline orchestrating resolution, DDI, timing rules, and emissions
│   ├── resolver.py         # Indian brand/generic resolution and ambiguity handling
│   ├── ddi_engine.py       # Ingredient-pair interaction screening (DDInter subset)
│   ├── rules.py            # RuleEngine for directional windows, midnight wrap, and wait_until
│   └── emissions.py        # Gram-based CO2e calculation and boundary checks
├── data/
│   ├── rules.csv           # Timing rules with source links and verification flags
│   ├── foods.csv           # Food and supplement catalog with clinical tags
│   ├── medicine_cards.csv  # Safety cards for key active ingredients
│   └── packaging_guide.csv # Pack-type inference and Indian disposal guidance
├── data_clean/
│   ├── brand_aliases.csv   # Normalized brand aliases, compositions, and pack sizes
│   ├── ddi_pairs.csv       # Adapted DDInter 2.0 subset (ATC classes A, B, H)
│   └── emission_factors.csv# Raw-commodity emission factors (kg CO2e/kg)
├── notebooks/              # Data cleaning and export notebooks
└── tests/
    ├── test_app.py         # Streamlit AppTest interface & single-scroll tests
    └── ...                 # Rule, pipeline, food catalog, swap, and safety tests
```

## 6. Data sources, credits and licences

| Resource | Use | Licence / terms |
|---|---|---|
| [DDInter 2.0](https://ddinter2.scbdd.com/) (Release 2024-05-14) — subset covering ATC classes A, B, and H (`data_clean/ddi_pairs.csv`) | Drug–drug interaction screening (ATC A, B, H subset) | © Computational Biology & Drug Design Group (All Rights Reserved); attributed for non-commercial educational and hackathon prototype use |
| Open Indian medicine dataset (`junioralive/Indian-Medicine-Dataset`) | Brand names, compositions, and pack sizes in `data_clean/brand_aliases.csv` | MIT (repository licence); origin of the underlying rows not stated |
| [FDA DailyMed](https://dailymed.nlm.nih.gov/) and [MedlinePlus](https://medlineplus.gov/) | Source links, timing rules, and paraphrased safety cards | Linked and paraphrased, not copied; copyright remains with each publisher |
| [Our World in Data](https://ourworldindata.org/environmental-impacts-of-food), Poore & Nemecek (2018), *Science* | Raw-commodity emission factors in `data_clean/emission_factors.csv` | CC BY 4.0 |
| [CDSCO disposal guidance](https://cdsco.gov.in/), Solid Waste Management Rules 2016, [EcoVeda case study](https://ic-ce.com/case-study-ecoveda-indias-first-dedicated-medical-blister-recycling-program/) | Packaging and disposal guidance (`data/packaging_guide.csv`) | Public regulatory documents; case study cited |
| AI assistance | Code, review, design assistance, and cross-checking |  Claude, Gemini, Google Ai Studio, canva|
| `assets/p1.png` | Doctor illustration | lovable  |

## 7. Run locally

Python 3.11 or newer.

```bash
git clone [https://github.com/Bhumii1030/Medigram.git](https://github.com/Bhumii1030/Medigram.git)
cd Medigram
python -m venv .venv
# Windows PowerShell:  .\.venv\Scripts\Activate.ps1
# macOS / Linux:       source .venv/bin/activate
pip install -r requirements.txt
python -m streamlit run app.py
```

## 8. Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The suite covers the backend (brand resolution, interactions, rule windows including boundaries and past-midnight wrap), the food catalog (no duplicate aliases, mineral-rich foods not treated as mineral products), the alternatives feature, and the Streamlit screens (`AppTest`).

## 9. Future scope

- Camera scan of blister strips and bottles to read brand, ingredients, expiry and packaging type and Meal-photo portion and CO₂e estimation.
- Clinical/pharmacist sign-off(name and date) on every rule.
- Take-back and plastic-waste-processor lookup by PIN code.
- automated dose and meal scheduling.
- Full DDInter coverage and an automatic day planner that schedules doses and meals together.
