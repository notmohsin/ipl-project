"""Model extras: Elo power ratings, a 2027 Monte Carlo forecast, and a score-band lookup.

    .venv/bin/python src/model_extras.py

Power BI cannot loop through matches in date order (Elo needs each match's rating from the one
before), so these tables are computed here and loaded like any other table.

Reads  data/export/web/parquet/{dim_match,dim_team,dim_season}.parquet   (run `make web` first)
Writes data/export/model_extras.xlsx          one sheet per table (Desktop: Power Query reads it)
       data/export/web/parquet/<table>.parquet (Fabric: pushed to the lakehouse)
       data/export/model_extras_summary.json   tuned parameters + test scores (quoted in the report)

Method (each step is a viva answer):
  1. Ratings are kept per FRANCHISE (Delhi Daredevils and Delhi Capitals are one team).
  2. Every team starts at 1500. After each decided match:  new = old + K * (result - expected),
     expected = 1 / (1 + 10 ** ((opponent - own) / 400)).
  3. Between seasons each rating moves part of the way back to 1500 (squads change).
  4. K and the pull-back are tuned on 2009-2021 only; 2022-2026 is the out-of-sample test.
  5. 2027: 20,000 simulated seasons on the 2026 fixture list (70 league matches), top four to the
     playoffs (Qualifier 1, Eliminator, Qualifier 2, Final). Each simulated season also draws a
     random shift in every team's strength, because squads change between seasons.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PQ = ROOT / "data" / "export" / "web" / "parquet"
XLSX = ROOT / "data" / "export" / "model_extras.xlsx"
SUMMARY = ROOT / "data" / "export" / "model_extras_summary.json"

BASE = 1500.0
TRAIN_LAST, TEST_FIRST = 2021, 2022
N_SIMS, SEED = 20_000, 2027


# ----------------------------------------------------------------------------- data
def load_matches() -> pd.DataFrame:
    m = pd.read_parquet(PQ / "dim_match.parquet")
    s = pd.read_parquet(PQ / "dim_season.parquet")[["season_label", "season_year"]]
    fr = pd.read_parquet(PQ / "dim_team.parquet").set_index("team_id")["Franchise"]
    m = m.merge(s, on="season_label")
    m["f1"], m["f2"] = m.team1_id.map(fr), m.team2_id.map(fr)
    m["fw"] = m.winner_id.map(fr)
    m = m.sort_values(["match_date", "match_number", "match_id"]).reset_index(drop=True)
    return m


# ----------------------------------------------------------------------------- Elo
def expected(ra, rb):
    return 1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0))


def run_elo(m: pd.DataFrame, k: float, regress: float):
    """Walk through the matches in date order. Returns (per-match predictions, season-end ratings,
    final ratings, season start->end changes)."""
    r: dict[str, float] = {}
    preds, season_end, changes = [], {}, []
    season = None
    start_of_season: dict[str, float] = {}
    for row in m.itertuples(index=False):
        if row.season_year != season:
            if season is not None:
                season_end[season] = dict(r)
                changes += [r[t] - start_of_season[t] for t in start_of_season if t in r]
                for t in r:                                   # pull back towards 1500
                    r[t] = BASE + (1 - regress) * (r[t] - BASE)
            season = row.season_year
            start_of_season = {}
        for t in (row.f1, row.f2):
            r.setdefault(t, BASE)
            start_of_season.setdefault(t, r[t])
        if row.is_no_result or pd.isna(row.fw):
            continue
        e1 = expected(r[row.f1], r[row.f2])
        s1 = 1.0 if row.fw == row.f1 else 0.0
        preds.append((row.season_year, row.match_id, row.f1, row.f2, e1, s1))
        r[row.f1] += k * (s1 - e1)
        r[row.f2] -= k * (s1 - e1)
    season_end[season] = dict(r)
    changes += [r[t] - start_of_season[t] for t in start_of_season if t in r]
    p = pd.DataFrame(preds, columns=["season_year", "match_id", "f1", "f2", "p1", "s1"])
    return p, season_end, r, np.array(changes)


def scores(p: pd.DataFrame) -> dict:
    q = p.p1.clip(1e-6, 1 - 1e-6)
    return {"matches": int(len(p)),
            "log_loss": float(-(p.s1 * np.log(q) + (1 - p.s1) * np.log(1 - q)).mean()),
            "brier": float(((p.p1 - p.s1) ** 2).mean()),
            "accuracy": float(((p.p1 > 0.5) == (p.s1 == 1)).mean())}


def tune(m: pd.DataFrame):
    grid = []
    for k in range(4, 61, 2):
        for regress in np.round(np.arange(0.0, 0.85, 0.05), 2):
            p, *_ = run_elo(m, k, regress)
            train = p[(p.season_year > 2008) & (p.season_year <= TRAIN_LAST)]   # 2008 = burn-in
            grid.append((k, float(regress), scores(train)["log_loss"]))
    g = pd.DataFrame(grid, columns=["k", "regress", "log_loss"])
    best = g.loc[g.log_loss.idxmin()]
    return int(best.k), float(best.regress), g


# ----------------------------------------------------------------------------- 2027 simulation
def simulate(m: pd.DataFrame, ratings: dict, regress: float, sigma: float):
    fixtures = m[(m.season_year == 2026) & (m.stage == "League")][["f1", "f2"]].to_numpy()
    teams = sorted(set(fixtures.ravel()))
    idx = {t: i for i, t in enumerate(teams)}
    start = np.array([BASE + (1 - regress) * (ratings[t] - BASE) for t in teams])
    a = np.array([idx[x] for x in fixtures[:, 0]])
    b = np.array([idx[x] for x in fixtures[:, 1]])
    rng = np.random.default_rng(SEED)
    n_t = len(teams)
    wins_sum = np.zeros(n_t)
    playoffs = np.zeros(n_t)
    final = np.zeros(n_t)
    title = np.zeros(n_t)
    top_seed = np.zeros(n_t)

    def play(x, y, strength):
        """Vectorised: x, y arrays of team indices (one per simulation) -> winner indices."""
        p = expected(strength[np.arange(len(x)), x], strength[np.arange(len(y)), y])
        return np.where(rng.random(len(x)) < p, x, y)

    strength = start[None, :] + rng.normal(0, sigma, size=(N_SIMS, n_t))   # season-level form/squad shift
    pa = expected(strength[:, a], strength[:, b])                           # (sims, 70)
    a_won = rng.random(pa.shape) < pa
    wins = np.zeros((N_SIMS, n_t))
    np.add.at(wins, (slice(None), a), a_won)
    np.add.at(wins, (slice(None), b), ~a_won)
    wins_sum += wins.sum(axis=0)
    order = np.lexsort((rng.random((N_SIMS, n_t)), wins), axis=1)[:, ::-1]  # ties: random (stands in for NRR)
    s1, s2, s3, s4 = order[:, 0], order[:, 1], order[:, 2], order[:, 3]
    for col in (s1, s2, s3, s4):
        np.add.at(playoffs, col, 1)
    np.add.at(top_seed, s1, 1)
    q1 = play(s1, s2, strength)
    q1_loser = np.where(q1 == s1, s2, s1)
    elim = play(s3, s4, strength)
    q2 = play(q1_loser, elim, strength)
    np.add.at(final, q1, 1)
    np.add.at(final, q2, 1)
    champ = play(q1, q2, strength)
    np.add.at(title, champ, 1)

    out = pd.DataFrame({"Franchise": teams, "Elo 2026 End": [ratings[t] for t in teams],
                        "Rating 2027": start, "Expected Wins": wins_sum / N_SIMS,
                        "Top Seed %": top_seed / N_SIMS, "Playoffs %": playoffs / N_SIMS,
                        "Final %": final / N_SIMS, "Title %": title / N_SIMS})
    return out.sort_values("Title %", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------- what beats a coin flip?
HOME = {"Chennai Super Kings": ["Chennai"], "Mumbai Indians": ["Mumbai"], "Royal Challengers Bengaluru": ["Bengaluru"],
        "Kolkata Knight Riders": ["Kolkata"], "Delhi Capitals": ["Delhi"],
        "Punjab Kings": ["Mohali", "New Chandigarh", "Dharamsala"], "Rajasthan Royals": ["Jaipur", "Guwahati"],
        "Sunrisers Hyderabad": ["Hyderabad"], "Deccan Chargers": ["Hyderabad"], "Gujarat Titans": ["Ahmedabad"],
        "Lucknow Super Giants": ["Lucknow"], "Kochi Tuskers Kerala": ["Kochi"], "Pune Warriors India": ["Pune"],
        "Rising Pune Supergiant": ["Pune"], "Gujarat Lions": ["Rajkot"]}


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    ph = k / n
    centre = (ph + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def squad_strength_hits(m: pd.DataFrame, decay=0.6, m0=8.0, wicket_runs=6.0) -> pd.Series:
    """Player ratings from earlier seasons only: runs above the season-phase average as a batter,
    runs saved as a bowler, a wicket worth 6 runs; shrunk towards zero for small samples. A team's
    strength in a match = sum of the ratings of the players who appeared. Returns, per decided
    test-season match, whether the stronger side won."""
    d = pd.read_parquet(PQ / "fact_deliveries.parquet")
    d = d[~d.is_super_over].merge(m[["match_id", "season_year"]], on="match_id")
    d = d.merge(pd.read_parquet(PQ / "dim_phase.parquet")[["over_no", "Phase"]], on="over_no")
    app = pd.read_parquet(PQ / "fact_appearances.parquet").merge(m[["match_id", "season_year"]], on="match_id")
    d["bf"] = d.is_ball_faced.astype(int)
    g = d.groupby(["season_year", "Phase"])
    d["erb"] = g.runs_batter.transform("sum") / g.bf.transform("sum")
    d["ebr"] = g.bowler_runs.transform("sum") / g.is_legal.transform("sum")
    d["bat"] = d.runs_batter - d.bf * d.erb - wicket_runs * (d.is_dismissal & (d.player_out_id == d.batter_id))
    d["bowl"] = d.is_legal * d.ebr - d.bowler_runs + wicket_runs * d.is_bowler_wicket
    val = pd.concat([d.groupby(["season_year", "batter_id"]).bat.sum().rename_axis(["season_year", "player_id"]),
                     d.groupby(["season_year", "bowler_id"]).bowl.sum().rename_axis(["season_year", "player_id"])],
                    axis=1).fillna(0)
    val["v"] = val.bat + val.bowl
    val = val.join(app.groupby(["season_year", "player_id"]).match_id.nunique().rename("M"), how="outer").fillna(0)
    val = val.reset_index()
    hits = []
    for S in range(TEST_FIRST, int(m.season_year.max()) + 1):
        h = val[val.season_year < S]
        w = decay ** (S - 1 - h.season_year)
        r = (w * h.v).groupby(h.player_id).sum() / ((w * h.M).groupby(h.player_id).sum() + m0)
        a = app[app.season_year == S].assign(r=lambda x: x.player_id.map(r).fillna(0.0))
        ts = a.groupby(["match_id", "team_id"]).r.sum()
        for row in m[(m.season_year == S) & ~m.is_no_result].itertuples():
            s1, s2 = ts.get((row.match_id, row.team1_id)), ts.get((row.match_id, row.team2_id))
            if s1 is None or s2 is None or s1 == s2:
                continue
            hits.append((row.winner_id == row.team1_id) == (s1 > s2))
    return pd.Series(hits, dtype=bool)


def scorecard(m: pd.DataFrame, p: pd.DataFrame) -> pd.DataFrame:
    """Test seasons (2022-26), decided matches: how often does each rule pick the winner?"""
    t = m[(m.season_year >= TEST_FIRST) & ~m.is_no_result].copy()
    v = pd.read_parquet(PQ / "dim_venue.parquet").set_index("venue_id")["City"]
    t["city"] = t.venue_id.map(v)
    h1 = np.array([c in HOME.get(f, []) for f, c in zip(t.f1, t.city)])
    h2 = np.array([c in HOME.get(f, []) for f, c in zip(t.f2, t.city)])
    ha = t[h1 ^ h2]
    home_hits = np.where(h1[h1 ^ h2], ha.fw == ha.f1, ha.fw == ha.f2)
    chase = t[~t.is_dls]
    prev = {}
    for yr in range(TEST_FIRST, int(m.season_year.max()) + 1):
        last = m[(m.season_year == yr - 1) & ~m.is_no_result]
        played = pd.concat([last.f1, last.f2]).value_counts()
        prev[yr] = (last.fw.value_counts().reindex(played.index, fill_value=0) / played).to_dict()
    lp = []
    for row in t.itertuples():
        a, b = prev[row.season_year].get(row.f1), prev[row.season_year].get(row.f2)
        if a is None or b is None or a == b:
            continue
        lp.append((row.fw == row.f1) == (a > b))
    elo = p[p.season_year >= TEST_FIRST]
    rules = [
        ("Toss winner", (t.toss_winner_id == t.winner_id).to_numpy()),
        ("Chasing side", (chase.chase_team_id == chase.winner_id).to_numpy()),
        ("Home side", np.asarray(home_hits, dtype=bool)),
        ("Better record last season", np.array(lp, dtype=bool)),
        ("Higher Elo rating", ((elo.p1 > 0.5) == (elo.s1 == 1)).to_numpy()),
        ("Stronger squad (player ratings)", squad_strength_hits(m).to_numpy()),
    ]
    rows = []
    for i, (name, hits) in enumerate(rules, 1):
        k, n = int(hits.sum()), int(len(hits))
        lo, hi = wilson(k, n)
        rows.append((name, i, round(k / n, 4), n, round(lo, 4), round(hi, 4)))
    return pd.DataFrame(rows, columns=["Predictor", "Predictor Order", "Picks Winner %", "Matches",
                                       "CI Low", "CI High"])


# ----------------------------------------------------------------------------- what wins matches and seasons
def match_factors() -> pd.DataFrame:
    """For each decided, full-length match: did the side that was better on X win? (winner vs loser)."""
    m = load_matches()
    ok = m[~m.is_no_result & ~m.is_dls & ~m.is_reduced & m.winner_id.notna()]
    d = pd.read_parquet(PQ / "fact_deliveries.parquet")
    d = d[~d.is_super_over & d.match_id.isin(ok.match_id)]
    d = d.merge(pd.read_parquet(PQ / "dim_phase.parquet")[["over_no", "Phase"]], on="over_no")
    g = d.groupby(["match_id", "batting_team_id"])
    t = pd.DataFrame({"sixes": g.is_six.sum(), "fours": g.is_four.sum(), "dots": g.is_dot.sum(),
                      "balls": g.is_legal.sum(), "bnd": g.is_six.sum() + g.is_four.sum()})
    for ph in ("Powerplay", "Middle", "Death"):
        gp = d[d.Phase == ph].groupby(["match_id", "batting_team_id"])
        t[ph + "_rr"] = gp.runs_total.sum() / gp.is_legal.sum() * 6
        t[ph + "_wk"] = gp.is_dismissal.sum()
    t["dot_pct"], t["bnd_pct"] = t.dots / t.balls, t.bnd / t.balls
    t = t.reset_index().merge(ok[["match_id", "winner_id", "season_year"]], on="match_id")
    w = t[t.batting_team_id == t.winner_id].set_index("match_id")
    lo = t[t.batting_team_id != t.winner_id].set_index("match_id")
    both = w.index.intersection(lo.index)
    w, lo = w.loc[both], lo.loc[both]
    spec = [("Higher boundary %", "bnd_pct", True, "Batting"),
            ("Fewer middle-overs wickets", "Middle_wk", False, "Batting"),
            ("Higher middle-overs run rate", "Middle_rr", True, "Batting"),
            ("Higher death-overs run rate", "Death_rr", True, "Batting"),
            ("Fewer powerplay wickets", "Powerplay_wk", False, "Batting"),
            ("Lower dot-ball %", "dot_pct", False, "Batting"),
            ("More fours", "fours", True, "Batting"),
            ("More sixes", "sixes", True, "Batting"),
            ("Higher powerplay run rate", "Powerplay_rr", True, "Batting")]
    rows = []
    for order, (name, c, higher, grp) in enumerate(spec, 1):
        a, b = w[c], lo[c]
        valid = (a != b) & a.notna() & b.notna()
        good = (a > b) if higher else (a < b)
        for era, mask in (("All seasons", valid), ("2008–22", valid & (w.season_year <= 2022)),
                          ("2023–26", valid & (w.season_year >= 2023))):
            rows.append((name, order, grp, era, round(float(good[mask].mean()), 4), int(mask.sum())))
    # the "luck" factors, same matches
    okm = ok[ok.match_id.isin(both)]
    for order, (name, hit) in enumerate((("Won the toss", okm.toss_winner_id == okm.winner_id),
                                         ("Batted second (chased)", okm.chase_team_id == okm.winner_id)),
                                        len(spec) + 1):
        for era, mask in (("All seasons", okm.season_year > 0), ("2008–22", okm.season_year <= 2022),
                          ("2023–26", okm.season_year >= 2023)):
            rows.append((name, order, "Toss & order", era, round(float(hit[mask].mean()), 4), int(mask.sum())))
    return pd.DataFrame(rows, columns=["Factor", "Factor Order", "Factor Group", "Era", "Win % With Edge",
                                       "Matches"])


def team_seasons() -> pd.DataFrame:
    """One row per franchise-season: run rate scored and conceded, the gap, win %, champion flag."""
    m = load_matches()
    fr = pd.read_parquet(PQ / "dim_team.parquet")
    short = fr.drop_duplicates("Franchise").set_index("Franchise").short_code
    fr = fr.set_index("team_id").Franchise
    d = pd.read_parquet(PQ / "fact_deliveries.parquet")
    d = d[~d.is_super_over].merge(m[["match_id", "season_year"]], on="match_id")
    d["fb"], d["fw_"] = d.batting_team_id.map(fr), d.bowling_team_id.map(fr)
    bat = d.groupby(["season_year", "fb"]).agg(r=("runs_total", "sum"), b=("is_legal", "sum"))
    bowl = d.groupby(["season_year", "fw_"]).agg(rc=("runs_total", "sum"), bc=("is_legal", "sum"))
    ts = bat.join(bowl.rename_axis(["season_year", "fb"]))
    dm = m[~m.is_no_result]
    played = pd.concat([dm[["season_year", "f1"]].rename(columns={"f1": "fb"}),
                        dm[["season_year", "f2"]].rename(columns={"f2": "fb"})]).value_counts()
    wins = dm[["season_year", "fw"]].rename(columns={"fw": "fb"}).value_counts()
    champs = set(map(tuple, m[m.stage == "Final"][["season_year", "fw"]].to_numpy()))
    out = pd.DataFrame({
        "Franchise": ts.index.get_level_values(1), "season_year": ts.index.get_level_values(0).astype(int),
        "Run Rate For": (ts.r / ts.b * 6).round(3).values, "Run Rate Against": (ts.rc / ts.bc * 6).round(3).values})
    out["Run Rate Gap"] = (out["Run Rate For"] - out["Run Rate Against"]).round(3)
    key = list(zip(out.season_year, out.Franchise))
    out["Matches"] = [int(played.get(k, 0)) for k in key]
    out["Wins"] = [int(wins.get(k, 0)) for k in key]
    out["Season Win %"] = (out.Wins / out.Matches).round(4)
    out["Champion"] = [k in champs for k in key]
    out["Team Season"] = [f"{short.get(f, f)} {y}" for y, f in key]
    out["Gap Rank"] = out.groupby("season_year")["Run Rate Gap"].rank(ascending=False, method="min").astype(int)
    return out


# ----------------------------------------------------------------------------- tables
def build():
    m = load_matches()
    k, regress, grid = tune(m)
    p, season_end, final_r, changes = run_elo(m, k, regress)
    active = sorted(m[m.season_year == 2026][["f1", "f2"]].stack().unique())
    sigma = float(np.std(changes))

    train = scores(p[(p.season_year > 2008) & (p.season_year <= TRAIN_LAST)])
    test = scores(p[p.season_year >= TEST_FIRST])
    coin = {"log_loss": float(np.log(2)), "brier": 0.25, "accuracy": 0.5}

    pred = simulate(m, final_r, regress, sigma)
    short = (pd.read_parquet(PQ / "dim_team.parquet").drop_duplicates("Franchise")
             .set_index("Franchise")["short_code"])
    pred.insert(1, "Short", pred.Franchise.map(short))
    pred.insert(0, "Forecast Rank", np.arange(1, len(pred) + 1))
    pred["Is Favourite"] = pred["Forecast Rank"] == 1
    for c in ("Elo 2026 End", "Rating 2027"):
        pred[c] = pred[c].round(1)
    for c in ("Expected Wins",):
        pred[c] = pred[c].round(2)
    for c in ("Top Seed %", "Playoffs %", "Final %", "Title %"):
        pred[c] = pred[c].round(4)

    path = pred.melt(id_vars=["Franchise"], value_vars=["Playoffs %", "Final %", "Title %"],
                     var_name="Stage", value_name="Probability")
    path["Stage"] = path.Stage.map({"Playoffs %": "Make the playoffs", "Final %": "Reach the final",
                                    "Title %": "Win the title"})
    path["Stage Order"] = path.Stage.map({"Make the playoffs": 1, "Reach the final": 2, "Win the title": 3})
    path = path.sort_values(["Franchise", "Stage Order"]).reset_index(drop=True)

    opp = pred[["Franchise", "Short", "Rating 2027"]].rename(
        columns={"Franchise": "Opponent", "Short": "Opponent Short", "Rating 2027": "Opponent Rating"})
    opp = opp.sort_values("Opponent").reset_index(drop=True)

    rows = []
    for yr, rs in season_end.items():
        present = set(m[m.season_year == yr][["f1", "f2"]].stack())
        ranked = sorted(((v, t) for t, v in rs.items() if t in present), reverse=True)
        for rank, (v, t) in enumerate(ranked, 1):
            rows.append((t, int(yr), round(v, 1), rank))
    elo_season = pd.DataFrame(rows, columns=["Franchise", "season_year", "Elo", "Elo Rank"])
    elo_season["Active 2027"] = elo_season.Franchise.isin(active)

    card = scorecard(m, p)
    factors = match_factors()
    seasons = team_seasons()

    band = pd.DataFrame({"Score Band": ["<140", "140–159", "160–179", "180–199", "200–219", "220+"],
                         "Band Order": range(1, 7),
                         "Band Min": [0, 140, 160, 180, 200, 220],
                         "Band Max": [140, 160, 180, 200, 220, 999]})

    tables = {"pred_2027": pred, "pred_2027_path": path, "dim_opponent": opp, "elo_season": elo_season,
              "model_scorecard": card, "dim_score_band": band,
              "match_factors": factors, "team_season": seasons}
    summary = {"k": k, "regress": regress, "sigma": round(sigma, 1), "n_sims": N_SIMS, "seed": SEED,
               "train_2009_2021": train, "test_2022_2026": test, "coin_flip": coin,
               "favourite": pred.iloc[0][["Franchise", "Title %", "Playoffs %"]].to_dict(),
               "gap_win_corr": round(float(seasons[["Run Rate Gap", "Season Win %"]].corr().iloc[0, 1]), 3),
               "champions_gap_top2": int((seasons[seasons.Champion]["Gap Rank"] <= 2).sum()),
               "champions": int(seasons.Champion.sum())}
    return tables, summary


def main():
    tables, summary = build()
    with pd.ExcelWriter(XLSX) as xw:
        for name, df in tables.items():
            df.to_excel(xw, sheet_name=name, index=False)
    for name, df in tables.items():
        df.to_parquet(PQ / f"{name}.parquet", index=False)
    SUMMARY.write_text(json.dumps(summary, indent=2, default=float))
    print(json.dumps(summary, indent=2, default=float))
    print(tables["pred_2027"].to_string())
    print(tables["model_scorecard"].to_string())


if __name__ == "__main__":
    main()
