# IPL Project: Is IPL scoring rising steadily, or did something change?

A Power BI story built from ball-by-ball records of every IPL match, 2008 to 2026 (1,243 matches, 295,732 deliveries).

> **Course:** BUAN 301, Statistical Data Analysis and Visualizations
> **Author:** Sheikh Mohsin

**Finding:** IPL scoring crept up for fifteen seasons, then jumped. Since the 2023 Impact Player rule, average first-innings totals run about 20 runs above the 2008–22 trend (+22.7 in 2026). The new runs come in the powerplay, the toss is a coin flip (51.4%), and death bowling is the scarcest skill (league 10.7 runs an over, Bumrah 7.1).

## Pipeline

| Step | Tool | Where |
|---|---|---|
| 1. Download Cricsheet JSON (one nested file per match) | `make download` | `data/raw/` |
| 2. Flatten to raw tables, IDs, per-ball flags | Python | `src/ingest.py`, `src/build_tables.py` |
| 3. Validate (22 tests: scorecards, reconciliations, keys) | pytest | `tests/test_data.py` |
| 4. Export one Excel file per table | Python | `data/export/*.xlsx` |
| 5. Clean (franchise and venue merges, season year, eras, phases) | Power Query | `powerbi/desktop/IPL Model.SemanticModel/` |
| 6. Model (star schema, 42 relationships) and 62 DAX measures | Power BI | `powerbi/measures.dax`, `powerbi/measures_optional.dax` |
| 7. Report: 8 story pages, 2 drill-throughs, a tooltip page | Power BI | `powerbi/report/make_report.py` |
| 8. Verify every measure against pandas (543 values, all equal) | DAX queries | `powerbi/checks.dax`, `docs/reference_numbers.md` |

## Two builds of the same report

- **Desktop (the submission):** `powerbi/desktop/IPL.pbip`. An Import-mode model in TMDL with named Power Query steps and a `DataFolder` parameter. Open it in Power BI Desktop, point `DataFolder` at `data/export/`, refresh, then save as `.pbix`. Rebuild with `.venv/bin/python powerbi/desktop/make_pbip.py`.
- **Web (Microsoft Fabric):** the same pages over a Direct Lake model, built and checked from a Fabric notebook with the scripts in `powerbi/fabric/` (`make web` writes the parquet and Excel inputs).

## Rebuild the data

```
make data        # ingest, build tables, export xlsx, run tests
make web         # parquet + one-workbook copy for the Fabric build
make explore     # notebooks/02_explore.ipynb and docs/reference_numbers.md
```

## Documents

- `docs/insights.md`: the thesis, nine insights and four recommendations
- `docs/decisions.md`: every data decision, one line each
- `docs/data_dictionary.md`: every table, its grain and its links
- `docs/viva_prep.md`: demo script and viva answers
- `docs/abstract.md`: the one-page executive abstract

## Data licence

Cricsheet (cricsheet.org) ball-by-ball data, Open Data Commons Attribution License. Credit Cricsheet when presenting results.
