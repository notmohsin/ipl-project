"""Generate powerbi/fabric/build_model.py: one notebook cell that builds the web model.

Run locally:  .venv/bin/python powerbi/fabric/make_build_script.py
Then paste build_model.py into a Fabric notebook attached to the lakehouse and run it.

The cell (using semantic-link-labs):
  1. creates a Direct Lake semantic model "IPL Model" over the lakehouse tables,
  2. deletes any auto-created relationships and adds the planned ones (PLAN.md C4),
  3. renames measures_home -> _Measures and adds every measure from measures.dax
     (+ measures_optional.dax) with display folder and format string,
  4. sets sort-by columns, marks dim_date, hides ID columns,
  5. runs the headline checks with evaluate_dax.

Source of truth for the measures stays powerbi/measures*.dax; this only transports them.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PBI = HERE.parent
OUT = HERE / "build_model.py"

COUNT = "#,0"
RATE = "0.00"
ONE = "0.0"
PCT = "0.0%"
FORMATS = {
    "Run Rate": RATE, "Economy": RATE, "Run Rate Conceded": RATE, "League Economy": RATE,
    "Run Rate Prev Season": RATE, "Run Rate YoY Change": "+0.00;-0.00;0.00",
    "Sixes per Match": ONE, "Strike Rate": ONE, "Batting Average": ONE, "Bowling Average": ONE,
    "Bowling Strike Rate": ONE, "Avg First Innings Total": ONE, "Pre-2023 Trend Forecast": ONE,
    "Pre-2023 Trend Forecast (fixed)": ONE, "Above Trend": "+0.0;-0.0;0.0",
    "Boundary %": PCT, "Dot Ball %": PCT, "Lower Order Runs %": PCT, "Win %": PCT,
    "200+ Innings %": PCT, "Field First %": PCT, "Toss Winner Win %": PCT, "Chasing Win %": PCT,
    "DRS Overturned %": PCT, "League DRS Overturned %": PCT, "Umpire Colour": None,
    "Era Colour": None, "Best Figures": None,
    "Selected Player": None, "Selected Franchise": None,
    # measures_story.dax
    "First Innings in Band %": PCT, "Chase Win % by Band": PCT, "First Innings Runs per Match": ONE,
    "Six Run Share": PCT, "Runs per Over": ONE, "League Strike Rate": ONE, "League Batting Average": ONE,
    "League Avg First Innings": ONE, "H2H Win %": PCT, "Title Odds": PCT, "Final Odds": PCT,
    "Playoff Odds": PCT, "Expected Wins 2027": ONE, "Rating 2027": "0", "Predicted Champion": None,
    "Champion Title Odds": PCT, "Forecast Colour": None, "Stage Probability": PCT, "Path Title": None,
    "Team A Win Probability": PCT, "Matchup Label": None, "Elo Rating": "0", "Picks Winner %": PCT,
    "Picks Winner CI Low": PCT, "Factor Win %": PCT, "Run Rate Gap": "+0.00;-0.00;0.00", "Season Win %": PCT,
    "Gap Win Correlation": RATE, "Champions With Top Gap": None, "Champion Colour": None, "Picks Winner CI High": PCT,
}

# fact_replacements is not in the web model; the same count comes from fact_appearances (557).
OVERRIDES = {  # (now identical to measures_optional.dax; kept for safety)
    "Impact Subs": 'CALCULATE ( COUNTROWS ( fact_appearances ), fact_appearances[impact_sub_in] = TRUE () )',
}


def parse(path: Path) -> list[dict]:
    measures, folder, cur = [], "Base", None
    for line in path.read_text().splitlines():
        s = line.strip()
        m = re.match(r"//\s*Folder:\s*([^.]+)\.", s)
        if m:
            folder = m.group(1).strip()
        if s.startswith("EVALUATE"):
            break
        m = re.match(r"MEASURE\s+'_Measures'\[(.+?)\]\s*=\s*(.*)$", s)
        if m:
            cur = {"name": m.group(1), "folder": folder, "lines": [m.group(2)]}
            measures.append(cur)
            continue
        if cur is None:
            continue
        if s.startswith("//") or s.startswith("// ---") or not s:
            # comment-only or blank line: ends the expression body (comments above the next
            # measure belong to it); keep nothing
            cur["done"] = True
            continue
        if not cur.get("done"):
            cur["lines"].append(line.rstrip())
    out = []
    for m in measures:
        expr = "\n".join(l for l in m["lines"] if l.strip())
        expr = re.sub(r"\s*//\s*\d+\s*$", "", expr)          # trailing "// 9" reference notes
        expr = OVERRIDES.get(m["name"], expr)
        fmt = FORMATS.get(m["name"], COUNT)
        out.append({"name": m["name"], "folder": m["folder"], "expr": expr.strip(), "fmt": fmt})
    return out


A, I = True, False
RELATIONSHIPS = [
    # fact_deliveries: one active link per dimension; other roles inactive (USERELATIONSHIP)
    ("fact_deliveries", "match_id", "dim_match", "match_id", A),
    ("fact_deliveries", "over_no", "dim_phase", "over_no", A),
    ("fact_deliveries", "batting_team_id", "dim_team", "team_id", A),
    ("fact_deliveries", "bowling_team_id", "dim_team", "team_id", I),
    ("fact_deliveries", "batter_id", "dim_player", "player_id", A),
    ("fact_deliveries", "bowler_id", "dim_player", "player_id", I),
    ("fact_deliveries", "player_out_id", "dim_player", "player_id", I),
    ("fact_deliveries", "non_striker_id", "dim_player", "player_id", I),
    ("fact_deliveries", "wicket_kind", "dim_wicket_kind", "wicket_kind", A),
    ("fact_deliveries", "batting_position", "dim_batting_position", "batting_position", A),
    # dim_match snowflake branch
    ("dim_match", "season_label", "dim_season", "season_label", A),
    ("dim_match", "venue_id", "dim_venue", "venue_id", A),
    ("dim_match", "match_date", "dim_date", "Date", A),
    ("dim_match", "team1_id", "dim_team", "team_id", I),
    ("dim_match", "team2_id", "dim_team", "team_id", I),
    ("dim_match", "toss_winner_id", "dim_team", "team_id", I),
    ("dim_match", "winner_id", "dim_team", "team_id", I),
    ("dim_match", "bat_first_team_id", "dim_team", "team_id", I),
    ("dim_match", "chase_team_id", "dim_team", "team_id", I),
    ("dim_match", "player_of_match_id", "dim_player", "player_id", I),
    # summary facts: each links to the match, plus one active team/player link
    ("fact_team_innings", "match_id", "dim_match", "match_id", A),
    ("fact_team_innings", "batting_team_id", "dim_team", "team_id", A),
    ("fact_team_innings", "bowling_team_id", "dim_team", "team_id", I),
    ("fact_batting_innings", "match_id", "dim_match", "match_id", A),
    ("fact_batting_innings", "batting_team_id", "dim_team", "team_id", A),
    ("fact_batting_innings", "bowling_team_id", "dim_team", "team_id", I),
    ("fact_batting_innings", "batter_id", "dim_player", "player_id", A),
    ("fact_batting_innings", "dismissed_by_bowler_id", "dim_player", "player_id", I),
    ("fact_batting_innings", "batting_position", "dim_batting_position", "batting_position", A),
    ("fact_bowling_innings", "match_id", "dim_match", "match_id", A),
    ("fact_bowling_innings", "bowling_team_id", "dim_team", "team_id", A),
    ("fact_bowling_innings", "batting_team_id", "dim_team", "team_id", I),
    ("fact_bowling_innings", "bowler_id", "dim_player", "player_id", A),
    ("fact_appearances", "match_id", "dim_match", "match_id", A),
    ("fact_appearances", "team_id", "dim_team", "team_id", A),
    ("fact_appearances", "player_id", "dim_player", "player_id", A),
    ("fact_fielding", "match_id", "dim_match", "match_id", A),
    ("fact_fielding", "bowling_team_id", "dim_team", "team_id", A),
    ("fact_fielding", "fielder_id", "dim_player", "player_id", A),
    ("fact_reviews", "match_id", "dim_match", "match_id", A),
    ("fact_reviews", "reviewing_team_id", "dim_team", "team_id", A),
    ("fact_reviews", "batter_id", "dim_player", "player_id", A),
    # model extras (src/model_extras.py): forecast tables hang off pred_2027; dim_score_band and
    # dim_opponent stay disconnected on purpose (read inside measures)
    ("pred_2027_path", "Franchise", "pred_2027", "Franchise", A),
    ("elo_season", "Franchise", "pred_2027", "Franchise", A),
    ("team_season", "season_year", "dim_season", "season_year", A),
]

SORT_BY = [
    ("dim_date", "Month", "Month_No"), ("dim_date", "Weekday", "Weekday_No"),
    ("dim_phase", "Phase", "phase_order"), ("dim_season", "era_group", "era_order"),
    ("dim_batting_position", "position_group", "group_order"),
    ("pred_2027", "Franchise", "Forecast Rank"), ("pred_2027", "Short", "Forecast Rank"),
    ("pred_2027_path", "Stage", "Stage Order"), ("dim_score_band", "Score Band", "Band Order"),
    ("model_scorecard", "Predictor", "Predictor Order"), ("match_factors", "Factor", "Factor Order"),
]
EXTRA_TABLES = ["pred_2027", "pred_2027_path", "dim_opponent", "elo_season", "model_scorecard", "dim_score_band",
                "match_factors", "team_season"]
HIDDEN = {"measure_home", "phase_order", "era_order", "group_order", "Month_No", "Weekday_No",
          "Band Order", "Band Min", "Band Max", "Stage Order", "Predictor Order", "Factor Order"}

TEMPLATE = r'''# ==== Cell A: IPL Model data (generated by powerbi/fabric/make_build_script.py) ====
# Then run cell B: powerbi/fabric/build_model_logic.py
import json
MODEL = "IPL Model"
TABLES = __TABLES__
RELS = json.loads(r"""__RELS__""")
MEASURES = json.loads(r"""__MEASURES__""")
SORT_BY = json.loads(r"""__SORT__""")
HIDDEN = set(json.loads(r"""__HIDDEN__"""))
print(len(TABLES), "tables,", len(RELS), "relationships,", len(MEASURES), "measures")
'''


def all_measures() -> list[dict]:
    return parse(PBI / "measures.dax") + parse(PBI / "measures_optional.dax") + parse(PBI / "measures_story.dax")


def main() -> None:
    measures = all_measures()
    names = [m["name"] for m in measures]
    assert len(names) == len(set(names)), "duplicate measure names"
    tables = sorted(p.stem for p in (PBI.parent / "data/export/web/parquet").glob("*.parquet"))
    code = (TEMPLATE
            .replace("__TABLES__", repr(tables))
            .replace("__RELS__", json.dumps(RELATIONSHIPS))
            .replace("__MEASURES__", json.dumps(measures))
            .replace("__SORT__", json.dumps(SORT_BY))
            .replace("__HIDDEN__", json.dumps(sorted(HIDDEN))))
    OUT.write_text(code)
    print(f"{len(measures)} measures, {len(RELATIONSHIPS)} relationships -> {OUT.relative_to(PBI.parent)}"
          f" ({len(code):,} chars)")
    for m in measures:
        print(f"  [{m['folder']}] {m['name']}  ({m['fmt']})  {m['expr'][:70]!r}")


if __name__ == "__main__":
    main()
