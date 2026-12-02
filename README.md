# IPL Project: Is IPL scoring rising steadily, or did something change?

A Power BI story built from ball-by-ball records of every IPL match, 2008 to 2026 (1,243 matches, 295,732 deliveries).

> **Course:** BUAN 301, Statistical Data Analysis and Visualizations
> **Author:** Sheikh Mohsin

**Finding:** IPL scoring crept up for fifteen seasons, then jumped. Since the 2023 Impact Player rule, average first-innings totals run about 20 runs above the 2008–22 trend (+22.7 in 2026). The new runs come early in the innings, the toss is a coin flip (51.4%), and death bowling is the scarcest skill (league 10.7 runs an over, Bumrah 7.1). Since 2022 nothing (toss, home ground, Elo ratings, squad strength) beats a coin flip at picking winners, so the 2027 forecast is wide open: RCB narrow favourites at 16.5%.

## Pipeline

| Step | Tool | Where |
|---|---|---|
| 1. Download Cricsheet JSON (one nested file per match) | `make download` | `data/raw/` |
| 2. Flatten to raw tables, IDs, per-ball flags | Python | `src/ingest.py`, `src/build_tables.py` |
| 3. Validate (22 tests: scorecards, reconciliations, keys) | pytest | `tests/test_data.py` |
| 4. Export one Excel file per table | Python | `data/export/*.xlsx` |
| 5. Clean (franchise and venue merges, season year, eras, phases) | Power Query | `powerbi/desktop/IPL Model.SemanticModel/` |
| 6. Elo ratings, predictor scorecard, 2027 Monte Carlo, score bands | Python | `src/model_extras.py` → `data/export/model_extras.xlsx` |
| 7. Model (star schema, 44 relationships) and 94 DAX measures | Power BI | `powerbi/measures*.dax` |
| 8. Report: 10 pages (heatmaps, waterfall, ribbon, H2H grid, decomposition tree, 2027 forecast), 2 drill-throughs, a tooltip page; sky-blue + CSK-yellow theme | Power BI | `powerbi/report/make_report.py`, `powerbi/ipl_theme.json` |
| 9. Verify every measure against pandas (701 values, all equal) | DAX queries | `powerbi/checks.dax`, `docs/reference_numbers*.md` |

## Two builds of the same report

- **Desktop (the submission):** `powerbi/desktop/IPL.pbip`. An Import-mode model in TMDL with named Power Query steps and a `DataFolder` parameter. Open it in Power BI Desktop, point `DataFolder` at `data/export/` (it must also contain `model_extras.xlsx`), refresh, then save as `.pbix`. Rebuild with `.venv/bin/python powerbi/desktop/make_pbip.py`.
- **Web (Microsoft Fabric):** the same pages over a Direct Lake model, built and checked from a Fabric notebook with the scripts in `powerbi/fabric/` (`make web` writes the parquet and Excel inputs).

## Rebuild the data

```
make data        # ingest, build tables, export xlsx, run tests
make web         # parquet + one-workbook copy for the Fabric build
make extras      # Elo, 2027 forecast, scorecard, score bands -> data/export/model_extras.xlsx
make explore     # notebooks/02_explore.ipynb and docs/reference_numbers.md
make guide       # docs/guide/ipl_guide.pdf (the LaTeX project guide)
```

## Documents

- `docs/guide/ipl_guide.pdf`: the complete project guide (29 pages): story, data, model, DAX, statistics, visuals, demo and viva
- `docs/insights.md`: the thesis, nine insights and four recommendations
- `docs/decisions.md`: every data decision, one line each
- `docs/data_dictionary.md`: every table, its grain and its links
- `docs/viva_prep.md`: demo script and viva answers
- `docs/abstract.pdf`: the one-page executive abstract

## Data licence

Cricsheet (cricsheet.org) ball-by-ball data, Open Data Commons Attribution License. Credit Cricsheet when presenting results.
