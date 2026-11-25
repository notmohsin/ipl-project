# Insights and Story

The numbers come from `notebooks/02_explore.ipynb`. Full tables are in `docs/reference_numbers.md`. Data: 1,243 IPL matches, 2008–2026.

## Thesis (say it in 10 seconds)

> **For fifteen seasons IPL scoring crept up. Since 2023 it has jumped.** First-innings totals now run about 20 runs above the old trend, and a 200 total went from rare to normal. Teams changed *how they bat*, but not *how they choose at the toss*. The scarcest asset left is a bowler who can still hold the death overs.

**Business question:** *Where should a franchise spend its auction budget and strategy effort in the new high-scoring IPL?*

## Insights

| # | Claim | Key numbers | Sample | Strength | Report page | Measures | Visual |
|---|---|---|---|---|---|---|---|
| 1 | **Scoring was almost flat for 15 seasons, then jumped.** | Run rate 8.31 (2008) → 8.54 (2022) → **9.88 (2026)**. Avg first-innings total 168 (2018–22) → **190 (2023–26)** | 295,557 balls, 1,201 valid first innings | Strong | 1 Overview | Run Rate, Avg First Innings Total | Line by season, trend line |
| 2 | **The jump is beyond the old trend.** The pre-2023 trend predicted +0.9 runs a season; actual totals sit **12.5 (2023) → 22.7 (2026) runs above it**, and the gap widens every year. | 250+ totals: **1** before 2023, **17** since. 200+ first innings: 15% (2018–22) → **52% (2026)** | 281 first innings since 2023 | Strong (a break, not noise) | 3 Impact Player Era | Pre-2023 Trend Forecast, Above Trend, 200+ Innings % | Actual vs dashed forecast line; columns by era |
| 3 | **The new runs come from the powerplay and middle overs, not the death.** | Change 2018–22 → 2023–26: powerplay **+1.52** runs/over, middle **+1.05**, death only **+0.76** | All phases, 4 vs 5 seasons | Strong | 2 Scoring Revolution | Run Rate × dim_phase | Multi-line by phase; small-multiple |
| 4 | **Top-order batters now attack from ball one.** With an extra batter in hand (Impact Player), collapse risk falls. | Openers' strike rate 134.5 → **155.2**; lower order's share of runs only 4.3% → 5.5% | 70k–150k balls per era | Strong | 3 Impact Player Era | Strike Rate × dim_batting_position | Clustered bar by position group and era |
| 5 | **Boundaries up, dots down.** | Boundary % 18.0 → **22.6**; dot % 37.1 → **32.7**; sixes per match 14.4 → **19.3** (2022 → 2026) | Per season | Strong | 2 Scoring Revolution | Boundary %, Dot Ball %, Sixes per Match | Field-parameter metric switcher |
| 6 | **The toss itself gives no edge; the choice after it is what matters.** The toss winner wins only **51.4%**, within ±2.8 points of a coin flip. Choosing to chase has paid historically: toss winners who fielded won 54.4% vs 45.4% for those who batted, and teams field first **77%** of the time since 2016. **But since 2023 the chasing edge is no longer clearly above 50%.** | Chasing wins 54.7% before 2023 → **52.5%** since (±5.8 includes 50%) | 1,234 decided matches | Strong (no toss effect) | 4 Toss & Chasing | Field First %, Toss Winner Win %, Chasing Win % | Columns with a 50% constant line |
| 7 | **Venue changes par by 25 runs.** Since 2023 Eden Gardens, Hyderabad and Wankhede average ~197 batting first; **Chepauk 172.7** and Lucknow 175.4 remain low-scoring. **Jaipur clearly favours the chase (65.7%, about 67 matches, ±11).** Chepauk's 45.9% chase rate is within noise of 50%: read it as *low par*, not *bat first*. | Venues with 25+ matches | 16 venues | Moderate (per-venue samples 25–132) | 5 Venues | Avg First Innings Total, Chasing Win % by venue | Bar + scatter quadrant + heatmap |
| 8 | **An elite death bowler is the scarcest asset.** Since 2023 the death over costs **10.7** runs; **Bumrah concedes 7.13**. No other bowler with 200+ death balls is below 9. At ~2 death overs a match, that is ~7 runs saved per match. | All-time death economy 9.88; Narine 7.25, Malinga 7.86 (600+ balls) | 277 balls (Bumrah, 2023–26) | Moderate (one player, clear gap) | 7 Players | Economy (death), Bowler Wickets | Scatter economy vs strike rate, filtered to death |
| 9 | **Dynasties vs droughts.** CSK and MI have 5 titles each, and RCB won 2025 and 2026. **Delhi Capitals and Punjab Kings: 19 seasons, no title.** Gujarat Titans have the best win % (61.0%). | Win %, titles, playoff seasons | 15 franchises | Strong (descriptive) | 6 Teams | Win %, Titles | Matrix with conditional formatting |

### The complicating insight (say it in the viva)
**The death overs barely changed** (+0.76 runs/over, the smallest increase of any phase). If the Impact Player simply made everyone hit harder, the death overs should have exploded too. Instead, teams moved their aggression **earlier**. That supports the "extra batter removes collapse risk" explanation more than a "better hitters" one.

**A second caution: correlation, not proof.** 2023 also brought other changes (bigger squads of power hitters, flatter pitches, and in 2024 two bouncers per over). The trend test shows **a clear break in 2023**, which is when the Impact Player rule arrived. It cannot prove the rule *caused* all of it.

### Small supporting facts (tooltips, cards, viva)
- **Impact Player usage:** 557 substitutions (~140 a season); 72% made in the second innings. 59% of incoming subs batted and 44% bowled.
- **Toss choice:** toss winners who chose to field won 54.4% (820 matches); those who batted won 45.4% (414).
- **DRS (2018+):** 990 reviews, 29.6% overturned. Batting side 39.2%, fielding side 23.8%.
- **Records:** top 4 IPL totals are all SRH (287, 286, 278, 277), and all came from 2024–25. Highest individual: Gayle 175* (2013).
- **Career leaders:** Kohli 9,336 runs (SR 134.8); Chahal 233 wickets.
- **Two "death" numbers, both correct:** death-over **run rate** since 2023 is 10.85 (all runs; Page 2). Death-over **economy** is 10.70 (Page 7) because byes and leg-byes aren't charged to the bowler.
- **The trend line:** slope and intercept are in `reference_numbers.md` at full precision. If the lab's Power BI lacks `LINESTX`, hard-code them in full; rounding drifts by several runs at year 2026.

## Report storyline (page order)

1. **Overview:** "15 seasons of creep, then a jump" (insight 1)
2. **The Scoring Revolution:** where the runs come from (insights 3, 5)
3. **The Impact Player Era:** the trend test and the batting-order shift (insights 2, 4), plus the complicating insight
4. **Toss & Chasing:** the toss is a coin flip, and the chasing edge has faded (insight 6)
5. **Venues:** where you play changes par (insight 7)
6. **Teams:** dynasties and droughts (insight 9)
7. **Players:** who to buy (insight 8), plus drill-through profiles
8. **Data & Model:** how the numbers were built, and what was excluded

## Business recommendations (for the abstract)
1. **Pay a premium for death-over control:** it is the one skill the scoring boom has not devalued.
2. **Build squads for top-order aggression:** the Impact Player covers depth, so spend on strike rate at 1–4.
3. **Re-test "field first" by venue and season:** it paid historically (54% vs 45%), but since 2023 chasing wins only ~52%, which is no longer clearly an edge.
4. **Plan by venue:** expect ~173 at Chepauk and ~197 at Eden Gardens or Wankhede; chase at Jaipur.

## Limitations
- **No ball-tracking, pitch, weather or auction-price data.** "Auction value" is argued from performance, not from prices.
- **Only four Impact Player seasons,** and other rule and pitch changes happened at the same time.
- **Small samples:** per-venue and per-player numbers can be small. Visuals filter to venues with 25+ matches and bowlers with 200+ balls.
