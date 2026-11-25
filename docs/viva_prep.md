# Viva Preparation

Each answer is a draft: rewrite it in your own words and say it aloud until it takes under 30 seconds. Numbers come from `docs/reference_numbers.md`. Rules come from `docs/decisions.md`.

## The 8-minute demo script

| Min | What to show | What to say |
|---|---|---|
| 0–1 | Overview page | "Is IPL scoring rising steadily, or has something changed, and what should franchises do about it? 1,243 matches, 2008 to 2026, every ball." |
| 1–2 | Data & Model page, then Power Query | "Cricsheet publishes each match as nested JSON. Python flattened it into tables; Power Query did all the naming and cleaning." Open `dim_team` → Applied Steps. |
| 2–4 | Model view | "A star schema around one ball-by-ball fact table. Team and player each play several roles; one link is active, the others are switched on in DAX." Point at a dotted line. |
| 4–5 | 2–3 measures | Run Rate (legal balls), Economy (USERELATIONSHIP, byes not charged), Pre-2023 Trend Forecast. |
| 5–7 | Pages 2 → 7 | One sentence per page; end with the death-bowling insight. |
| 7–8 | Recommendations and limitations | Four recommendations; "a break in the trend, not proof of cause." |

## Context and data

**Why the IPL? What business question does it answer?**
It's a multi-billion-rupee league where franchises spend auction budgets on players. Our question: *the game has changed, so where should a franchise put its money and its strategy?* The answer: death-over bowling, top-order strike rate, and venue-specific plans, not a default "field first".

**Where does the data come from? How reliable is it?**
Cricsheet (cricsheet.org): ball-by-ball records of every IPL match, released under an open attribution licence. We checked it three ways:
- **Published scorecards:** the 2008 opener KKR 222/3 with McCullum 158* off 73; the 2016 and 2019 finals; Gayle's 175*.
- **Internal consistency:** in every non-rain match, the recorded chase target equals the first-innings total + 1.
- **Pipeline tests:** 21 automated tests pass.

**How big is it? What did you exclude?**
1,243 matches, 19 seasons, 295,732 deliveries. Nothing was deleted; exclusions are flags filtered in DAX:
- **Super overs (16 matches):** left out of all rates, but kept for results.
- **No-results (9):** left out of win and toss figures.
- **DLS (23) and reduced-overs (34) matches:** left out of totals, because those scores aren't comparable.

## Semantic model

**Walk us through your model. Why a star schema?**
`fact_deliveries` sits in the middle; dimensions (match, team, player, venue, season, date, phase, batting position, wicket kind) sit around it. Every filter flows one way, from dimension to fact. A star keeps names in one place (a franchise rename is fixed once), keeps the model small, and makes the DAX simple.

**What is the grain of each fact table?**
`fact_deliveries` is one ball bowled. `dim_match` is one match. The optional facts: one batter's innings, one bowler's innings, one team innings, one partnership, one player in one match.

**Why is `dim_match` a dimension and not a fact?**
It describes the match (date, venue, toss, result), and every ball belongs to exactly one match. That makes it the "one" side of the deliveries relationship. Season, venue and date hang off it: a small snowflake branch.

**Why are some relationships dotted (inactive)?**
Team and player each play several roles: batting team and bowling team; batter, bowler and player out. Power BI allows only one active path between two tables. So batter and batting team are active, and the rest are switched on inside a measure with `USERELATIONSHIP`. The `dim_match` → team links (toss winner, winner) are inactive because `dim_team` already reaches the facts directly; a second active path would be ambiguous.

**Why not separate tables for batter and bowler?**
One `dim_player` with role-playing relationships means one list of players, one name per person, and one slicer. Duplicate tables would double the maintenance and confuse slicers. The cost is that each bowling measure needs `USERELATIONSHIP`.

**How did you handle franchise renames? Why not merge Deccan Chargers into Sunrisers Hyderabad?**
Python kept the raw names. Power Query merges them with a hand-written mapping file: 19 names become 15 franchises (e.g. Delhi Daredevils → Delhi Capitals, Kings XI Punjab → Punjab Kings). Deccan Chargers was terminated in 2012; Sunrisers is a different franchise with different owners. Same city, not the same team.

**Why a separate date table? Where is it used?**
It gives match dates calendar attributes (month, weekday) and is marked as the date table, so Power BI treats it as the one calendar. It's used on the Data & Model page: matches by month show the April–May window and the 2020 season played Sep–Nov in the UAE. Season comparisons go through `dim_season` instead, because an IPL season isn't a calendar period. We don't use time-intelligence functions such as SAMEPERIODLASTYEAR.

**Why does the Franchise slicer not appear on the toss page?**
Toss and chasing are properties of matches, not of one team, and the match-to-team links are inactive. A team slicer there would do nothing, or mislead.

## Transformations

**Why use Python at all? What did Python do versus Power Query?**
The source is about 1,200 deeply nested JSON files (match → innings → overs → deliveries → wickets → fielders). Power Query handles that badly at this scale.
- **Python:** unnested the files, gave every player a unique registry ID, computed per-ball flags (legal, four, six, dot, bowler wicket), and built convenience summary tables. 21 tests check them against each other and against real scorecards.
- **Power Query:** all the naming and meaning: franchise names, venue names, season years, phases, labelling league matches. It also rebuilds the team-innings table from deliveries with Group By, and the totals match Python's exactly.

**Show us the Applied Steps for `dim_team`.**
Source (through the `DataFolder` parameter) → set types → merge with `map_franchise` → expand franchise, short code, status → rename for the report.

**Why is the season year taken from the first match date?**
Cricsheet's labels are inconsistent: IPL 2008 is labelled "2007/08" and IPL 2020 is labelled "2020/21". Taking the first or the last part gives the wrong year either way. The year of the first match is always right.

**How do you treat wides and no-balls?**
Neither is a legal ball, so neither counts towards an over: the run-rate and economy denominators. A batter does *face* a no-ball but not a wide, so strike rate counts no-balls. Both are charged to the bowler; byes and leg-byes are not.

## Measures

**Explain the Run Rate measure. Why legal balls?**
Total runs divided by legal balls, times 6. An over is six legal balls, so dividing by all deliveries would make teams that bowl many wides look like they score slower.

**What does `USERELATIONSHIP` do in Economy?**
`dim_player` normally filters the *batter*. For this one calculation, `USERELATIONSHIP` switches the filter to `bowler_id`, so selecting Bumrah gives the balls Bumrah *bowled*.

**What's the difference between a measure and a calculated column? Where did you use each?**
- **Calculated column:** computed once per row when the data refreshes, and stored. Ours: phase, era group, and the `chasing_won` flag in Power Query.
- **Measure:** computed at query time under whatever filters are on the visual. Ours: Run Rate, Win %, Economy.

Rates must be measures: averaging per-row rates gives the wrong answer.

**What is filter context vs row context? Where does `CALCULATE` change context?**
- **Filter context:** the slicers, axes and filters around a visual.
- **Row context:** "the current row" inside an iterator or a calculated column.

In Avg First Innings Total, `AVERAGEX` walks the matches (row context), and the `CALCULATE` inside turns each match row into a filter (context transition). That's how it can sum that match's first-innings runs.

**Why `DIVIDE` instead of `/`?**
It returns blank instead of an error when the denominator is zero, e.g. a bowler with no legal balls in a filter.

**How did you check the measures were correct?**
Every measure was compared with independent pandas numbers (`docs/reference_numbers.md`), using the queries in `powerbi/checks.dax`. Two examples: overall run rate 8.47, and toss-winner win % 51.4.

**How does the trend forecast work?**
`LINESTX` fits a straight line through each season's average first-innings total from 2008 to 2022: +0.88 runs a season. The measure projects that line forward. *Above Trend* is actual minus projected: +12.5 in 2023, +22.7 in 2026.

## Visualization

**Why a line chart here and not a bar chart?**
Lines show change over a continuous axis (seasons). Bars compare categories (venues, franchises), and their axis starts at zero so lengths are honest.

**Why these colours?**
One gold accent marks what matters, and everything else stays quiet. The three series colours (gold, blue, crimson) were tested for colour-blind separation on the cream background. Titles state the finding, so the colour is never the only way to read the chart.

**Why a heatmap matrix for venues by season?**
It's two categories crossed with one number, and the eye picks up patterns in colour intensity faster than in 300 numbers.

## Insights (have the number ready)

| Question | Answer |
|---|---|
| Your single most important insight? | Scoring was flat for 15 seasons, then jumped: first-innings totals now run ~20 runs (22.7 in 2026) above the pre-2023 trend; 200+ went from 15% to 52%. |
| Does winning the toss help? How sure are you? | No. Toss winners win 51.4% of 1,234 matches, ±2.8, which includes 50%. Choosing to chase *used* to pay (54% vs 45%), but since 2023 chasing wins 52.5% ± 5.8: not clearly an edge. |
| Is the Impact Player effect real, or just the trend continuing? | It's a break, not the trend. The old trend predicts ~173 for 2026; actual is ~196. But other changes landed at the same time (flatter pitches, power-hitting squads, a two-bouncer rule in 2024), so we say "coincides with", not "caused". |
| Where did the extra runs come from? | Earlier in the innings: powerplay +1.5 runs/over, middle +1.0, death +0.8. Openers' strike rate rose from 135 to 155. |
| Why is death bowling the scarce asset? | The death over now costs 10.7 runs. Bumrah's costs 7.1, and nobody else with 200+ balls is under 9. That's ~7 runs a match. |
| What would you do with more time or data? | Add auction prices to turn "value" into rupees; add ball-tracking or pitch data to test the flat-pitch explanation; compare with other T20 leagues that have no Impact Player rule, as a control group. |
| Biggest limitation? | Only four Impact Player seasons, with other changes at the same time. Small per-venue and per-player samples, which is why visuals use minimums (25+ matches, 200+ balls). |
