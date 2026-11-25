"""Validation of the pipeline output. Run with:  pytest -q

If any of these fail, the numbers in Power BI cannot be trusted.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "data" / "processed" / "tables"
MAPPINGS = ROOT / "data" / "mappings"
RAW = ROOT / "data" / "raw"


@pytest.fixture(scope="module")
def t() -> dict[str, pd.DataFrame]:
    return {p.stem: pd.read_parquet(p) for p in TABLES.glob("*.parquet")}


def innings_line(t, match_id):
    ti = t["fact_team_innings"]
    team = t["dim_team"].set_index("team_id").team_name
    return [(team[r.batting_team_id], r.runs, r.wickets)
            for r in ti[ti.match_id == match_id].sort_values("innings_no").itertuples()]


# ---------------------------------------------------------------- completeness
def test_one_match_per_json_file(t):
    assert len(t["dim_match"]) == len(list(RAW.glob("*.json")))


def test_player_display_names_unique(t):
    """Visuals and drill-through group by name, so two people must never share one."""
    assert t["dim_player"].player_name.is_unique


@pytest.mark.parametrize("table,key", [
    ("dim_match", "match_id"), ("dim_team", "team_id"), ("dim_venue", "venue_id"),
    ("dim_player", "player_id"), ("fact_deliveries", "delivery_id"), ("fact_wickets", "wicket_id"),
])
def test_keys_unique(t, table, key):
    assert t[table][key].is_unique


def test_matches_per_season_plausible(t):
    counts = t["dim_match"].groupby("season_label").size()
    assert counts.between(56, 76).all(), counts[~counts.between(56, 76)]


# ---------------------------------------------------------------- referential integrity
def test_delivery_foreign_keys_not_null(t):
    d = t["fact_deliveries"]
    for col in ["match_id", "batting_team_id", "bowling_team_id", "batter_id", "bowler_id",
                "non_striker_id", "batting_position"]:
        assert d[col].notna().all(), col


def test_every_player_reference_exists(t):
    players = set(t["dim_player"].player_id)
    refs = [("fact_deliveries", "batter_id"), ("fact_deliveries", "bowler_id"),
            ("fact_deliveries", "non_striker_id"), ("fact_fielding", "fielder_id"),
            ("fact_appearances", "player_id"), ("dim_match", "player_of_match_id")]
    for table, col in refs:
        missing = set(t[table][col].dropna()) - players
        assert not missing, (table, col, list(missing)[:5])


def test_every_match_reference_exists(t):
    matches = set(t["dim_match"].match_id)
    for name, df in t.items():
        if name.startswith("fact_") and "match_id" in df:
            assert set(df.match_id) <= matches, name


def test_mappings_cover_all_raw_names(t):
    assert set(t["dim_team"].team_name) <= set(pd.read_csv(MAPPINGS / "map_franchise.csv").team_name)
    assert set(t["dim_venue"].venue_name) <= set(pd.read_csv(MAPPINGS / "map_venue.csv").venue_name)
    kinds = set(pd.read_csv(MAPPINGS / "dim_wicket_kind.csv").wicket_kind)
    assert set(t["fact_wickets"].wicket_kind) <= kinds


# ---------------------------------------------------------------- cricket logic
def test_innings_limits(t):
    ti = t["fact_team_innings"].merge(t["dim_match"][["match_id", "has_miscounted_overs"]], on="match_id")
    normal = ti[~ti.is_super_over & ~ti.has_miscounted_overs]
    assert (normal.legal_balls <= 120).all()
    assert (ti.wickets <= 10).all()


def test_target_equals_first_innings_plus_one(t):
    """Cricsheet records the chase target separately: an independent check on our run totals."""
    m = t["dim_match"]
    ok = m[~m.is_dls & ~m.is_reduced & m.target_runs.notna()]
    first = t["fact_team_innings"].query("innings_no == 1").set_index("match_id").runs
    assert (ok.set_index("match_id").target_runs == first.reindex(ok.match_id) + 1).all()


def test_summary_tables_reconcile_with_deliveries(t):
    d = t["fact_deliveries"]
    assert t["fact_team_innings"].runs.sum() == d.runs_total.sum()
    assert t["fact_batting_innings"].runs.sum() == d.runs_batter.sum()
    assert t["fact_bowling_innings"].runs_conceded.sum() == d.bowler_runs.sum()
    assert t["fact_bowling_innings"].wickets.sum() == d.is_bowler_wicket.sum()
    assert t["fact_partnerships"].runs.sum() == d.runs_total.sum()
    assert t["fact_overs"].runs.sum() == d.runs_total.sum()


def test_rule_flags(t):
    d = t["fact_deliveries"]
    assert not (d.is_wide & d.is_legal).any()
    assert not (d.is_noball & d.is_legal).any()
    assert (d.is_ball_faced == ~d.is_wide).all()            # no-balls are faced, wides are not
    assert (d.runs_total == d.runs_batter + d.runs_extras).all()
    assert not d.loc[d.wicket_kind == "run out", "is_bowler_wicket"].any()


# ---------------------------------------------------------------- famous scorecards
def test_2008_opener(t):
    assert innings_line(t, 335982) == [("Kolkata Knight Riders", 222, 3),
                                       ("Royal Challengers Bangalore", 82, 10)]
    b = t["fact_batting_innings"].merge(t["dim_player"], left_on="batter_id", right_on="player_id")
    mccullum = b[(b.match_id == 335982) & (b.player_name == "BB McCullum")].iloc[0]
    assert (mccullum.runs, mccullum.balls_faced, mccullum.is_out) == (158, 73, False)


def test_2016_final(t):
    assert innings_line(t, 981019) == [("Sunrisers Hyderabad", 208, 7),
                                       ("Royal Challengers Bangalore", 200, 7)]


def test_2019_final(t):
    assert innings_line(t, 1181768) == [("Mumbai Indians", 149, 8), ("Chennai Super Kings", 148, 7)]


def test_gayle_175(t):
    b = t["fact_batting_innings"].merge(t["dim_player"], left_on="batter_id", right_on="player_id")
    gayle = b[(b.player_name == "CH Gayle")].sort_values("runs").iloc[-1]
    assert (gayle.runs, gayle.balls_faced, gayle.sixes) == (175, 66, 17)


def test_python_wicket_rules_match_lookup_file(t):
    """The wicket rules in build_tables.py and dim_wicket_kind.csv must agree."""
    lookup = pd.read_csv(MAPPINGS / "dim_wicket_kind.csv").set_index("wicket_kind")
    w = t["fact_wickets"].drop_duplicates("wicket_kind").set_index("wicket_kind")
    assert (w.is_bowler_wicket == lookup.credited_to_bowler.reindex(w.index)).all()
    assert (w.is_dismissal == lookup.is_dismissal.reindex(w.index)).all()
