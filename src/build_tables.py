"""Step 2 of the pipeline: raw flat tables -> model-ready tables.

What this script does (structural work only):
  * gives every team, venue and match a stable integer ID, and every person their
    Cricsheet registry ID (so two players with similar names never collide)
  * computes per-ball flags (legal ball, ball faced, four, six, dot, dismissal ...)
  * derives batting position and the summary tables (innings, overs, partnerships)

What it deliberately does NOT do (that is Power Query's job, so it is visible there):
  * merge renamed franchises (Delhi Daredevils -> Delhi Capitals, ...)
  * merge venue spellings, or turn season labels into years
  * assign overs to phases (powerplay / middle / death)

Output: data/processed/tables/<table>.parquet
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "processed" / "raw"
OUT = ROOT / "data" / "processed" / "tables"

# Wicket kinds that are not credited to the bowler / are not dismissals.
NOT_BOWLER_WICKETS = {"run out", "retired hurt", "retired out", "obstructing the field",
                      "retired not out", "timed out", "handled the ball"}
NOT_DISMISSALS = {"retired hurt", "retired not out"}

KEY = ["match_id", "innings_no", "over_no", "ball_seq"]


def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(RAW / f"{name}.parquet")


def overs_text(legal_balls: pd.Series) -> pd.Series:
    """120 legal balls -> '20.0', 23 -> '3.5' (cricket overs notation)."""
    return (legal_balls // 6).astype(int).astype(str) + "." + (legal_balls % 6).astype(int).astype(str)


def main() -> None:
    matches, innings, dl = load("matches"), load("innings"), load("deliveries")
    wk, fielders, registry = load("wickets"), load("fielders"), load("registry")
    appearances, officials = load("appearances"), load("officials")
    replacements, reviews = load("replacements"), load("reviews")
    tables: dict[str, pd.DataFrame] = {}

    # ------------------------------------------------------------------ IDs
    # Person names -> registry IDs, resolved per match (the registry is per file).
    reg = registry.drop_duplicates(["match_id", "name"]).set_index(["match_id", "name"])["person_id"]

    def pid(df: pd.DataFrame, name_col: str) -> pd.Series:
        idx = pd.MultiIndex.from_arrays([df["match_id"], df[name_col]])
        return pd.Series(reg.reindex(idx).to_numpy(), index=df.index)

    team_names = sorted(set(matches.team1) | set(matches.team2))
    team_id = {name: i for i, name in enumerate(team_names, start=1)}
    venue_names = sorted(matches.venue.unique())
    venue_id = {name: i for i, name in enumerate(venue_names, start=1)}

    # ------------------------------------------------------------- dim_team
    tables["dim_team"] = pd.DataFrame({"team_id": list(team_id.values()), "team_name": team_names})

    # ------------------------------------------------------------ dim_venue
    city = (matches.dropna(subset=["city"]).groupby("venue")["city"]
            .agg(lambda s: s.value_counts().index[0]))
    tables["dim_venue"] = pd.DataFrame({
        "venue_id": list(venue_id.values()),
        "venue_name": venue_names,
        "city_name": [city.get(v) for v in venue_names],
    })

    # ----------------------------------------------------- fact_deliveries
    inn = innings.set_index(["match_id", "innings_no"])
    dl = dl.sort_values(KEY).reset_index(drop=True)
    dl.insert(0, "delivery_id", np.arange(1, len(dl) + 1))
    dl["is_super_over"] = inn["is_super_over"].reindex(
        pd.MultiIndex.from_frame(dl[["match_id", "innings_no"]])).to_numpy()

    m_teams = matches.set_index("match_id")[["team1", "team2"]]
    bat_team = inn["team"].reindex(pd.MultiIndex.from_frame(dl[["match_id", "innings_no"]])).to_numpy()
    t1 = m_teams["team1"].reindex(dl.match_id).to_numpy()
    t2 = m_teams["team2"].reindex(dl.match_id).to_numpy()
    bowl_team = np.where(bat_team == t1, t2, t1)
    dl["batting_team_id"] = pd.Series(bat_team).map(team_id)
    dl["bowling_team_id"] = pd.Series(bowl_team).map(team_id)

    dl["batter_id"] = pid(dl, "batter")
    dl["bowler_id"] = pid(dl, "bowler")
    dl["non_striker_id"] = pid(dl, "non_striker")

    # Batting position = order in which a batter first appears (striker or non-striker).
    appear = pd.concat([
        dl[["match_id", "innings_no", "delivery_id", "batter_id"]].assign(order=0),
        dl[["match_id", "innings_no", "delivery_id", "non_striker_id"]]
          .rename(columns={"non_striker_id": "batter_id"}).assign(order=1),
    ]).sort_values(["match_id", "innings_no", "delivery_id", "order"])
    first = appear.drop_duplicates(["match_id", "innings_no", "batter_id"]).copy()
    first["batting_position"] = first.groupby(["match_id", "innings_no"]).cumcount() + 1
    pos = first.set_index(["match_id", "innings_no", "batter_id"])["batting_position"]
    dl["batting_position"] = pos.reindex(
        pd.MultiIndex.from_frame(dl[["match_id", "innings_no", "batter_id"]])).to_numpy()

    # Wicket on this delivery (Cricsheet allows a list; IPL data has at most one).
    w1 = wk[wk.wicket_seq == 1].set_index(KEY)
    widx = pd.MultiIndex.from_frame(dl[KEY])
    dl["wicket_kind"] = w1["kind"].reindex(widx).to_numpy()
    dl["player_out_id"] = pid(
        dl.assign(player_out=w1["player_out"].reindex(widx).to_numpy()), "player_out")
    dl["wicket_count"] = wk.groupby(KEY).size().reindex(widx).fillna(0).astype(int).to_numpy()

    dl["bowler_runs"] = dl.runs_total - dl.extras_byes - dl.extras_legbyes - dl.extras_penalty
    dl["is_wide"] = dl.extras_wides > 0
    dl["is_noball"] = dl.extras_noballs > 0
    dl["is_legal"] = ~dl.is_wide & ~dl.is_noball
    dl["is_ball_faced"] = ~dl.is_wide
    dl["is_four"] = (dl.runs_batter == 4) & ~dl.non_boundary
    dl["is_six"] = (dl.runs_batter == 6) & ~dl.non_boundary
    dl["is_dot"] = dl.is_legal & (dl.runs_total == 0)
    dl["is_wicket"] = dl.wicket_count > 0
    dl["is_dismissal"] = dl.is_wicket & ~dl.wicket_kind.isin(NOT_DISMISSALS)
    dl["is_bowler_wicket"] = dl.is_wicket & ~dl.wicket_kind.isin(NOT_BOWLER_WICKETS)
    dl["has_review"] = pd.Series(widx.isin(pd.MultiIndex.from_frame(reviews[KEY])))

    fact_deliveries = dl[[
        "delivery_id", "match_id", "innings_no", "is_super_over", "over_no", "ball_seq",
        "batting_team_id", "bowling_team_id", "batter_id", "non_striker_id", "bowler_id",
        "batting_position", "runs_batter", "runs_extras", "runs_total", "bowler_runs",
        "extras_wides", "extras_noballs", "extras_byes", "extras_legbyes", "extras_penalty",
        "is_legal", "is_ball_faced", "is_wide", "is_noball", "is_four", "is_six", "is_dot",
        "is_wicket", "wicket_kind", "player_out_id", "is_dismissal", "is_bowler_wicket",
        "has_review",
    ]]
    tables["fact_deliveries"] = fact_deliveries
    d = fact_deliveries  # short alias for the summaries below
    dkey = dl.set_index(KEY)["delivery_id"]

    # ------------------------------------------------------------ dim_match
    m = matches.copy()
    first_inn = innings[(innings.innings_no == 1)].set_index("match_id")["team"]
    second = innings[(innings.innings_no == 2)].set_index("match_id")
    m["bat_first_team"] = m.match_id.map(first_inn)
    m["chase_team"] = np.where(m.bat_first_team == m.team1, m.team2,
                               np.where(m.bat_first_team.isna(), None, m.team1))
    m["target_runs"] = m.match_id.map(second["target_runs"])
    m["target_overs"] = m.match_id.map(second["target_overs"])
    m["winner"] = m.outcome_winner.fillna(m.outcome_eliminator)
    m["result_type"] = np.select(
        [m.outcome_result == "no result", m.outcome_result == "tie", m.win_by_runs.notna()],
        ["no result", "tie", "runs"], default="wickets")
    m["is_no_result"] = m.outcome_result.eq("no result")
    m["is_tie"] = m.outcome_result.eq("tie")
    m["is_dls"] = m.method.notna()
    m["is_reduced"] = m.target_overs.notna() & (m.target_overs < m.overs_scheduled)
    m["has_super_over"] = m.match_id.isin(innings.loc[innings.is_super_over, "match_id"])
    m["has_miscounted_overs"] = m.match_id.isin(innings.loc[innings.has_miscounted_overs, "match_id"])
    for col in ["team1", "team2", "toss_winner", "bat_first_team", "chase_team", "winner"]:
        m[f"{col}_id"] = m[col].map(team_id).astype("Int64")
    m["venue_id"] = m.venue.map(venue_id)
    m["player_of_match_id"] = pid(m, "player_of_match")
    m["match_date"] = pd.to_datetime(m.match_date)
    tables["dim_match"] = m[[
        "match_id", "match_date", "season_label", "match_number", "stage", "venue_id",
        "team1_id", "team2_id", "toss_winner_id", "toss_decision", "bat_first_team_id",
        "chase_team_id", "winner_id", "result_type", "win_by_runs", "win_by_wickets", "method",
        "overs_scheduled", "target_runs", "target_overs", "player_of_match_id",
        "is_no_result", "is_tie", "is_dls", "is_reduced", "has_super_over", "has_miscounted_overs",
    ]].sort_values("match_date").reset_index(drop=True)
    winner_of = m.set_index("match_id")["winner_id"]

    # ----------------------------------------------------------- dim_player
    people = pd.concat([
        d[["match_id", "batter_id"]].rename(columns={"batter_id": "player_id"}),
        d[["match_id", "bowler_id"]].rename(columns={"bowler_id": "player_id"}),
        d[["match_id", "non_striker_id"]].rename(columns={"non_striker_id": "player_id"}),
    ])
    app = appearances.assign(player_id=pid(appearances, "player"))
    # Substitute fielders and replacement players are not always in the squad lists.
    extra = [fielders.assign(player_id=pid(fielders, "fielder")),
             replacements.assign(player_id=pid(replacements, "player_in")),
             replacements.assign(player_id=pid(replacements, "player_out")),
             matches.assign(player_id=pid(matches, "player_of_match"))]
    people = pd.concat([people, app[["match_id", "player_id"]]]
                       + [e[["match_id", "player_id"]] for e in extra]).dropna().drop_duplicates()
    names = registry.rename(columns={"person_id": "player_id", "name": "player_name"})
    names = names.merge(matches[["match_id", "match_date"]], on="match_id")
    names = names[names.player_id.isin(people.player_id)]
    # If a player's name is spelled two ways across files, keep the most recent spelling.
    latest = names.sort_values("match_date").drop_duplicates("player_id", keep="last")
    stats = people.merge(matches[["match_id", "match_date"]], on="match_id").groupby("player_id")
    tables["dim_player"] = (latest[["player_id", "player_name"]]
                            .merge(stats.match_id.nunique().rename("matches_in_squad"), on="player_id")
                            .merge(stats.match_date.min().rename("first_match_date"), on="player_id")
                            .merge(stats.match_date.max().rename("last_match_date"), on="player_id")
                            .sort_values("player_name").reset_index(drop=True))
    for c in ["first_match_date", "last_match_date"]:
        tables["dim_player"][c] = pd.to_datetime(tables["dim_player"][c])
    # Two different people can share a display name (different registry IDs). Keep the
    # earlier debutant's name and suffix later ones " (2)", " (3)" (Cricsheet's own convention),
    # so name-based visuals and drill-through never merge two players.
    dp = tables["dim_player"].sort_values(["player_name", "first_match_date"])
    n = dp.groupby("player_name").cumcount()
    dp.loc[n > 0, "player_name"] = dp.loc[n > 0, "player_name"] + " (" + (n[n > 0] + 1).astype(str) + ")"
    tables["dim_player"] = dp.sort_values("player_name").reset_index(drop=True)

    # ---------------------------------------------------------- fact_wickets
    w = wk.copy()
    w["delivery_id"] = dkey.reindex(pd.MultiIndex.from_frame(w[KEY])).to_numpy()
    w = w.merge(d[["delivery_id", "is_super_over", "batting_team_id", "bowling_team_id",
                   "bowler_id"]], on="delivery_id")
    w["player_out_id"] = pid(w, "player_out")
    w = w.sort_values(["delivery_id", "wicket_seq"]).reset_index(drop=True)
    w.insert(0, "wicket_id", np.arange(1, len(w) + 1))
    w["is_dismissal"] = ~w.kind.isin(NOT_DISMISSALS)
    w["is_bowler_wicket"] = ~w.kind.isin(NOT_BOWLER_WICKETS)
    # Fall of wicket: team score and dismissal number at the moment of the wicket.
    cum = d.assign(cum_runs=d.groupby(["match_id", "innings_no"]).runs_total.cumsum())
    w["team_score_at_fall"] = w.delivery_id.map(cum.set_index("delivery_id")["cum_runs"])
    w["team_wicket_no"] = (w[w.is_dismissal].groupby(["match_id", "innings_no"]).cumcount() + 1
                           ).reindex(w.index).astype("Int64")
    w["batting_position_out"] = pos.reindex(pd.MultiIndex.from_frame(
        w[["match_id", "innings_no", "player_out_id"]])).to_numpy()
    tables["fact_wickets"] = w.rename(columns={"kind": "wicket_kind"})[[
        "wicket_id", "delivery_id", "match_id", "innings_no", "is_super_over", "over_no", "ball_seq",
        "batting_team_id", "bowling_team_id", "bowler_id", "player_out_id", "batting_position_out",
        "wicket_kind", "is_dismissal", "is_bowler_wicket", "fielder_count",
        "team_wicket_no", "team_score_at_fall",
    ]]

    # ---------------------------------------------------------- fact_fielding
    f = fielders.merge(w[KEY + ["wicket_seq", "wicket_id", "kind", "bowling_team_id", "is_super_over"]],
                       on=KEY + ["wicket_seq"])
    f["fielder_id"] = pid(f, "fielder")
    f["is_bowler_as_fielder"] = False
    # "caught and bowled" has no fielder in the source: the bowler took the catch.
    cab = w[w.kind == "caught and bowled"].assign(fielder_id=lambda x: x.bowler_id,
                                                  is_substitute=False, is_bowler_as_fielder=True)
    f = pd.concat([f, cab], ignore_index=True).sort_values("wicket_id").reset_index(drop=True)
    f.insert(0, "fielding_id", np.arange(1, len(f) + 1))
    tables["fact_fielding"] = f.rename(columns={"kind": "wicket_kind"})[[
        "fielding_id", "wicket_id", "match_id", "innings_no", "is_super_over", "bowling_team_id",
        "fielder_id", "is_substitute", "is_bowler_as_fielder", "wicket_kind",
    ]]

    # ---------------------------------------------------- fact_batting_innings
    g = ["match_id", "innings_no"]
    faced = d.groupby(g + ["batter_id"]).agg(
        runs=("runs_batter", "sum"), balls_faced=("is_ball_faced", "sum"),
        fours=("is_four", "sum"), sixes=("is_six", "sum"),
        dots_faced=("runs_batter", lambda s: 0)).reset_index()
    dots = d[d.is_ball_faced & (d.runs_batter == 0)].groupby(g + ["batter_id"]).size()
    faced["dots_faced"] = dots.reindex(pd.MultiIndex.from_frame(faced[g + ["batter_id"]])).fillna(0).astype(int).to_numpy()
    bat = first[g + ["batter_id", "batting_position"]].merge(faced, how="left", on=g + ["batter_id"])
    for c in ["runs", "balls_faced", "fours", "sixes", "dots_faced"]:
        bat[c] = bat[c].fillna(0).astype(int)
    outs = w[w.is_dismissal].drop_duplicates(g + ["player_out_id"])  # first dismissal only
    outs = outs.set_index(g + ["player_out_id"])
    bidx = pd.MultiIndex.from_frame(bat[g + ["batter_id"]])
    bat["is_out"] = bidx.isin(outs.index)
    bat["dismissal_kind"] = outs["kind"].reindex(bidx).to_numpy()
    bat["dismissed_by_bowler_id"] = np.where(
        outs["is_bowler_wicket"].reindex(bidx).fillna(False).to_numpy(dtype=bool),
        outs["bowler_id"].reindex(bidx).to_numpy(), None)
    retired = w[w.kind == "retired hurt"].set_index(g + ["player_out_id"]).index
    bat["retired_hurt"] = bidx.isin(retired)
    bat = bat.merge(d.drop_duplicates(g)[g + ["is_super_over", "batting_team_id", "bowling_team_id"]], on=g)
    bat["is_fifty"] = bat.runs.between(50, 99)
    bat["is_hundred"] = bat.runs >= 100
    bat["is_duck"] = (bat.runs == 0) & bat.is_out
    bat["won_match"] = bat.match_id.map(winner_of).astype("Int64").eq(bat.batting_team_id).fillna(False)
    bat = bat.sort_values(g + ["batting_position"]).reset_index(drop=True)
    bat.insert(0, "batting_innings_id", np.arange(1, len(bat) + 1))
    tables["fact_batting_innings"] = bat[[
        "batting_innings_id", "match_id", "innings_no", "is_super_over", "batting_team_id",
        "bowling_team_id", "batter_id", "batting_position", "runs", "balls_faced", "fours", "sixes",
        "dots_faced", "is_out", "dismissal_kind", "dismissed_by_bowler_id", "retired_hurt",
        "is_fifty", "is_hundred", "is_duck", "won_match",
    ]]

    # ------------------------------------------------------------ fact_overs
    ov = d.groupby(g + ["over_no"]).agg(
        is_super_over=("is_super_over", "first"), batting_team_id=("batting_team_id", "first"),
        bowling_team_id=("bowling_team_id", "first"), bowler_id=("bowler_id", "first"),
        bowler_count=("bowler_id", "nunique"), runs=("runs_total", "sum"),
        bowler_runs=("bowler_runs", "sum"), extras=("runs_extras", "sum"),
        legal_balls=("is_legal", "sum"), deliveries=("delivery_id", "count"),
        wickets=("is_dismissal", "sum"), fours=("is_four", "sum"), sixes=("is_six", "sum"),
        dots=("is_dot", "sum")).reset_index()
    ov["is_maiden"] = (ov.bowler_count == 1) & (ov.legal_balls >= 6) & (ov.bowler_runs == 0)
    ov["cumulative_runs"] = ov.groupby(g).runs.cumsum()
    ov["cumulative_wickets"] = ov.groupby(g).wickets.cumsum()
    ov.insert(0, "over_id", np.arange(1, len(ov) + 1))
    tables["fact_overs"] = ov

    # --------------------------------------------------- fact_bowling_innings
    bw = d.groupby(g + ["bowler_id"]).agg(
        is_super_over=("is_super_over", "first"), bowling_team_id=("bowling_team_id", "first"),
        batting_team_id=("batting_team_id", "first"), first_delivery=("delivery_id", "min"),
        legal_balls=("is_legal", "sum"), runs_conceded=("bowler_runs", "sum"),
        wickets=("is_bowler_wicket", "sum"), dots=("is_dot", "sum"),
        fours_conceded=("is_four", "sum"), sixes_conceded=("is_six", "sum"),
        wides=("is_wide", "sum"), noballs=("is_noball", "sum")).reset_index()
    maidens = ov[ov.is_maiden].groupby(g + ["bowler_id"]).size()
    bw["maidens"] = maidens.reindex(pd.MultiIndex.from_frame(bw[g + ["bowler_id"]])).fillna(0).astype(int).to_numpy()
    bw = bw.sort_values(g + ["first_delivery"])
    bw["bowling_order"] = bw.groupby(g).cumcount() + 1
    bw["overs"] = overs_text(bw.legal_balls)
    bw["figures"] = bw.wickets.astype(str) + "/" + bw.runs_conceded.astype(str)
    bw["won_match"] = bw.match_id.map(winner_of).astype("Int64").eq(bw.bowling_team_id).fillna(False)
    bw = bw.reset_index(drop=True)
    bw.insert(0, "bowling_innings_id", np.arange(1, len(bw) + 1))
    tables["fact_bowling_innings"] = bw[[
        "bowling_innings_id", "match_id", "innings_no", "is_super_over", "bowling_team_id",
        "batting_team_id", "bowler_id", "bowling_order", "overs", "legal_balls", "maidens",
        "runs_conceded", "wickets", "figures", "dots", "fours_conceded", "sixes_conceded",
        "wides", "noballs", "won_match",
    ]]

    # ------------------------------------------------------ fact_team_innings
    ti = d.groupby(g).agg(
        is_super_over=("is_super_over", "first"), batting_team_id=("batting_team_id", "first"),
        bowling_team_id=("bowling_team_id", "first"), runs=("runs_total", "sum"),
        wickets=("is_dismissal", "sum"), legal_balls=("is_legal", "sum"),
        extras=("runs_extras", "sum"), wides=("extras_wides", "sum"), noballs=("extras_noballs", "sum"),
        byes=("extras_byes", "sum"), legbyes=("extras_legbyes", "sum"), penalty=("extras_penalty", "sum"),
        fours=("is_four", "sum"), sixes=("is_six", "sum"), dots=("is_dot", "sum")).reset_index()
    # Powerplay runs use the powerplay overs recorded in the source file itself.
    pp = innings.set_index(g)[["powerplay_from", "powerplay_to", "target_runs", "target_overs"]]
    dpp = d.join(pp, on=g)
    in_pp = dpp.over_no.between(np.floor(dpp.powerplay_from), np.floor(dpp.powerplay_to))
    pp_sum = dpp[in_pp].groupby(g).agg(powerplay_runs=("runs_total", "sum"),
                                       powerplay_wickets=("is_dismissal", "sum"))
    ti = ti.join(pp_sum, on=g).join(pp[["target_runs", "target_overs"]], on=g)
    ti[["powerplay_runs", "powerplay_wickets"]] = ti[["powerplay_runs", "powerplay_wickets"]].fillna(0).astype(int)
    ti["overs"] = overs_text(ti.legal_balls)
    ti["is_all_out"] = ti.wickets >= 10
    ti["is_chasing"] = ti.innings_no == 2
    mm = tables["dim_match"].set_index("match_id")
    winner = ti.match_id.map(mm["winner_id"]).astype("Int64")
    ti["won_match"] = winner.eq(ti.batting_team_id).fillna(False)
    ti["team_result"] = np.select(
        [ti.match_id.map(mm["is_no_result"]), ti.match_id.map(mm["is_tie"]), ti.won_match],
        ["no result", "tied", "won"], default="lost")
    ti.insert(0, "team_innings_id", np.arange(1, len(ti) + 1))
    tables["fact_team_innings"] = ti

    # ----------------------------------------------------- fact_partnerships
    p = d[["delivery_id", "match_id", "innings_no", "is_super_over", "batting_team_id", "over_no",
           "ball_seq", "batter_id", "non_striker_id", "batting_position", "runs_batter", "runs_total",
           "is_legal", "is_ball_faced", "is_wicket", "wicket_kind"]].copy()
    a, b = p.batter_id.astype(str), p.non_striker_id.astype(str)
    p["pair"] = np.where(a < b, a + "|" + b, b + "|" + a)
    p["new"] = (p.pair != p.groupby(g).pair.shift()) | p.groupby(g).cumcount().eq(0)
    p["partnership_no"] = p.groupby(g).new.cumsum()
    parts = []
    for (mid, ino, pno), grp in p.groupby(g + ["partnership_no"], sort=True):
        x, y = grp.pair.iloc[0].split("|")
        pos_x = pos.get((mid, ino, x), 99)
        pos_y = pos.get((mid, ino, y), 99)
        first_id, second_id = (x, y) if pos_x <= pos_y else (y, x)
        last = grp.iloc[-1]
        parts.append({
            "match_id": mid, "innings_no": ino, "partnership_no": pno,
            "is_super_over": last.is_super_over, "batting_team_id": last.batting_team_id,
            "batter1_id": first_id, "batter2_id": second_id,
            "runs": int(grp.runs_total.sum()), "legal_balls": int(grp.is_legal.sum()),
            "batter1_runs": int(grp.loc[grp.batter_id == first_id, "runs_batter"].sum()),
            "batter2_runs": int(grp.loc[grp.batter_id == second_id, "runs_batter"].sum()),
            "batter1_balls": int(grp.loc[grp.batter_id == first_id, "is_ball_faced"].sum()),
            "batter2_balls": int(grp.loc[grp.batter_id == second_id, "is_ball_faced"].sum()),
            "start_over": f"{grp.over_no.iloc[0]}.{grp.ball_seq.iloc[0]}",
            "end_reason": ("retired" if last.wicket_kind in NOT_DISMISSALS else "wicket")
                          if last.is_wicket else None,
        })
    pt = pd.DataFrame(parts)
    last_no = pt.groupby(["match_id", "innings_no"]).partnership_no.transform("max")
    pt["end_reason"] = pt.end_reason.fillna(
        pd.Series(np.where(pt.partnership_no == last_no, "unbroken", "pair changed"), index=pt.index))
    ended_by_wicket = pt.end_reason.eq("wicket")
    pt["for_wicket"] = (ended_by_wicket.groupby([pt.match_id, pt.innings_no]).cumsum()
                        - ended_by_wicket + 1).astype(int)
    pt.insert(0, "partnership_id", np.arange(1, len(pt) + 1))
    tables["fact_partnerships"] = pt

    # ------------------------------------------------------ fact_appearances
    rp = replacements.copy()
    rp["player_in_id"] = pid(rp, "player_in")
    rp["player_out_id"] = pid(rp, "player_out")
    imp = rp[rp.reason == "impact_player"]
    conc = rp[rp.reason == "concussion_substitute"]
    pom = m.set_index("match_id")["player_of_match_id"]
    ap = app.assign(team_id=app.team.map(team_id))
    ap["is_player_of_match"] = ap.player_id.eq(ap.match_id.map(pom))
    in_idx = lambda df, col: pd.MultiIndex.from_frame(ap[["match_id", "player_id"]]).isin(
        pd.MultiIndex.from_frame(df[["match_id", col]].rename(columns={col: "player_id"})))
    ap["impact_sub_in"] = in_idx(imp, "player_in_id")
    ap["impact_sub_out"] = in_idx(imp, "player_out_id")
    ap["concussion_sub_in"] = in_idx(conc, "player_in_id")
    played = pd.concat([
        d[["match_id", "batter_id"]].rename(columns={"batter_id": "player_id"}),
        d[["match_id", "non_striker_id"]].rename(columns={"non_striker_id": "player_id"})]).drop_duplicates()
    bowled = d[["match_id", "bowler_id"]].rename(columns={"bowler_id": "player_id"}).drop_duplicates()
    apidx = pd.MultiIndex.from_frame(ap[["match_id", "player_id"]])
    ap["batted"] = apidx.isin(pd.MultiIndex.from_frame(played))
    ap["bowled"] = apidx.isin(pd.MultiIndex.from_frame(bowled))
    ap["won_match"] = ap.match_id.map(winner_of).astype("Int64").eq(ap.team_id).fillna(False)
    ap.insert(0, "appearance_id", np.arange(1, len(ap) + 1))
    tables["fact_appearances"] = ap[[
        "appearance_id", "match_id", "team_id", "player_id", "is_player_of_match", "batted",
        "bowled", "impact_sub_in", "impact_sub_out", "concussion_sub_in", "won_match",
    ]]

    # ---------------------------------------------------- fact_replacements
    rp["delivery_id"] = dkey.reindex(pd.MultiIndex.from_frame(rp[KEY])).to_numpy()
    rp = rp.merge(d[["delivery_id", "batting_team_id", "bowling_team_id"]], on="delivery_id")
    # Match-level swaps name their team; role swaps (injury) belong to the batting or bowling side.
    rp["team_id"] = np.where(rp.team.notna(), rp.team.map(team_id),
                             np.where(rp.role == "batter", rp.batting_team_id, rp.bowling_team_id))
    rp = rp.sort_values("delivery_id").reset_index(drop=True)
    rp.insert(0, "replacement_id", np.arange(1, len(rp) + 1))
    tables["fact_replacements"] = rp[[
        "replacement_id", "delivery_id", "match_id", "innings_no", "over_no", "team_id",
        "scope", "reason", "role", "player_in_id", "player_out_id",
    ]]

    # --------------------------------------------------------- fact_reviews
    rv = reviews.copy()
    rv["delivery_id"] = dkey.reindex(pd.MultiIndex.from_frame(rv[KEY])).to_numpy()
    rv["reviewing_team_id"] = rv.by_team.map(team_id)
    rv["batter_id"] = pid(rv, "batter")
    rv["is_upheld"] = rv.decision.eq("upheld")
    rv = rv.merge(d[["delivery_id", "batting_team_id", "bowling_team_id"]], on="delivery_id")
    rv["is_batting_review"] = rv.reviewing_team_id.eq(rv.batting_team_id)
    rv = rv.sort_values("delivery_id").reset_index(drop=True)
    rv.insert(0, "review_id", np.arange(1, len(rv) + 1))
    tables["fact_reviews"] = rv.rename(columns={"umpire": "umpire_name"})[[
        "review_id", "delivery_id", "match_id", "innings_no", "over_no", "reviewing_team_id",
        "is_batting_review", "batter_id", "umpire_name", "decision", "is_upheld", "umpires_call",
        "review_type",
    ]]

    # -------------------------------------------------- fact_match_officials
    of = officials.assign(official_id=pid(officials, "official"))
    of["role"] = of.role.map({"umpires": "On-field umpire", "tv_umpires": "TV umpire",
                              "reserve_umpires": "Reserve umpire", "match_referees": "Match referee"})
    tables["fact_match_officials"] = of.rename(columns={"official": "official_name"})[
        ["match_id", "role", "official_id", "official_name"]]

    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(OUT / f"{name}.parquet", index=False)
        print(f"{name:22s} {len(df):>8,d} rows  {df.shape[1]:>3d} cols")


if __name__ == "__main__":
    main()
