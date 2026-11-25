"""Builds and executes notebooks/02_explore.ipynb (Part B: find the story).

The notebook re-creates, in pandas, the same semantic rules Power Query applies
(franchise and venue mapping, season year, phases), so its numbers are the reference
values to check every DAX measure against. It also writes docs/reference_numbers.md.

Run:  .venv/bin/python src/make_explore_notebook.py
"""

from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks" / "02_explore.ipynb"

cells: list[tuple[str, str]] = [
("md", """# 02 · Explore: finding the story

**Purpose:** decide what the Power BI report should say, and record **reference numbers** to check every DAX measure against.

Rules mirror Power Query and the DAX measures exactly:
- franchise and venue names come from `data/mappings/`
- **season year = year of the season's first match**
- phases: overs 0–5 Powerplay, 6–14 Middle, 15–19 Death
- **super overs excluded** from all rates
- **first-innings totals** exclude no-result, DLS and reduced-overs matches
- **toss %** excludes no-results; **chasing %** excludes no-results and DLS

Output: `docs/reference_numbers.md`."""),
("code", """import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
T, MAP = ROOT / "data/processed/tables", ROOT / "data/mappings"
read = lambda n: pd.read_parquet(T / f"{n}.parquet")
pd.set_option("display.width", 200); pd.set_option("display.max_columns", 30)

d, m, ti = read("fact_deliveries"), read("dim_match"), read("fact_team_innings")
team = read("dim_team").merge(pd.read_csv(MAP / "map_franchise.csv"), on="team_name")
venue = read("dim_venue").merge(pd.read_csv(MAP / "map_venue.csv"), on="venue_name")
player = read("dim_player").set_index("player_id").player_name
franchise = team.set_index("team_id").franchise

# --- the same semantic steps as Power Query -------------------------------
season_year = m.groupby("season_label").match_date.min().dt.year
m["season"] = m.season_label.map(season_year)
m["venue"] = m.venue_id.map(venue.set_index("venue_id").venue)
m["stage"] = m.stage.fillna("League")
d = d.merge(m[["match_id", "season"]], on="match_id")
d["phase"] = np.select([d.over_no <= 5, d.over_no <= 14], ["Powerplay", "Middle"], "Death")
d = d[~d.is_super_over]                                  # rates never include super overs
ti = ti[~ti.is_super_over].merge(m[["match_id", "season", "venue", "is_no_result", "is_dls", "is_reduced"]], on="match_id")
first_inn = ti[(ti.innings_no == 1) & ~ti.is_no_result & ~ti.is_dls & ~ti.is_reduced]
era = lambda y: np.where(y >= 2023, "C: 2023-26 (Impact Player)", np.where(y >= 2018, "B: 2018-22", "A: 2008-17"))
REF = {}   # reference tables written to docs/reference_numbers.md at the end
print(f"{len(m):,} matches, {m.season.nunique()} seasons ({m.season.min()}-{m.season.max()}), {len(d):,} deliveries (excl. super overs)")"""),

("md", "## 1 · Scoring by season (Overview + Scoring Revolution pages)"),
("code", """g = d.groupby("season")
season = pd.DataFrame({
    "Matches": m.groupby("season").size(),
    "Run Rate": g.runs_total.sum() / g.is_legal.sum() * 6,
    "Boundary %": (g.is_four.sum() + g.is_six.sum()) / g.is_legal.sum() * 100,
    "Dot Ball %": g.is_dot.sum() / g.is_legal.sum() * 100,
    "Sixes per Match": g.is_six.sum() / g.match_id.nunique(),
    "Avg First Innings Total": first_inn.groupby("season").runs.mean(),
    "200+ Innings %": first_inn.groupby("season").runs.apply(lambda s: (s >= 200).mean() * 100),
    "First innings counted": first_inn.groupby("season").size(),
}).round(2)
REF["Season scoring"] = season
season"""),
("code", """phase = (d.groupby(["season", "phase"]).apply(lambda x: x.runs_total.sum() / x.is_legal.sum() * 6)
         .unstack()[["Powerplay", "Middle", "Death"]].round(2))
REF["Run Rate by phase and season"] = phase
phase"""),
("md", """**Reading:** from 2008 to 2022 the run rate drifted from 8.31 to 8.54, almost flat for 15 seasons. Then it **jumped**: 8.99 in 2023, 9.88 by 2026. Boundary % rose from 18% to 22.6%, and sixes per match from 14.4 to 19.3."""),

("md", "## 2 · The Impact Player test: actual vs the pre-2023 trend"),
("code", """avg = first_inn.groupby("season").runs.mean()
pre = avg[avg.index <= 2022]
slope, intercept = np.polyfit(pre.index, pre.values, 1)       # same fit as DAX LINESTX
trend = pd.DataFrame({"Avg First Innings Total": avg, "Pre-2023 Trend Forecast": slope * avg.index + intercept})
trend["Above Trend"] = trend.iloc[:, 0] - trend.iloc[:, 1]
print(f"Pre-2023 trend: +{slope:.2f} runs per season")
REF["Trend line coefficients (full precision, for a DAX fallback)"] = pd.DataFrame({"Value": [f"`{float(slope)!r}`", f"`{float(intercept)!r}`"]}, index=["Slope (runs per season)", "Intercept"])
REF["Impact Player trend test"] = trend.round(1)
trend.round(1).tail(8)"""),
("code", """eras = first_inn.assign(era=era(first_inn.season)).groupby("era").runs.agg(
    **{"Avg First Innings Total": "mean", "200+ Innings %": lambda s: (s >= 200).mean() * 100, "Innings": "size"})
eras["250+ totals (all innings)"] = ti[ti.runs >= 250].assign(era=era(ti[ti.runs >= 250].season)).groupby("era").size()
eras["Run Rate"] = d.assign(era=era(d.season)).groupby("era").apply(lambda x: x.runs_total.sum() / x.is_legal.sum() * 6)
REF["Era comparison"] = eras.fillna(0).round(2)
eras.fillna(0).round(2)"""),
("code", """ph_era = d.assign(era=era(d.season)).groupby(["era", "phase"]).apply(
    lambda x: x.runs_total.sum() / x.is_legal.sum() * 6).unstack()[["Powerplay", "Middle", "Death"]].round(2)
ph_era.loc["Change B to C"] = ph_era.iloc[2] - ph_era.iloc[1]
REF["Run Rate by phase and era"] = ph_era
ph_era"""),
("md", """**Reading:** first-innings totals rose about **0.9 runs a season** until 2022. Since 2023 they sit **12–23 runs above** that trend, and the gap widens every year. Totals of 250 or more: **1** in 15 seasons before 2023, **17** since.

The acceleration is in the **powerplay (+1.5 runs/over) and middle overs (+1.0)**. The death overs moved least (+0.8): the "slog" was already near its ceiling. **This is the complicating insight.**"""),

("md", "## 3 · Who bats differently? Strike rate by batting position"),
("code", """grp = pd.cut(d.batting_position, [0, 2, 4, 7, 11], labels=["Openers (1-2)", "Top order (3-4)", "Middle order (5-7)", "Lower order (8-11)"])
bo = d.assign(grp=grp, era=era(d.season)).groupby(["grp", "era"], observed=True).agg(runs=("runs_batter", "sum"), balls=("is_ball_faced", "sum"))
bo["Strike Rate"] = bo.runs / bo.balls * 100
bo["Share of batter runs %"] = bo.runs / bo.groupby("era").runs.transform("sum") * 100
order = bo[["Strike Rate", "Share of batter runs %"]].unstack("era").round(1)
REF["Batting order by era"] = order
order"""),
("md", """**Reading:** openers' strike rate rose from 134.5 to **155.2** between 2018–22 and 2023–26, the biggest jump of any group. The Impact Player gives an extra batter, so the top order can attack without fear of collapse. The lower order's share of runs barely moves (4.3% → 5.5%): **depth is insurance, not where the runs come from.**"""),

("md", "## 4 · Toss and chasing"),
("code", """decided = m[~m.is_no_result]
chase = m[~m.is_no_result & ~m.is_dls]
toss = pd.DataFrame({
    "Field First %": m.groupby("season").toss_decision.apply(lambda s: (s == "field").mean() * 100),
    "Toss Winner Win %": decided.groupby("season").apply(lambda x: (x.toss_winner_id == x.winner_id).mean() * 100),
    "Chasing Win %": chase.groupby("season").apply(lambda x: (x.winner_id == x.chase_team_id).mean() * 100),
}).round(1)
overall = pd.Series({
    "Field First %": (m.toss_decision == "field").mean() * 100,
    "Toss Winner Win %": (decided.toss_winner_id == decided.winner_id).mean() * 100,
    "Chasing Win %": (chase.winner_id == chase.chase_team_id).mean() * 100}).round(1)
toss.loc["All seasons"] = overall
REF["Toss and chasing by season"] = toss
by_choice = decided.assign(won=decided.toss_winner_id == decided.winner_id).groupby("toss_decision").won.agg(["mean", "size"])
print(by_choice.assign(mean=lambda x: (x["mean"] * 100).round(1)))
toss"""),
("md", """**Reading:** teams have chosen to field **77%** of the time since 2016, up from 35–55% in the early seasons. But winning the toss wins the match only **51.4%** of the time (1,234 decided matches): **essentially a coin flip.** Choosing to chase has paid historically (toss winners who fielded won 54.4%, those who batted 45.4%). But since 2023 chasing wins 52.5% (±5.8), **no longer clearly an edge**."""),

("md", "## 5 · Venues"),
("code", """v = pd.DataFrame({
    "Matches": m.groupby("venue").size(),
    "Avg First Innings Total": first_inn.groupby("venue").runs.mean(),
    "Avg First Innings 2023-26": first_inn[first_inn.season >= 2023].groupby("venue").runs.mean(),
    "Chasing Win %": chase.groupby("venue").apply(lambda x: (x.winner_id == x.chase_team_id).mean() * 100),
}).query("Matches >= 25").sort_values("Avg First Innings Total", ascending=False).round(1)
REF["Venues (25+ matches)"] = v
v"""),
("md", """**Reading:** venue matters. In 2023–26, Eden Gardens, Hyderabad and Wankhede average about 197 batting first, while **Chepauk (172.7)** and Lucknow (175.4) stay low-scoring fortresses. Chasing wins 65.7% at Jaipur, a real edge given ~67 matches. Chepauk's 45.9% is within noise of 50%, so read Chepauk as **low par**, not 'bat first'."""),

("md", "## 6 · Franchises"),
("code", """mm = m.assign(t1=m.team1_id.map(franchise), t2=m.team2_id.map(franchise), w=m.winner_id.map(franchise))
long = pd.concat([mm[["match_id", "season", c, "w", "is_no_result", "stage"]].rename(columns={c: "Franchise"}) for c in ["t1", "t2"]])
long = long[~long.is_no_result].assign(won=lambda x: x.Franchise == x.w)
teams = long.groupby("Franchise").agg(Matches=("won", "size"), Seasons=("season", "nunique"), **{"Win %": ("won", "mean")})
teams["Win %"] *= 100
teams["Titles"] = mm[mm.stage == "Final"].groupby("w").size()
playoff = long[long.stage != "League"].drop_duplicates(["Franchise", "season"]).groupby("Franchise").size()
teams["Playoff seasons"] = playoff
teams = teams.fillna(0).sort_values("Win %", ascending=False).round(1)
REF["Franchises"] = teams
teams"""),
("md", """**Reading:** CSK and MI have 5 titles each. RCB won the last two (2025, 2026). Delhi Capitals and Punjab Kings have played all 19 seasons with **no title**. Gujarat Titans have the best win % (61.0%) in their 5 seasons."""),

("md", "## 7 · Players: who is worth buying?"),
("code", """bat = d.groupby("batter_id").agg(Runs=("runs_batter", "sum"), **{"Balls Faced": ("is_ball_faced", "sum")})
bat["Strike Rate"] = bat.Runs / bat["Balls Faced"] * 100
top_bat = bat.sort_values("Runs", ascending=False).head(10).rename(index=player).round(1)
bowl = d.groupby("bowler_id").agg(Wickets=("is_bowler_wicket", "sum"), Balls=("is_legal", "sum"), Runs=("bowler_runs", "sum"))
bowl["Economy"] = bowl.Runs / bowl.Balls * 6
top_bowl = bowl.sort_values("Wickets", ascending=False).head(10).rename(index=player).round(2)
REF["Top 10 run scorers"] = top_bat; REF["Top 10 wicket takers"] = top_bowl
display(top_bat); top_bowl"""),
("code", """death = d[d.phase == "Death"]
def death_table(df, min_balls):
    t = df.groupby("bowler_id").agg(Balls=("is_legal", "sum"), Runs=("bowler_runs", "sum"), Wickets=("is_bowler_wicket", "sum"))
    t = t[t.Balls >= min_balls]
    t["Economy"] = t.Runs / t.Balls * 6
    return t.sort_values("Economy").rename(index=player).round(2)
league_death = death.bowler_runs.sum() / death.is_legal.sum() * 6
recent = death[death.season >= 2023]
print(f"Death-over economy, all bowlers: {league_death:.2f} (all seasons), "
      f"{recent.bowler_runs.sum() / recent.is_legal.sum() * 6:.2f} (2023-26)")
REF["Death specialists 2023-26 (200+ balls)"] = death_table(recent, 200).head(10)
REF["Death specialists all seasons (600+ balls)"] = death_table(death, 600).head(10)
death_table(recent, 200).head(10)"""),
("md", """**Reading:** since 2023 the average death over costs **10.7 runs**. **Jasprit Bumrah concedes 7.13**, and no other bowler with 200+ death balls is under 9. Over 2 death overs a match, that's roughly 7 runs saved per match. **An elite death bowler is the scarcest asset in the league.**"""),

("md", "## 8 · Impact Player usage and DRS"),
("code", """rp, ap, rv = read("fact_replacements"), read("fact_appearances"), read("fact_reviews")
imp = rp[rp.reason == "impact_player"].merge(m[["match_id", "season"]], on="match_id")
ins = ap[ap.impact_sub_in]
usage = pd.Series({
    "Impact substitutions": len(imp),
    "Per season": round(imp.groupby("season").size().mean(), 1),
    "Made in 2nd innings %": round((imp.innings_no >= 2).mean() * 100, 1),
    "Subs who batted %": round(ins.batted.mean() * 100, 1),
    "Subs who bowled %": round(ins.bowled.mean() * 100, 1),
    "DRS reviews (2018+)": len(rv),
    "DRS overturned %": round(rv.is_upheld.mean() * 100, 1),
    "DRS overturned %, batting side": round(rv[rv.is_batting_review].is_upheld.mean() * 100, 1),
    "DRS overturned %, fielding side": round(rv[~rv.is_batting_review].is_upheld.mean() * 100, 1),
})
REF["Impact Player usage and DRS"] = usage.to_frame("Value")
usage"""),
("md", """**Reading:** teams make about 140 impact substitutions a season, mostly at the change of innings (72% in the 2nd innings): **a batter out, a bowler in, or the reverse.** Batting-side reviews succeed 39% of the time; fielding-side reviews 24%."""),

("md", "## 9 · Write the reference numbers"),
("code", """out = ROOT / "docs" / "reference_numbers.md"
parts = ["# Reference numbers (pandas)", "",
         "Generated by `notebooks/02_explore.ipynb` (`src/make_explore_notebook.py`). Check each DAX measure against these. "
         "A mismatch is a bug in the measure or its filters.", "",
         "Rules: super overs excluded; first-innings totals exclude no-result, DLS and reduced matches; "
         "toss % excludes no-results; chasing % excludes no-results and DLS; season = year of first match.", ""]
for title, df in REF.items():
    parts += [f"## {title}", "", df.to_markdown(), ""]
out.write_text("\\n".join(parts))
print("wrote", out.relative_to(ROOT))"""),
]

nb = nbf.v4.new_notebook()
nb.cells = [nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src) for kind, src in cells]
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(NB.parent)}}).execute()
nbf.write(nb, NB)
print("executed and saved", NB.relative_to(ROOT))
