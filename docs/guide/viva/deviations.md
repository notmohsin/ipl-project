# Lab build vs generated report: differences

**Lab build (the report that gets examined):** `powerbi/Final Submission/IPL Final Submission .pbip`, saved from Power BI Desktop on 8 Dec 2026 in TMDL + PBIR format.
**Generated reference:** `powerbi/desktop/IPL.pbip`, from `powerbi/report/make_report.py` and `powerbi/measures*.dax`.
**Comparison script:** `diff_lab.py` (scratchpad). It compares tables, columns, measures (expression, format, folder), Power Query partitions, relationships, pages and visuals (type, fields, position, filters, sort, text).

## Summary
The lab build is the generated report with the differences below. All 25 tables, all 45 relationships (30 active, 15 inactive) and the visuals on pages 1–11 and the three hidden pages are present.

## Real differences (the guide must follow the lab build)

| # | Area | Lab build | Generated | What it means for the guide |
|---|---|---|---|---|
| 1 | Pages | **14 pages: 11 visible + 3 hidden.** No "12 Umpires & DRS" page. | 15 pages (12 visible) | Leave page 12 out of the guide, along with its weak spots. The umpire analysis can stay as an optional "extra analysis I did outside the report" answer. |
| 2 | Measures | **100 measures** (49 core + 13 optional + 38 story). `DRS Overturned`, `League DRS Overturned %` and `Umpire Colour` are absent. `DRS Overturned %` keeps its original formula: `DIVIDE ( CALCULATE ( COUNTROWS ( fact_reviews ), fact_reviews[is_upheld] = TRUE () ), [DRS Reviews] )`. | 103 | Use 100 measures everywhere. The other measure expressions are identical; only comments differ. |
| 3 | Cards | All cards on pages 1, 3 and 4 are the **new Card visual** (`cardVisual`, field in the *Data* well). The Team detail, Player profile, page 7, page 10, page 11 and tooltip cards are the classic card. | classic `card` | Explain both card types if asked. The new card's settings live under Callout values / Label / Cards. |
| 4 | Power Query | An extra step, **`Remove blank rows`** = `Table.SelectRows(#"Set types", each [player_id] <> null)`, on `dim_player`, and the same step (on `batting_innings_id`) on `fact_batting_innings`. | not present | A cleaning step the student added. Be ready to explain why: empty rows coming in from the Excel sheet. Confirm the exact reason with the student. |
| 5 | Model properties | `Summarize by: None` on `match_factors[Factor Order]`, `model_scorecard[Predictor Order]` and `pred_2027_path[Stage Order]`. Date columns use the **Long Date** format. Culture is en-IN. | Sum; yyyy-mm-dd | Small improvements. Mention them only if asked. |
| 6 | Layout | The navigator is taller (373 px on page 1). The subtitle boxes are 40 px tall (generated: 30). The yellow rule is 12 px tall, not 6 px (Desktop's minimum height). Title boxes are 1034 px wide. The page 1 Season slicer sits at y = 446. **Page 3 has no yellow rule.** | — | Cosmetic. |
| 7 | Text | Desktop turned straight apostrophes into curly ones (’). Page 1's question list reads "Q1 How has the game changed? (pages 2–3)" (it was "… pages 2–3" in italic). | — | Cosmetic. All page titles, subtitles, "So what?" texts and visual titles are otherwise **word-for-word identical** to the generated report. |
| 8 | Filters | Some visuals carry empty filter cards (fields added to the filter pane with no condition): the page 3 line chart, the page 4 card and column chart, and the Player profile runs chart. The page 3 line chart **does not have** the generated `season_year ≥ 2008` filter, which changes nothing, since every season is ≥ 2008. | — | Harmless. If the prof opens the Filters pane, these show as "is (All)". |
| 9 | Page 3 line chart | The x-axis is **continuous** (year as a number). The generated version is categorical. | Categorical | Chronological either way. Only the tick labels differ. |
| 9b | Reference lines | **Three scatter Y-axis lines are missing:** page 6 "Chase wins half" (0.5), page 7 "50%" (0.5), and page 8 batters "League avg" (`League Batting Average`). Each scatter's X-axis line is present. | present | A weak spot: the page 6 and page 8 titles say "Lines = …". `League Batting Average` is now an unused measure. |
| 10 | Interactions | `visualInteractions` are the same as generated: only the page 10 slicers are set to *None*. **None of the optional quick fixes were applied.** | — | Every known issue on pages 1–11 is still present (see below). |

## Known issues still present in the lab build
These are all from `private/viva_guide_prompt.md`, "Known issues". Each one needs a weak-spot entry.
- **Page 2:** the subtitle says "comparable first innings only", but the heatmap uses all innings. "Hover a season": the tooltip page isn't attached to the heatmap. Over 20 is hidden behind a sideways scroll.
- **Page 3:** clicking a treemap franchise filters the line chart, and the LINESTX trend collapses.
- **Page 4:** the sixes/fours axis starts at 50%. Each factor excludes ties (the boundary-% factor covers 1,149 of the 1,201 matches).
- **Page 8:** everything is filtered to 2023 or later, so a Season slicer set to 2022 or earlier blanks the page. The subtitle says "unless the slicer says otherwise". Kuldeep Yadav's 20.00 cell. The decomposition tree opens collapsed.
- **Page 10:** clicking a "Title odds" bar blanks the gauge and the playoffs card, and the funnel shows RCB's numbers under a CSK heading.
- **Page 11:** "two disconnected tables" (there are four).
- **Fixed numbers in titles and labels;** long titles that wrap; raw column names as headers.
- **Page 7** (team_season not linked to dim_team) and **page 1** (Factor Win % ignores the Season slicer): verify before writing.

The page 12 issues **do not apply** (the page isn't in the build).

## Counts to use in the guide and the abstract
25 tables (24 loaded + the DAX `dim_date`), 45 relationships (30 active, 15 inactive), **100 measures** in 15 folders, **14 pages (11 visible, 3 hidden)**.

**Unused in the lab build:**
- **36 measures** (the list is in `private/viva_guide_prompt.md`);
- **5 tables on no page:** `fact_team_innings`, `fact_batting_innings`, `fact_bowling_innings`, `fact_fielding` and `fact_reviews`, carrying 19 relationships;
- **11 of the 15 inactive relationships**, which no used measure switches on.

## Not in the lab folder
The `.pbix` itself (the submission file) wasn't in the shared folder. Keep it safe; it is what goes in the .zip.
