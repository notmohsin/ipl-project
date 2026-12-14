"""Recompute and verify all empirical data, model, and claim figures for the viva guide.

    .venv/bin/python docs/guide/viva_data.py

Every value is computed directly from:
  - data/export/*.xlsx (including model_extras.xlsx, map_franchise.xlsx, map_venue.xlsx)
  - data/export/model_extras_summary.json
  - data/processed/tables/*.parquet
  - powerbi/Final Submission/IPL Final Submission .SemanticModel/definition/
  - powerbi/Final Submission/IPL Final Submission .Report/definition/

No spec numbers are hardcoded as outputs; spec expectations are only checked in
validation routines that append warnings without altering computed values.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
EXPORT_DIR = ROOT / "data" / "export"
PARQUET_DIR = ROOT / "data" / "processed" / "tables"
MODEL_EXTRAS_XLSX = EXPORT_DIR / "model_extras.xlsx"
MODEL_EXTRAS_SUMMARY = EXPORT_DIR / "model_extras_summary.json"
MACROS_TXT = Path(__file__).resolve().parent / "viva" / "MACROS.txt"

LAB_SM_DEF = (
    ROOT
    / "powerbi"
    / "Final Submission"
    / "IPL Final Submission .SemanticModel"
    / "definition"
)
LAB_REP_DEF = (
    ROOT
    / "powerbi"
    / "Final Submission"
    / "IPL Final Submission .Report"
    / "definition"
)

ELO_BASE = 1500.0
ELO_TRAIN_LAST = 2021
ELO_TEST_FIRST = 2022


# --------------------------------------------------------------------------- helpers
def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _read_json(path: Path) -> Any:
    return json.loads(_read_text(path))


def _xlsx_sheet_counts(path: Path) -> dict[str, int]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        counts: dict[str, int] = {}
        for name in wb.sheetnames:
            ws = wb[name]
            if ws.max_row is not None and ws.max_row >= 1:
                counts[name] = int(ws.max_row - 1)
            else:
                counts[name] = sum(1 for _ in ws.iter_rows(min_row=2, values_only=True))
        return counts
    finally:
        wb.close()


def _load_team_franchise_map() -> pd.Series:
    dt = pd.read_excel(EXPORT_DIR / "dim_team.xlsx")
    mf = pd.read_excel(EXPORT_DIR / "map_franchise.xlsx")
    merged = dt.merge(mf[["team_name", "franchise", "short_code", "status"]], on="team_name", how="left")
    return merged.set_index("team_id")["franchise"]


def _load_venue_map() -> pd.DataFrame:
    dv = pd.read_excel(EXPORT_DIR / "dim_venue.xlsx")
    mv = pd.read_excel(EXPORT_DIR / "map_venue.xlsx")
    return dv.merge(mv, on="venue_name", how="left").rename(
        columns={"venue": "Venue", "city": "City", "country": "Country"}
    )


def _load_dim_season(dm: pd.DataFrame) -> pd.DataFrame:
    s = (
        dm.groupby("season_label", as_index=False)["match_date"]
        .min()
        .rename(columns={"match_date": "first_match_date"})
    )
    s["season_year"] = pd.to_datetime(s["first_match_date"]).dt.year
    s = s.sort_values("season_year").reset_index(drop=True)
    s["edition"] = s.index + 1
    s["era"] = s["season_year"].map(
        lambda y: "Impact Player era" if y >= 2023 else "Pre-Impact Player"
    )
    s["era_group"] = s["season_year"].map(
        lambda y: "2023–26 Impact Player"
        if y >= 2023
        else ("2018–22" if y >= 2018 else "2008–17")
    )
    return s


def _elo_expected(ra: float, rb: float) -> float:
    return 1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0))


def _run_elo(m: pd.DataFrame, k: float, regress: float) -> tuple[pd.DataFrame, dict[int, dict[str, float]], dict[str, float]]:
    r: dict[str, float] = {}
    preds: list[tuple[int, int, str, str, float, float]] = []
    season_end: dict[int, dict[str, float]] = {}
    season: int | None = None
    for row in m.itertuples(index=False):
        if row.season_year != season:
            if season is not None:
                season_end[season] = dict(r)
                for t in r:
                    r[t] = ELO_BASE + (1.0 - regress) * (r[t] - ELO_BASE)
            season = int(row.season_year)
        for t in (row.f1, row.f2):
            r.setdefault(t, ELO_BASE)
        if row.is_no_result or pd.isna(row.fw):
            continue
        e1 = _elo_expected(r[row.f1], r[row.f2])
        s1 = 1.0 if row.fw == row.f1 else 0.0
        preds.append((int(row.season_year), int(row.match_id), row.f1, row.f2, e1, s1))
        r[row.f1] += k * (s1 - e1)
        r[row.f2] -= k * (s1 - e1)
    if season is not None:
        season_end[season] = dict(r)
    pred_df = pd.DataFrame(preds, columns=["season_year", "match_id", "f1", "f2", "p1", "s1"])
    return pred_df, season_end, r


def _elo_scores(p: pd.DataFrame) -> dict[str, float | int]:
    q = p["p1"].clip(1e-6, 1 - 1e-6)
    return {
        "matches": int(len(p)),
        "log_loss": float(-(p["s1"] * np.log(q) + (1 - p["s1"]) * np.log(1 - q)).mean()),
        "brier": float(((p["p1"] - p["s1"]) ** 2).mean()),
        "accuracy": float(((p["p1"] > 0.5) == (p["s1"] == 1)).mean()),
    }


def _check_spec(warnings: list[str], label: str, actual: Any, expected: Any, tol: float | None = None) -> None:
    if tol is not None:
        if abs(float(actual) - float(expected)) > tol:
            warnings.append(f"WARNING: {label} computed={actual} differs from expected={expected} (tol={tol})")
    elif actual != expected:
        warnings.append(f"WARNING: {label} computed={actual!r} differs from expected={expected!r}")


# --------------------------------------------------------------------------- 1. table rows
def compute_table_rows() -> dict[str, Any]:
    """Compute row counts for all export Excel sheets, parquet tables, and DAX/PQ tables."""
    xlsx_sheets: dict[str, int] = {}
    kit_bytes = 0
    for path in sorted(EXPORT_DIR.glob("*.xlsx")):
        kit_bytes += path.stat().st_size
        counts = _xlsx_sheet_counts(path)
        if path.name == "model_extras.xlsx":
            for sh, cnt in counts.items():
                xlsx_sheets[f"model_extras[{sh}]"] = cnt
        else:
            for sh, cnt in counts.items():
                xlsx_sheets[sh] = cnt

    starter_kit_names = [
        "map_franchise", "map_venue", "dim_player", "dim_wicket_kind",
        "dim_batting_position", "fact_deliveries", "fact_team_innings",
        "fact_batting_innings", "fact_bowling_innings", "fact_appearances",
        "fact_fielding", "fact_reviews", "dim_team", "dim_venue", "dim_match",
        "model_extras",
    ]
    starter_kit_bytes = sum((EXPORT_DIR / f"{n}.xlsx").stat().st_size for n in starter_kit_names)

    parquet_rows: dict[str, int] = {}
    parquet_mismatches: list[str] = []
    for p in sorted(PARQUET_DIR.glob("*.parquet")):
        cnt = len(pd.read_parquet(p))
        parquet_rows[p.stem] = int(cnt)
        if p.stem in xlsx_sheets and xlsx_sheets[p.stem] != cnt:
            parquet_mismatches.append(f"{p.stem}: xlsx={xlsx_sheets[p.stem]} vs parquet={cnt}")

    dm = pd.read_parquet(PARQUET_DIR / "dim_match.parquet")
    fd = pd.read_parquet(PARQUET_DIR / "fact_deliveries.parquet", columns=["match_id", "innings_no", "batting_team_id", "is_super_over"])
    dt = pd.read_excel(EXPORT_DIR / "dim_team.xlsx")
    mf = pd.read_excel(EXPORT_DIR / "map_franchise.xlsx")
    dv = pd.read_excel(EXPORT_DIR / "dim_venue.xlsx")
    mv = pd.read_excel(EXPORT_DIR / "map_venue.xlsx")

    # Derived / DAX / PQ tables
    dim_season_rows = int(dm["season_label"].nunique())

    phase_tmdl = _read_text(LAB_SM_DEF / "tables" / "dim_phase.tmdl")
    m_phase = re.search(r"Table\.FromList\(\{(\d+)\.\.(\d+)\}", phase_tmdl)
    if m_phase:
        dim_phase_rows = int(m_phase.group(2)) - int(m_phase.group(1)) + 1
    else:
        dim_phase_rows = int(pd.read_parquet(PARQUET_DIR / "fact_deliveries.parquet", columns=["over_no"])["over_no"].nunique())

    date_tmdl = _read_text(LAB_SM_DEF / "tables" / "dim_date.tmdl")
    m_dates = re.findall(r"DATE\s*\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", date_tmdl)
    if len(m_dates) >= 2:
        d_start = date(int(m_dates[0][0]), int(m_dates[0][1]), int(m_dates[0][2]))
        d_end = date(int(m_dates[1][0]), int(m_dates[1][1]), int(m_dates[1][2]))
        dim_date_rows = (d_end - d_start).days + 1
    else:
        dim_date_rows = 0

    measures_tmdl = _read_text(LAB_SM_DEF / "tables" / "_Measures.tmdl")
    m_meas = re.search(r"#table\s*\([^,]+,\s*\{\s*(\{[^}]*\})\s*\}\s*\)", measures_tmdl)
    measures_rows = 1 if m_meas else 0

    pq_team_innings_rows = int(fd.groupby(["match_id", "innings_no", "batting_team_id", "is_super_over"]).ngroups)

    return {
        "xlsx_sheets": xlsx_sheets,
        "parquet_rows": parquet_rows,
        "parquet_mismatches": parquet_mismatches,
        "dim_season_rows": dim_season_rows,
        "dim_phase_rows": dim_phase_rows,
        "dim_date_rows": dim_date_rows,
        "measures_rows": measures_rows,
        "pq_team_innings_rows": pq_team_innings_rows,
        "kit_bytes": int(kit_bytes),
        "kit_mb": round(kit_bytes / 1e6, 1),
        "starter_kit_bytes": int(starter_kit_bytes),
        "starter_kit_mb": round(starter_kit_bytes / 1e6, 1),
        "raw_teams": int(len(dt)),
        "franchises": int(mf["franchise"].nunique()),
        "raw_venues": int(len(dv)),
        "clean_venues": int(mv["venue"].nunique()),
        "seasons": dim_season_rows,
    }


# --------------------------------------------------------------------------- 2. forecast & elo
def compute_forecast_and_elo() -> dict[str, Any]:
    """Verify Elo parameters, out-of-sample scores, 2027 Monte Carlo forecast, and 2026 League fixtures."""
    summary = _read_json(MODEL_EXTRAS_SUMMARY)
    pred = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="pred_2027")
    pred_path = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="pred_2027_path")
    elo_season = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="elo_season")
    scorecard = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="model_scorecard")

    dm = pd.read_parquet(PARQUET_DIR / "dim_match.parquet")
    ds = _load_dim_season(dm)[["season_label", "season_year"]]
    fr = _load_team_franchise_map()

    m = dm.merge(ds, on="season_label")
    m["stage"] = m["stage"].fillna("League")
    m["f1"] = m["team1_id"].map(fr)
    m["f2"] = m["team2_id"].map(fr)
    m["fw"] = m["winner_id"].map(fr)
    m = m.sort_values(["match_date", "match_number", "match_id"]).reset_index(drop=True)

    k = int(summary["k"])
    regress = float(summary["regress"])
    p_df, _, _ = _run_elo(m, k=k, regress=regress)
    train_calc = _elo_scores(p_df[(p_df["season_year"] > 2008) & (p_df["season_year"] <= ELO_TRAIN_LAST)])
    test_calc = _elo_scores(p_df[p_df["season_year"] >= ELO_TEST_FIRST])

    # 2026 League fixtures
    fix26 = m[(m["season_year"] == 2026) & (m["stage"] == "League")].copy()
    pair_counts = Counter(tuple(sorted((r.f1, r.f2))) for r in fix26.itertuples(index=False))
    mc_league_matches = int(len(fix26))
    mc_pairs_twice = int(sum(1 for c in pair_counts.values() if c == 2))
    mc_pairs_once = int(sum(1 for c in pair_counts.values() if c == 1))

    r27_map = pred.set_index("Franchise")["Rating 2027"].to_dict()
    elo26_map = pred.set_index("Franchise")["Elo 2026 End"].to_dict()

    def _opp_avg(team: str, rating_map: dict[str, float]) -> float:
        opps = [
            r.f2 if r.f1 == team else r.f1
            for r in fix26.itertuples(index=False)
            if r.f1 == team or r.f2 == team
        ]
        return float(np.mean([rating_map[o] for o in opps]))

    rcb = pred[pred["Franchise"] == "Royal Challengers Bengaluru"].iloc[0]
    mi = pred[pred["Franchise"] == "Mumbai Indians"].iloc[0]
    pbks = pred[pred["Franchise"] == "Punjab Kings"].iloc[0]

    return {
        "eloK": k,
        "eloRegressPct": round(regress * 100, 1),
        "eloSigma": float(summary["sigma"]),
        "mcSims": int(summary["n_sims"]),
        "eloTrainMatches": int(train_calc["matches"]),
        "eloTrainAccPct": float(train_calc["accuracy"]) * 100.0,
        "eloTrainLogLoss": float(train_calc["log_loss"]),
        "eloTestMatches": int(test_calc["matches"]),
        "eloTestAccPct": float(test_calc["accuracy"]) * 100.0,
        "eloTestLogLoss": float(test_calc["log_loss"]),
        "eloCoinLogLoss": float(summary["coin_flip"]["log_loss"]),
        "summary_train": summary["train_2009_2021"],
        "summary_test": summary["test_2022_2026"],
        "mcLeagueMatches": mc_league_matches,
        "mcPairsTwice": mc_pairs_twice,
        "mcPairsOnce": mc_pairs_once,
        "mcRcbTitlePct": float(rcb["Title %"]) * 100.0,
        "mcRcbPlayoffsPct": float(rcb["Playoffs %"]) * 100.0,
        "mcMiElo": float(mi["Rating 2027"]),
        "mcMiElo2026End": float(mi["Elo 2026 End"]),
        "mcMiTitlePct": float(mi["Title %"]) * 100.0,
        "mcMiOppAvgElo": _opp_avg("Mumbai Indians", r27_map),
        "mcMiOppAvgElo2026End": _opp_avg("Mumbai Indians", elo26_map),
        "mcPbksElo": float(pbks["Rating 2027"]),
        "mcPbksElo2026End": float(pbks["Elo 2026 End"]),
        "mcPbksTitlePct": float(pbks["Title %"]) * 100.0,
        "mcPbksOppAvgElo": _opp_avg("Punjab Kings", r27_map),
        "mcPbksOppAvgElo2026End": _opp_avg("Punjab Kings", elo26_map),
        "pred_2027_rows": len(pred),
        "pred_2027_path_rows": len(pred_path),
        "elo_season_rows": len(elo_season),
        "model_scorecard_rows": len(scorecard),
    }


# --------------------------------------------------------------------------- 3. what wins
def compute_what_wins() -> dict[str, Any]:
    """Compute season run-rate gap correlation, champions in top-2 gap, and match_factors win rates."""
    ts = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="team_season")
    mf = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="match_factors")
    dm = pd.read_parquet(PARQUET_DIR / "dim_match.parquet")

    corr = float(ts[["Run Rate Gap", "Season Win %"]].corr().iloc[0, 1])
    champions_top2 = int((ts[ts["Champion"] == True]["Gap Rank"] <= 2).sum())  # noqa: E712
    n_champions = int((ts["Champion"] == True).sum())  # noqa: E712

    n_total = int(len(dm))
    n_decided = int((~dm["is_no_result"]).sum())
    n_full_decided = int(((~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])).sum())

    def _mf_row(factor: str, era: str) -> pd.Series:
        return mf[(mf["Factor"] == factor) & (mf["Era"] == era)].iloc[0]

    bnd_all = _mf_row("Higher boundary %", "All seasons")
    six_pre = _mf_row("More sixes", "2008–22")
    six_imp = _mf_row("More sixes", "2023–26")
    four_pre = _mf_row("More fours", "2008–22")
    four_imp = _mf_row("More fours", "2023–26")

    return {
        "rrGapWinCorr": corr,
        "championsTopTwoGap": champions_top2,
        "nChampions": n_champions,
        "nTotalMatches": n_total,
        "nAllDecidedMatches": n_decided,
        "nFullLengthDecidedMatches": n_full_decided,
        "nBoundaryFactorMatches": int(bnd_all["Matches"]),
        "factorBoundaryWinPct": float(bnd_all["Win % With Edge"]) * 100.0,
        "factorSixesPrePct": float(six_pre["Win % With Edge"]) * 100.0,
        "factorSixesImpactPct": float(six_imp["Win % With Edge"]) * 100.0,
        "factorFoursPrePct": float(four_pre["Win % With Edge"]) * 100.0,
        "factorFoursImpactPct": float(four_imp["Win % With Edge"]) * 100.0,
    }


# --------------------------------------------------------------------------- 4. dismissals & DRS
def compute_dismissals_and_drs() -> dict[str, Any]:
    """Compute dismissal breakdowns from fact_deliveries and DRS statistics from fact_reviews."""
    fd = pd.read_parquet(
        PARQUET_DIR / "fact_deliveries.parquet",
        columns=["is_dismissal", "is_super_over", "batter_id", "player_out_id", "wicket_kind"],
    )
    fr = pd.read_parquet(PARQUET_DIR / "fact_reviews.parquet")
    dm = pd.read_parquet(PARQUET_DIR / "dim_match.parquet", columns=["match_id", "season_label", "match_date"])
    ds = _load_dim_season(dm)[["season_label", "season_year"]]

    dism = fd[(fd["is_dismissal"] == True) & (fd["is_super_over"] == False)]  # noqa: E712
    non_striker = dism[dism["player_out_id"] != dism["batter_id"]]
    ns_counts = non_striker["wicket_kind"].value_counts().to_dict()

    n_reviews = int(len(fr))
    n_overturned = int((fr["is_upheld"] == True).sum())  # noqa: E712
    overturned_pct = n_overturned / n_reviews * 100.0

    ump = fr.groupby("umpire_name").agg(total=("is_upheld", "count"), hits=("is_upheld", "sum"))
    ump20 = ump[ump["total"] >= 20].copy()
    ump20["pct"] = ump20["hits"] / ump20["total"] * 100.0
    contingency = np.column_stack([ump20["hits"].to_numpy(), (ump20["total"] - ump20["hits"]).to_numpy()])
    _, chi2_p, _, _ = stats.chi2_contingency(contingency)
    lowest_ump = ump20.sort_values("pct").iloc[0]

    # is_batting_review == True -> batter reviewed an Out call; False -> fielding team reviewed Not Out
    out_rev = fr[fr["is_batting_review"] == True]  # noqa: E712
    not_out_rev = fr[fr["is_batting_review"] == False]  # noqa: E712

    fr_yr = fr.merge(dm[["match_id", "season_label"]], on="match_id").merge(ds, on="season_label")
    drs_2018 = fr_yr[fr_yr["season_year"] == 2018]["is_upheld"].mean() * 100.0
    drs_2026 = fr_yr[fr_yr["season_year"] == 2026]["is_upheld"].mean() * 100.0

    return {
        "nDismissals": int(len(dism)),
        "nNonStrikerDismissals": int(len(non_striker)),
        "nNonStrikerRunOuts": int(ns_counts.get("run out", 0)),
        "nNonStrikerRetiredOut": int(ns_counts.get("retired out", 0)),
        "nDrsReviews": n_reviews,
        "nDrsOverturned": n_overturned,
        "drsOverturnedPct": overturned_pct,
        "drsUmpiresTwentyPlus": int(len(ump20)),
        "drsChiSquareP": float(chi2_p),
        "drsLowestUmpireName": str(lowest_ump.name),
        "drsLowestUmpireHits": int(lowest_ump["hits"]),
        "drsLowestUmpireTotal": int(lowest_ump["total"]),
        "drsLowestUmpirePct": float(lowest_ump["pct"]),
        "drsOutOverturnedPct": float(out_rev["is_upheld"].mean() * 100.0),
        "drsNotOutOverturnedPct": float(not_out_rev["is_upheld"].mean() * 100.0),
        "drsEighteenPct": float(drs_2018),
        "drsTwentySixPct": float(drs_2026),
    }


# --------------------------------------------------------------------------- 5. page figures
def compute_page_figures() -> dict[str, Any]:
    """Recompute page-specific metrics quoted in the report titles, cards, and subtitles."""
    fd = pd.read_parquet(PARQUET_DIR / "fact_deliveries.parquet")
    dm = pd.read_parquet(PARQUET_DIR / "dim_match.parquet")
    dp = pd.read_parquet(PARQUET_DIR / "dim_player.parquet")
    fa = pd.read_parquet(PARQUET_DIR / "fact_appearances.parquet")
    ds = _load_dim_season(dm)[["season_label", "season_year", "era_group"]]
    dv = _load_venue_map()[["venue_id", "Venue", "City"]]

    d = fd[fd["is_super_over"] == False].merge(dm[["match_id", "season_label"]], on="match_id").merge(ds, on="season_label")  # noqa: E712

    def _rr(sub: pd.DataFrame) -> float:
        return float(sub["runs_total"].sum() / sub["is_legal"].sum() * 6.0)

    def _econ(sub: pd.DataFrame) -> float:
        return float(sub["bowler_runs"].sum() / sub["is_legal"].sum() * 6.0)

    over1_2023 = _rr(d[(d["over_no"] == 0) & (d["season_year"] == 2023)])
    over1_2026 = _rr(d[(d["over_no"] == 0) & (d["season_year"] == 2026)])

    death_2023_plus = d[(d["over_no"] >= 15) & (d["season_year"] >= 2023)]
    death_league_econ = _econ(death_2023_plus)
    bumrah_id = dp.loc[dp["player_name"] == "JJ Bumrah", "player_id"].iloc[0]
    bumrah_death_econ = _econ(death_2023_plus[death_2023_plus["bowler_id"] == bumrah_id])

    kuldeep_id = dp.loc[dp["player_name"] == "Kuldeep Yadav", "player_id"].iloc[0]
    kuldeep_pp = d[(d["bowler_id"] == kuldeep_id) & (d["over_no"] <= 5) & (d["season_year"] >= 2023)]
    kuldeep_pp_econ = _econ(kuldeep_pp)

    # First-innings totals on comparable full-length matches (non-NR, non-DLS, non-reduced)
    fi = d[d["innings_no"] == 1].groupby("match_id")["runs_total"].sum().rename("fi")
    m_full = (
        dm.merge(ds, on="season_label")
        .merge(dv, on="venue_id")
        .join(fi, on="match_id")
    )
    valid = m_full[
        (~m_full["is_no_result"])
        & (~m_full["is_dls"])
        & (~m_full["is_reduced"])
        & m_full["fi"].notna()
    ].copy()

    valid23 = valid[valid["season_year"] >= 2023]
    chepauk_par = float(valid23.loc[valid23["Venue"] == "MA Chidambaram Stadium (Chepauk)", "fi"].mean())
    eden_par = float(valid23.loc[valid23["Venue"] == "Eden Gardens", "fi"].mean())

    impact_subs_count = int((fa["impact_sub_in"] == True).sum())  # noqa: E712

    afi = valid.groupby("season_year")["fi"].mean()
    pre_afi = afi[afi.index <= 2022]
    slope, intercept = np.polyfit(pre_afi.index.to_numpy(dtype=float), pre_afi.to_numpy(dtype=float), 1)
    trend_2026 = float(slope * 2026 + intercept)
    above_trend_2026 = float(afi.loc[2026] - trend_2026)

    v_pre = valid[valid["era_group"] == "2018–22"]
    v_imp = valid[valid["era_group"] == "2023–26 Impact Player"]
    band220_pre_pct = float((v_pre["fi"] >= 220).mean() * 100.0)
    band220_imp_pct = float((v_imp["fi"] >= 220).mean() * 100.0)

    c_pre_200_219 = v_pre[(v_pre["fi"] >= 200) & (v_pre["fi"] < 220)]
    c_imp_200_219 = v_imp[(v_imp["fi"] >= 200) & (v_imp["fi"] < 220)]
    chase200_pre_pct = float((c_pre_200_219["winner_id"] == c_pre_200_219["chase_team_id"]).mean() * 100.0)
    chase200_imp_pct = float((c_imp_200_219["winner_id"] == c_imp_200_219["chase_team_id"]).mean() * 100.0)

    return {
        "overOneRunsTwoThree": over1_2023,
        "overOneRunsTwoSix": over1_2026,
        "deathLeagueEconTwoThreePlus": death_league_econ,
        "bumrahDeathEconTwoThreePlus": bumrah_death_econ,
        "chepaukPar": chepauk_par,
        "edenPar": eden_par,
        "kuldeepPpEcon": kuldeep_pp_econ,
        "impactSubsCount": impact_subs_count,
        "aboveTrendTwoSix": above_trend_2026,
        "bandTwoTwentyPrePct": band220_pre_pct,
        "bandTwoTwentyImpactPct": band220_imp_pct,
        "chaseTwoHundredPrePct": chase200_pre_pct,
        "chaseTwoHundredImpactPct": chase200_imp_pct,
    }


# --------------------------------------------------------------------------- 6. claims & issues
def _parse_relationships() -> list[dict[str, Any]]:
    txt = _read_text(LAB_SM_DEF / "relationships.tmdl")
    rels: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in txt.splitlines():
        m_rel = re.match(r"^relationship\s+(\S+)", line)
        if m_rel:
            if cur is not None:
                rels.append(cur)
            cur = {"name": m_rel.group(1), "isActive": True, "fromColumn": "", "toColumn": ""}
        elif cur is not None:
            s = line.strip()
            if s.startswith("isActive:"):
                cur["isActive"] = s.split(":", 1)[1].strip().lower() != "false"
            elif s.startswith("fromColumn:"):
                cur["fromColumn"] = s.split(":", 1)[1].strip()
            elif s.startswith("toColumn:"):
                cur["toColumn"] = s.split(":", 1)[1].strip()
    if cur is not None:
        rels.append(cur)
    return rels


def _extract_filter_conditions(vj: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for f in vj.get("filterConfig", {}).get("filters", []):
        fld = f.get("field", {})
        if "Column" in fld:
            prop = f"{fld['Column']['Expression']['SourceRef']['Entity']}[{fld['Column']['Property']}]"
        elif "Measure" in fld:
            prop = f"[{fld['Measure']['Property']}]"
        else:
            prop = str(fld)
        where = f.get("filter", {}).get("Where", [])
        if not where:
            out.append(f"{prop} (empty)")
            continue
        for w in where:
            cond = w.get("Condition", {})
            if "Comparison" in cond:
                cmp = cond["Comparison"]
                kind = {0: "=", 1: ">", 2: ">=", 3: "<", 4: "<="}.get(cmp.get("ComparisonKind"), str(cmp.get("ComparisonKind")))
                val = cmp.get("Right", {}).get("Literal", {}).get("Value", "")
                out.append(f"{prop} {kind} {val}")
            elif "In" in cond:
                vals = [v[0].get("Literal", {}).get("Value", "") for v in cond["In"].get("Values", []) if v]
                out.append(f"{prop} IN {vals}")
            else:
                out.append(f"{prop} {cond}")
    return out


def verify_claims_and_issues() -> tuple[dict[str, tuple[str, str]], list[dict[str, Any]]]:
    """Verify Claims 1-7 and Issues 11-12 from data, TMDL, and PBIR definitions."""
    mf = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="match_factors")
    ts = pd.read_excel(MODEL_EXTRAS_XLSX, sheet_name="team_season")
    dm = pd.read_parquet(PARQUET_DIR / "dim_match.parquet")
    fb = pd.read_parquet(PARQUET_DIR / "fact_batting_innings.parquet", columns=["is_super_over"])
    ds = _load_dim_season(dm)[["season_label", "season_year"]]
    dv = _load_venue_map()[["venue_id", "Venue", "City"]]
    dm_full = dm.merge(ds, on="season_label").merge(dv, on="venue_id")

    claims_records: list[dict[str, Any]] = []

    # Claim 1: match_factors per-factor counts
    pp_wk = int(mf[(mf["Factor"] == "Fewer powerplay wickets") & (mf["Era"] == "All seasons")]["Matches"].iloc[0])
    mid_wk = int(mf[(mf["Factor"] == "Fewer middle-overs wickets") & (mf["Era"] == "All seasons")]["Matches"].iloc[0])
    death_rr = int(mf[(mf["Factor"] == "Higher death-overs run rate") & (mf["Era"] == "All seasons")]["Matches"].iloc[0])
    c1_held = (pp_wk == 913 and mid_wk == 939 and death_rr == 1111)
    claims_records.append({
        "id": "Claim 1",
        "claim": "match_factors non-tied counts: 913 PP wickets, 939 middle wickets, 1,111 death RR",
        "computed": f"PP wickets={pp_wk}, middle wickets={mid_wk}, death RR={death_rr}",
        "status": "HELD" if c1_held else "DROPPED",
        "detail": "Tied match values are excluded per match_factors valid=(a != b) filter.",
    })

    # Claim 2: mean within-season correlation
    corr_for = float(ts.groupby("season_year").apply(lambda g: g["Run Rate For"].corr(g["Season Win %"]), include_groups=False).mean())
    corr_against = float(ts.groupby("season_year").apply(lambda g: g["Run Rate Against"].corr(g["Season Win %"]), include_groups=False).mean())
    c2_held = (abs(corr_for - 0.462) < 0.002) and (abs(corr_against - (-0.408)) < 0.002)
    claims_records.append({
        "id": "Claim 2",
        "claim": "Mean within-season correlation with Win %: +0.462 (RR For) / -0.408 (RR Against)",
        "computed": f"For={corr_for:.3f}, Against={corr_against:.3f}",
        "status": "HELD" if c2_held else "DROPPED",
        "detail": "Computed across all 19 seasons in team_season.",
    })

    # Claim 3: Jaipur chase rate vs league rate
    non_dls_dec = dm_full[(~dm_full["is_no_result"]) & (~dm_full["is_dls"])]
    jaipur = non_dls_dec[non_dls_dec["City"] == "Jaipur"]
    j_k = int((jaipur["winner_id"] == jaipur["chase_team_id"]).sum())
    j_n = int(len(jaipur))
    l_k = int((non_dls_dec["winner_id"] == non_dls_dec["chase_team_id"]).sum())
    l_n = int(len(non_dls_dec))
    j_pct = j_k / j_n * 100.0
    l_pct = l_k / l_n * 100.0
    p_binom = float(stats.binomtest(j_k, j_n, l_k / l_n).pvalue)
    _, p_chi2_nocorr, _, _ = stats.chi2_contingency([[j_k, j_n - j_k], [l_k - j_k, (l_n - j_n) - (l_k - j_k)]], correction=False)
    _, p_chi2_yates, _, _ = stats.chi2_contingency([[j_k, j_n - j_k], [l_k - j_k, (l_n - j_n) - (l_k - j_k)]], correction=True)
    _, p_fisher = stats.fisher_exact([[j_k, j_n - j_k], [l_k - j_k, (l_n - j_n) - (l_k - j_k)]])
    c3_held = (round(j_pct, 1) == 65.7 and round(l_pct, 1) == 54.2 and p_binom > 0.05)
    claims_records.append({
        "id": "Claim 3",
        "claim": "Jaipur 65.7% chase win rate is not significantly above 54.2% league rate (p ≈ 0.066)",
        "computed": f"Jaipur {j_k}/{j_n} ({j_pct:.1f}%) vs League {l_k}/{l_n} ({l_pct:.1f}%), binom p={p_binom:.4f}",
        "status": "HELD" if c3_held else "DROPPED",
        "detail": (
            f"Denominator: non-NR, non-DLS matches. Exact binomial p={p_binom:.4f}; "
            f"Yates chi2 p={p_chi2_yates:.4f}; Fisher p={p_fisher:.4f}; unadjusted chi2 p={p_chi2_nocorr:.4f}."
        ),
    })

    # Claim 4: Page 6 filters & Mullanpur match count
    p6_dir = LAB_REP_DEF / "pages" / "a737cf41ead1abeb5e56" / "visuals"
    p6_filters: dict[str, list[str]] = {}
    for vdir in sorted(p6_dir.iterdir()):
        vj = _read_json(vdir / "visual.json")
        vtype = vj.get("visual", {}).get("visualType", "")
        if vtype in ("clusteredBarChart", "scatterChart", "pivotTable"):
            p6_filters[f"{vtype} ({vdir.name})"] = _extract_filter_conditions(vj)
    mullanpur = dm_full[dm_full["Venue"].str.contains("Mullanpur", na=False)]
    mul_all = int(len(mullanpur))
    mul_recent = int((mullanpur["season_year"] >= 2023).sum())
    bar_ok = any("[Matches] >= 12L" in cond for k, v in p6_filters.items() if k.startswith("clusteredBarChart") for cond in v) and any(
        "dim_season[season_year] >= 2023L" in cond for k, v in p6_filters.items() if k.startswith("clusteredBarChart") for cond in v
    )
    scatter_ok = any("[Matches] >= 20L" in cond for k, v in p6_filters.items() if k.startswith("scatterChart") for cond in v)
    pivot_ok = any("[Matches] >= 20L" in cond for k, v in p6_filters.items() if k.startswith("pivotTable") for cond in v)
    c4_held = bar_ok and scatter_ok and pivot_ok and (mul_recent >= 12) and (mul_all < 20)
    claims_records.append({
        "id": "Claim 4",
        "claim": "Page 6 bar chart uses Matches>=12 (2023+), scatter/heatmap use Matches>=20; clicking Mullanpur blanks them",
        "computed": f"Mullanpur all={mul_all}, 2023+={mul_recent}; filters={p6_filters}",
        "status": "HELD" if c4_held else "DROPPED",
        "detail": f"Mullanpur has {mul_recent} matches (>=12 so shown in bar, <20 so excluded/blanked in scatter & pivot heatmap).",
    })

    # Claim 5: Toss & chase denominators on pages 4 and 5
    dec_all = dm[~dm["is_no_result"]]
    dec_full = dm[(~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])]
    toss_all_pct = float((dec_all["toss_winner_id"] == dec_all["winner_id"]).mean() * 100.0)
    toss_full_pct = float((dec_full["toss_winner_id"] == dec_full["winner_id"]).mean() * 100.0)
    chase_nodls_pct = float((non_dls_dec["chase_team_id"] == non_dls_dec["winner_id"]).mean() * 100.0)
    chase_full_pct = float((dec_full["chase_team_id"] == dec_full["winner_id"]).mean() * 100.0)
    c5_held = (
        round(toss_all_pct, 1) == 51.4
        and round(toss_full_pct, 1) == 51.3
        and round(chase_nodls_pct, 1) == 54.2
        and round(chase_full_pct, 1) == 54.3
    )
    claims_records.append({
        "id": "Claim 5",
        "claim": "Different denominators for toss (51.4% vs 51.3%) and chase (54.2% vs 54.3%) win %",
        "computed": (
            f"Toss all-decided={toss_all_pct:.1f}% ({len(dec_all)}), full-length={toss_full_pct:.1f}% ({len(dec_full)}); "
            f"Chase non-DLS={chase_nodls_pct:.1f}% ({len(non_dls_dec)}), full-length={chase_full_pct:.1f}% ({len(dec_full)})"
        ),
        "status": "HELD" if c5_held else "DROPPED",
        "detail": "_Measures[Toss Winner Win %] uses all decided; [Chasing Win %] excludes DLS; match_factors excludes DLS and reduced-overs.",
    })

    # Claim 6: 85 super-over rows in fact_batting_innings
    so_bat_rows = int((fb["is_super_over"] == True).sum())  # noqa: E712
    claims_records.append({
        "id": "Claim 6",
        "claim": "85 super-over rows in fact_batting_innings",
        "computed": f"{so_bat_rows} rows",
        "status": "HELD" if so_bat_rows == 85 else "DROPPED",
        "detail": "Filtered out by [Innings Batted], [Fifties], [Hundreds], [Highest Score] via is_super_over = FALSE().",
    })

    # Claim 7: summarizeBy: sum on non-dimension numeric columns
    sum_cols: list[str] = []
    none_order_cols: list[str] = []
    for tmdl in sorted((LAB_SM_DEF / "tables").glob("*.tmdl")):
        tname = tmdl.stem
        txt = _read_text(tmdl)
        col = dtype = sby = None
        for line in txt.splitlines():
            m_col = re.match(r"^\tcolumn\s+(.+)$", line)
            if m_col:
                if col is not None:
                    if sby == "sum":
                        sum_cols.append(f"{tname}.{col}")
                    elif sby == "none" and col.endswith("Order"):
                        none_order_cols.append(f"{tname}.{col}")
                col = m_col.group(1).strip("'\"")
                dtype = sby = None
            elif col is not None:
                m_dt = re.match(r"^\t\tdataType:\s*(\S+)", line)
                if m_dt:
                    dtype = m_dt.group(1)
                m_sb = re.match(r"^\t\tsummarizeBy:\s*(\S+)", line)
                if m_sb:
                    sby = m_sb.group(1)
        if col is not None:
            if sby == "sum":
                sum_cols.append(f"{tname}.{col}")
            elif sby == "none" and col.endswith("Order"):
                none_order_cols.append(f"{tname}.{col}")
    n_sum_cols = len(sum_cols)
    dim_sum_cols = [c for c in sum_cols if c.startswith("dim_") or c.startswith("_Measures")]
    non_dim_none_order = [c for c in none_order_cols if not c.startswith("dim_")]
    claims_records.append({
        "id": "Claim 7",
        "claim": "summarizeBy: sum left on non-dimension numeric columns (while 3 order columns are none)",
        "computed": f"{n_sum_cols} columns with summarizeBy: sum (dim_* sum={len(dim_sum_cols)}); non-dim order cols set to none={non_dim_none_order}",
        "status": "HELD" if (n_sum_cols > 0 and len(dim_sum_cols) == 0 and len(non_dim_none_order) == 3) else "DROPPED",
        "detail": f"First 10 sum cols: {sum_cols[:10]}",
    })

    # Issue 11: Page 7 team_season only linked to dim_season, not dim_team
    rels = _parse_relationships()
    ts_rels = [r for r in rels if r["fromColumn"].startswith("team_season.") or r["toColumn"].startswith("team_season.")]
    p7_dir = LAB_REP_DEF / "pages" / "ef9ac0e3026c200fcf58" / "visuals"
    p7_visuals: dict[str, str] = {}
    for vdir in sorted(p7_dir.iterdir()):
        vj = _read_json(vdir / "visual.json")
        vt = vj.get("visual", {}).get("visualType", "")
        if vt in ("treemap", "pivotTable", "scatterChart", "card"):
            qs = vj.get("visual", {}).get("query", {}).get("queryState", {})
            refs = [p.get("queryRef", "") for rd in qs.values() for p in rd.get("projections", [])]
            p7_visuals[f"{vt} ({vdir.name})"] = ", ".join(refs)
    only_season_rel = (
        len(ts_rels) == 1
        and ts_rels[0]["fromColumn"] == "team_season.season_year"
        and ts_rels[0]["toColumn"] == "dim_season.season_year"
    )
    claims_records.append({
        "id": "Issue 11",
        "claim": "Page 7: team_season relates only to dim_season (not dim_team), so clicking a franchise does not filter scatter or r=0.76 card",
        "computed": f"team_season rels={ts_rels}; Page 7 visuals={p7_visuals}",
        "status": "HELD" if only_season_rel else "DROPPED",
        "detail": "Treemap and pivotTable use dim_team[Franchise], while scatterChart and Gap Win Correlation card use team_season.",
    })

    # Issue 12: Page 1 Factor Win % on disconnected match_factors ignores Season slicer
    measures_txt = _read_text(LAB_SM_DEF / "tables" / "_Measures.tmdl")
    m_fw = re.search(r"measure 'Factor Win %'\s*=\s*(.+)", measures_txt)
    fw_expr = m_fw.group(1).strip() if m_fw else ""
    mf_rels = [r for r in rels if r["fromColumn"].startswith("match_factors.") or r["toColumn"].startswith("match_factors.")]
    p1_card = _read_json(LAB_REP_DEF / "pages" / "304b78e242586b9c2bd8" / "visuals" / "b0131cac66e0ad278811" / "visual.json")
    p1_card_filters = _extract_filter_conditions(p1_card)
    c12_held = ("match_factors[Win % With Edge]" in fw_expr) and (len(mf_rels) == 0) and any("Higher boundary %" in x for x in p1_card_filters)
    claims_records.append({
        "id": "Issue 12",
        "claim": "Page 1: Factor Win % uses disconnected match_factors and stays at 84.8% when Season slicer moves",
        "computed": f"Factor Win % = `{fw_expr}`; match_factors rels={len(mf_rels)}; card filters={p1_card_filters}",
        "status": "HELD" if c12_held else "DROPPED",
        "detail": "match_factors has no relationship to dim_season, so dim_season[season_year] slicer cannot propagate to Factor Win %.",
    })

    claims_macros: dict[str, tuple[str, str]] = {
        "claimPpWicketsMatches": (f"{pp_wk:,}", "data/export/model_extras.xlsx[match_factors]"),
        "claimMidWicketsMatches": (f"{mid_wk:,}", "data/export/model_extras.xlsx[match_factors]"),
        "claimDeathRrMatches": (f"{death_rr:,}", "data/export/model_extras.xlsx[match_factors]"),
        "claimWithinSeasonCorrFor": (f"{corr_for:.3f}", "data/export/model_extras.xlsx[team_season]"),
        "claimWithinSeasonCorrAgainst": (f"{corr_against:.3f}", "data/export/model_extras.xlsx[team_season]"),
        "claimJaipurChasePct": (f"{j_pct:.1f}%", "data/processed/tables/dim_match.parquet"),
        "claimLeagueChasePct": (f"{l_pct:.1f}%", "data/processed/tables/dim_match.parquet"),
        "claimJaipurChaseP": (f"{p_binom:.3f}", "data/processed/tables/dim_match.parquet"),
        "claimMullanpurAllMatches": (f"{mul_all:,}", "data/processed/tables/dim_match.parquet"),
        "claimMullanpurRecentMatches": (f"{mul_recent:,}", "data/processed/tables/dim_match.parquet"),
        "claimTossWinPctAll": (f"{toss_all_pct:.1f}%", "data/processed/tables/dim_match.parquet"),
        "claimTossWinPctFull": (f"{toss_full_pct:.1f}%", "data/processed/tables/dim_match.parquet"),
        "claimChaseWinPctNoDls": (f"{chase_nodls_pct:.1f}%", "data/processed/tables/dim_match.parquet"),
        "claimChaseWinPctFull": (f"{chase_full_pct:.1f}%", "data/processed/tables/dim_match.parquet"),
        "claimSuperOverBatRows": (f"{so_bat_rows:,}", "data/processed/tables/fact_batting_innings.parquet"),
        "nSummarizeBySumCols": (f"{n_sum_cols:,}", "SemanticModel/definition/tables/*.tmdl"),
    }
    return claims_macros, claims_records


# --------------------------------------------------------------------------- 7. compute_all
def compute_all() -> tuple[dict[str, tuple[str, str]], list[str], list[dict[str, Any]]]:
    """Compute all non-structural macros, validate against spec values, and verify all claims.

    Returns (macros, warnings, claims_records) where:
      - macros maps exact MACROS.txt names to (formatted_value_str, source_str)
        (percentage strings keep '%' as plain text; LaTeX writers should escape '%').
      - warnings lists any discrepancy between computed values and spec values.
      - claims_records lists verification dicts for Claims 1-7 and Issues 11-12.
    """
    warnings: list[str] = []

    t = compute_table_rows()
    f = compute_forecast_and_elo()
    w = compute_what_wins()
    d = compute_dismissals_and_drs()
    p = compute_page_figures()
    claims_macros, claims_records = verify_claims_and_issues()

    for mismatch in t["parquet_mismatches"]:
        warnings.append(f"WARNING: parquet/xlsx row count mismatch: {mismatch}")

    # Validate against spec expectations without altering computed outputs
    _check_spec(warnings, "raw_teams", t["raw_teams"], 19)
    _check_spec(warnings, "franchises", t["franchises"], 15)
    _check_spec(warnings, "raw_venues", t["raw_venues"], 41)
    _check_spec(warnings, "clean_venues", t["clean_venues"], 36)
    _check_spec(warnings, "seasons", t["seasons"], 19)
    _check_spec(warnings, "dim_date_rows", t["dim_date_rows"], 6940)
    _check_spec(warnings, "dim_phase_rows", t["dim_phase_rows"], 20)
    _check_spec(warnings, "pq_team_innings_rows", t["pq_team_innings_rows"], t["xlsx_sheets"]["fact_team_innings"])

    _check_spec(warnings, "eloK", f["eloK"], 6)
    _check_spec(warnings, "eloRegressPct", f["eloRegressPct"], 5.0, tol=1e-6)
    _check_spec(warnings, "eloSigma", f["eloSigma"], 11.4, tol=1e-6)
    _check_spec(warnings, "mcSims", f["mcSims"], 20000)
    _check_spec(warnings, "eloTrainMatches", f["eloTrainMatches"], 814)
    _check_spec(warnings, "eloTestMatches", f["eloTestMatches"], 362)
    _check_spec(warnings, "eloTestAccPct", round(f["eloTestAccPct"], 1), 48.9, tol=0.05)
    _check_spec(warnings, "eloTestLogLoss", round(f["eloTestLogLoss"], 3), 0.701, tol=0.001)
    _check_spec(warnings, "eloCoinLogLoss", round(f["eloCoinLogLoss"], 3), 0.693, tol=0.001)
    _check_spec(warnings, "mcRcbTitlePct", round(f["mcRcbTitlePct"], 1), 16.5, tol=0.05)
    _check_spec(warnings, "mcRcbPlayoffsPct", round(f["mcRcbPlayoffsPct"], 1), 53.2, tol=0.05)
    _check_spec(warnings, "mcMiElo", round(f["mcMiElo"], 1), 1494.0, tol=0.05)
    _check_spec(warnings, "mcMiTitlePct", round(f["mcMiTitlePct"], 2), 7.57, tol=0.01)
    _check_spec(warnings, "mcPbksElo", round(f["mcPbksElo"], 1), 1493.8, tol=0.05)
    _check_spec(warnings, "mcPbksTitlePct", round(f["mcPbksTitlePct"], 2), 7.98, tol=0.01)
    _check_spec(warnings, "mcLeagueMatches", f["mcLeagueMatches"], 70)
    _check_spec(warnings, "mcPairsTwice", f["mcPairsTwice"], 25)
    _check_spec(warnings, "mcPairsOnce", f["mcPairsOnce"], 20)
    _check_spec(warnings, "mcMiOppAvgElo", round(f["mcMiOppAvgElo"], 1), 1506.5, tol=0.05)
    _check_spec(warnings, "mcPbksOppAvgElo", round(f["mcPbksOppAvgElo"], 1), 1504.5, tol=0.05)

    _check_spec(warnings, "rrGapWinCorr", round(w["rrGapWinCorr"], 2), 0.76, tol=0.005)
    _check_spec(warnings, "championsTopTwoGap", w["championsTopTwoGap"], 16)
    _check_spec(warnings, "nChampions", w["nChampions"], 19)
    _check_spec(warnings, "nAllDecidedMatches", w["nAllDecidedMatches"], 1234)
    _check_spec(warnings, "nFullLengthDecidedMatches", w["nFullLengthDecidedMatches"], 1201)
    _check_spec(warnings, "nBoundaryFactorMatches", w["nBoundaryFactorMatches"], 1149)
    _check_spec(warnings, "factorBoundaryWinPct", round(w["factorBoundaryWinPct"], 1), 84.8, tol=0.05)

    _check_spec(warnings, "nDismissals", d["nDismissals"], 14655)
    _check_spec(warnings, "nNonStrikerDismissals", d["nNonStrikerDismissals"], 567)
    _check_spec(warnings, "nNonStrikerRunOuts", d["nNonStrikerRunOuts"], 563)
    _check_spec(warnings, "nNonStrikerRetiredOut", d["nNonStrikerRetiredOut"], 4)
    _check_spec(warnings, "nDrsReviews", d["nDrsReviews"], 990)
    _check_spec(warnings, "nDrsOverturned", d["nDrsOverturned"], 293)
    _check_spec(warnings, "drsOverturnedPct", round(d["drsOverturnedPct"], 1), 29.6, tol=0.05)
    _check_spec(warnings, "drsUmpiresTwentyPlus", d["drsUmpiresTwentyPlus"], 20)
    _check_spec(warnings, "drsChiSquareP", round(d["drsChiSquareP"], 2), 0.21, tol=0.01)
    _check_spec(warnings, "drsLowestUmpireHits", d["drsLowestUmpireHits"], 5)
    _check_spec(warnings, "drsLowestUmpireTotal", d["drsLowestUmpireTotal"], 34)
    _check_spec(warnings, "drsLowestUmpirePct", round(d["drsLowestUmpirePct"], 1), 14.7, tol=0.05)
    _check_spec(warnings, "drsOutOverturnedPct", round(d["drsOutOverturnedPct"], 1), 39.2, tol=0.05)
    _check_spec(warnings, "drsNotOutOverturnedPct", round(d["drsNotOutOverturnedPct"], 1), 23.8, tol=0.05)
    _check_spec(warnings, "drsEighteenPct", round(d["drsEighteenPct"], 1), 35.7, tol=0.05)
    _check_spec(warnings, "drsTwentySixPct", round(d["drsTwentySixPct"], 1), 16.9, tol=0.05)

    _check_spec(warnings, "overOneRunsTwoThree", round(p["overOneRunsTwoThree"], 2), 6.10, tol=0.005)
    _check_spec(warnings, "overOneRunsTwoSix", round(p["overOneRunsTwoSix"], 2), 8.98, tol=0.005)
    _check_spec(warnings, "deathLeagueEconTwoThreePlus", round(p["deathLeagueEconTwoThreePlus"], 2), 10.70, tol=0.005)
    _check_spec(warnings, "bumrahDeathEconTwoThreePlus", round(p["bumrahDeathEconTwoThreePlus"], 1), 7.1, tol=0.05)
    _check_spec(warnings, "chepaukPar", round(p["chepaukPar"]), 173)
    _check_spec(warnings, "edenPar", round(p["edenPar"]), 197)
    _check_spec(warnings, "kuldeepPpEcon", round(p["kuldeepPpEcon"], 2), 20.00, tol=0.005)
    _check_spec(warnings, "impactSubsCount", p["impactSubsCount"], 557)
    _check_spec(warnings, "aboveTrendTwoSix", round(p["aboveTrendTwoSix"], 1), 22.7, tol=0.05)
    _check_spec(warnings, "bandTwoTwentyPrePct", round(p["bandTwoTwentyPrePct"]), 3)
    _check_spec(warnings, "bandTwoTwentyImpactPct", round(p["bandTwoTwentyImpactPct"]), 20)
    _check_spec(warnings, "chaseTwoHundredPrePct", round(p["chaseTwoHundredPrePct"]), 16)
    _check_spec(warnings, "chaseTwoHundredImpactPct", round(p["chaseTwoHundredImpactPct"]), 40)

    for rec in claims_records:
        if rec["status"] != "HELD":
            warnings.append(f"WARNING: {rec['id']} status is {rec['status']}: {rec['computed']}")

    xs = t["xlsx_sheets"]
    macros: dict[str, tuple[str, str]] = {
        # --- Table row counts and starter kit ---
        "kitSizeMB": (f"{t['kit_mb']:.1f}", "data/export/*.xlsx"),
        "nRawTeams": (f"{t['raw_teams']:,}", "data/export/dim_team.xlsx"),
        "nFranchises": (f"{t['franchises']:,}", "data/export/map_franchise.xlsx"),
        "nRawVenues": (f"{t['raw_venues']:,}", "data/export/dim_venue.xlsx"),
        "nCleanVenues": (f"{t['clean_venues']:,}", "data/export/map_venue.xlsx"),
        "nSeasons": (f"{t['seasons']:,}", "data/export/dim_match.xlsx"),
        "rowsDimMatch": (f"{xs['dim_match']:,}", "data/export/dim_match.xlsx"),
        "rowsDimPlayer": (f"{xs['dim_player']:,}", "data/export/dim_player.xlsx"),
        "rowsDimTeam": (f"{xs['dim_team']:,}", "data/export/dim_team.xlsx"),
        "rowsDimVenue": (f"{xs['dim_venue']:,}", "data/export/dim_venue.xlsx"),
        "rowsDimSeason": (f"{t['dim_season_rows']:,}", "data/export/dim_match.xlsx"),
        "rowsDimPhase": (f"{t['dim_phase_rows']:,}", "SemanticModel/definition/tables/dim_phase.tmdl"),
        "rowsDimDate": (f"{t['dim_date_rows']:,}", "SemanticModel/definition/tables/dim_date.tmdl"),
        "rowsDimWicketKind": (f"{xs['dim_wicket_kind']:,}", "data/export/dim_wicket_kind.xlsx"),
        "rowsDimBattingPosition": (f"{xs['dim_batting_position']:,}", "data/export/dim_batting_position.xlsx"),
        "rowsDimOpponent": (f"{xs['model_extras[dim_opponent]']:,}", "data/export/model_extras.xlsx[dim_opponent]"),
        "rowsDimScoreBand": (f"{xs['model_extras[dim_score_band]']:,}", "data/export/model_extras.xlsx[dim_score_band]"),
        "rowsFactDeliveries": (f"{xs['fact_deliveries']:,}", "data/export/fact_deliveries.xlsx"),
        "rowsFactTeamInnings": (f"{xs['fact_team_innings']:,}", "data/export/fact_team_innings.xlsx"),
        "rowsFactBattingInnings": (f"{xs['fact_batting_innings']:,}", "data/export/fact_batting_innings.xlsx"),
        "rowsFactBowlingInnings": (f"{xs['fact_bowling_innings']:,}", "data/export/fact_bowling_innings.xlsx"),
        "rowsFactAppearances": (f"{xs['fact_appearances']:,}", "data/export/fact_appearances.xlsx"),
        "rowsFactFielding": (f"{xs['fact_fielding']:,}", "data/export/fact_fielding.xlsx"),
        "rowsFactReviews": (f"{xs['fact_reviews']:,}", "data/export/fact_reviews.xlsx"),
        "rowsPredTwoSeven": (f"{xs['model_extras[pred_2027]']:,}", "data/export/model_extras.xlsx[pred_2027]"),
        "rowsPredPath": (f"{xs['model_extras[pred_2027_path]']:,}", "data/export/model_extras.xlsx[pred_2027_path]"),
        "rowsEloSeason": (f"{xs['model_extras[elo_season]']:,}", "data/export/model_extras.xlsx[elo_season]"),
        "rowsModelScorecard": (f"{xs['model_extras[model_scorecard]']:,}", "data/export/model_extras.xlsx[model_scorecard]"),
        "rowsMatchFactors": (f"{xs['model_extras[match_factors]']:,}", "data/export/model_extras.xlsx[match_factors]"),
        "rowsTeamSeason": (f"{xs['model_extras[team_season]']:,}", "data/export/model_extras.xlsx[team_season]"),
        "rowsMeasures": (f"{t['measures_rows']:,}", "SemanticModel/definition/tables/_Measures.tmdl"),
        "rowsMapFranchise": (f"{xs['map_franchise']:,}", "data/export/map_franchise.xlsx"),
        "rowsMapVenue": (f"{xs['map_venue']:,}", "data/export/map_venue.xlsx"),
        "rowsPqTeamInnings": (f"{t['pq_team_innings_rows']:,}", "data/processed/tables/fact_deliveries.parquet"),
        # --- 2027 Forecast and Elo ---
        "eloK": (f"{f['eloK']}", "data/export/model_extras_summary.json"),
        "eloRegressPct": (f"{f['eloRegressPct']:.0f}%", "data/export/model_extras_summary.json"),
        "eloSigma": (f"{f['eloSigma']:.1f}", "data/export/model_extras_summary.json"),
        "eloTrainMatches": (f"{f['eloTrainMatches']:,}", "data/export/model_extras_summary.json"),
        "eloTrainAccPct": (f"{f['eloTrainAccPct']:.1f}%", "data/export/model_extras_summary.json"),
        "eloTrainLogLoss": (f"{f['eloTrainLogLoss']:.3f}", "data/export/model_extras_summary.json"),
        "eloTestMatches": (f"{f['eloTestMatches']:,}", "data/export/model_extras_summary.json"),
        "eloTestAccPct": (f"{f['eloTestAccPct']:.1f}%", "data/export/model_extras_summary.json"),
        "eloTestLogLoss": (f"{f['eloTestLogLoss']:.3f}", "data/export/model_extras_summary.json"),
        "eloCoinLogLoss": (f"{f['eloCoinLogLoss']:.3f}", "data/export/model_extras_summary.json"),
        "mcSims": (f"{f['mcSims']:,}", "data/export/model_extras_summary.json"),
        "mcLeagueMatches": (f"{f['mcLeagueMatches']:,}", "data/processed/tables/dim_match.parquet"),
        "mcPairsTwice": (f"{f['mcPairsTwice']:,}", "data/processed/tables/dim_match.parquet"),
        "mcPairsOnce": (f"{f['mcPairsOnce']:,}", "data/processed/tables/dim_match.parquet"),
        "mcRcbTitlePct": (f"{f['mcRcbTitlePct']:.1f}%", "data/export/model_extras.xlsx[pred_2027]"),
        "mcRcbPlayoffsPct": (f"{f['mcRcbPlayoffsPct']:.1f}%", "data/export/model_extras.xlsx[pred_2027]"),
        "mcMiElo": (f"{f['mcMiElo']:.1f}", "data/export/model_extras.xlsx[pred_2027]"),
        "mcMiTitlePct": (f"{f['mcMiTitlePct']:.2f}%", "data/export/model_extras.xlsx[pred_2027]"),
        "mcMiOppAvgElo": (f"{f['mcMiOppAvgElo']:.1f}", "data/export/model_extras.xlsx + dim_match"),
        "mcPbksElo": (f"{f['mcPbksElo']:.1f}", "data/export/model_extras.xlsx[pred_2027]"),
        "mcPbksTitlePct": (f"{f['mcPbksTitlePct']:.2f}%", "data/export/model_extras.xlsx[pred_2027]"),
        "mcPbksOppAvgElo": (f"{f['mcPbksOppAvgElo']:.1f}", "data/export/model_extras.xlsx + dim_match"),
        # --- What wins and season dominance ---
        "rrGapWinCorr": (f"{w['rrGapWinCorr']:.2f}", "data/export/model_extras.xlsx[team_season]"),
        "championsTopTwoGap": (f"{w['championsTopTwoGap']}", "data/export/model_extras.xlsx[team_season]"),
        "nChampions": (f"{w['nChampions']}", "data/export/model_extras.xlsx[team_season]"),
        "nTotalMatches": (f"{w['nTotalMatches']:,}", "data/processed/tables/dim_match.parquet"),
        "nAllDecidedMatches": (f"{w['nAllDecidedMatches']:,}", "data/processed/tables/dim_match.parquet"),
        "nFullLengthDecidedMatches": (f"{w['nFullLengthDecidedMatches']:,}", "data/processed/tables/dim_match.parquet"),
        "nBoundaryFactorMatches": (f"{w['nBoundaryFactorMatches']:,}", "data/export/model_extras.xlsx[match_factors]"),
        "factorBoundaryWinPct": (f"{w['factorBoundaryWinPct']:.1f}%", "data/export/model_extras.xlsx[match_factors]"),
        "factorSixesPrePct": (f"{w['factorSixesPrePct']:.1f}%", "data/export/model_extras.xlsx[match_factors]"),
        "factorSixesImpactPct": (f"{w['factorSixesImpactPct']:.1f}%", "data/export/model_extras.xlsx[match_factors]"),
        "factorFoursPrePct": (f"{w['factorFoursPrePct']:.1f}%", "data/export/model_extras.xlsx[match_factors]"),
        "factorFoursImpactPct": (f"{w['factorFoursImpactPct']:.1f}%", "data/export/model_extras.xlsx[match_factors]"),
        # --- Dismissals and DRS ---
        "nDismissals": (f"{d['nDismissals']:,}", "data/processed/tables/fact_deliveries.parquet"),
        "nNonStrikerDismissals": (f"{d['nNonStrikerDismissals']:,}", "data/processed/tables/fact_deliveries.parquet"),
        "nNonStrikerRunOuts": (f"{d['nNonStrikerRunOuts']:,}", "data/processed/tables/fact_deliveries.parquet"),
        "nNonStrikerRetiredOut": (f"{d['nNonStrikerRetiredOut']:,}", "data/processed/tables/fact_deliveries.parquet"),
        "nDrsReviews": (f"{d['nDrsReviews']:,}", "data/processed/tables/fact_reviews.parquet"),
        "nDrsOverturned": (f"{d['nDrsOverturned']:,}", "data/processed/tables/fact_reviews.parquet"),
        "drsOverturnedPct": (f"{d['drsOverturnedPct']:.1f}%", "data/processed/tables/fact_reviews.parquet"),
        "drsUmpiresTwentyPlus": (f"{d['drsUmpiresTwentyPlus']}", "data/processed/tables/fact_reviews.parquet"),
        "drsChiSquareP": (f"{d['drsChiSquareP']:.2f}", "data/processed/tables/fact_reviews.parquet"),
        "drsLowestUmpireHits": (f"{d['drsLowestUmpireHits']}", "data/processed/tables/fact_reviews.parquet"),
        "drsLowestUmpireTotal": (f"{d['drsLowestUmpireTotal']}", "data/processed/tables/fact_reviews.parquet"),
        "drsLowestUmpirePct": (f"{d['drsLowestUmpirePct']:.1f}%", "data/processed/tables/fact_reviews.parquet"),
        "drsOutOverturnedPct": (f"{d['drsOutOverturnedPct']:.1f}%", "data/processed/tables/fact_reviews.parquet"),
        "drsNotOutOverturnedPct": (f"{d['drsNotOutOverturnedPct']:.1f}%", "data/processed/tables/fact_reviews.parquet"),
        "drsEighteenPct": (f"{d['drsEighteenPct']:.1f}%", "data/processed/tables/fact_reviews.parquet"),
        "drsTwentySixPct": (f"{d['drsTwentySixPct']:.1f}%", "data/processed/tables/fact_reviews.parquet"),
        # --- Page-specific figures ---
        "overOneRunsTwoThree": (f"{p['overOneRunsTwoThree']:.2f}", "data/processed/tables/fact_deliveries.parquet"),
        "overOneRunsTwoSix": (f"{p['overOneRunsTwoSix']:.2f}", "data/processed/tables/fact_deliveries.parquet"),
        "deathLeagueEconTwoThreePlus": (f"{p['deathLeagueEconTwoThreePlus']:.2f}", "data/processed/tables/fact_deliveries.parquet"),
        "bumrahDeathEconTwoThreePlus": (f"{p['bumrahDeathEconTwoThreePlus']:.1f}", "data/processed/tables/fact_deliveries.parquet"),
        "chepaukPar": (f"{p['chepaukPar']:.0f}", "data/processed/tables/fact_deliveries.parquet"),
        "edenPar": (f"{p['edenPar']:.0f}", "data/processed/tables/fact_deliveries.parquet"),
        "kuldeepPpEcon": (f"{p['kuldeepPpEcon']:.2f}", "data/processed/tables/fact_deliveries.parquet"),
        "impactSubsCount": (f"{p['impactSubsCount']:,}", "data/processed/tables/fact_appearances.parquet"),
        "aboveTrendTwoSix": (f"{p['aboveTrendTwoSix']:+.1f}", "data/processed/tables/fact_deliveries.parquet"),
        "bandTwoTwentyPrePct": (f"{p['bandTwoTwentyPrePct']:.0f}%", "data/processed/tables/fact_deliveries.parquet"),
        "bandTwoTwentyImpactPct": (f"{p['bandTwoTwentyImpactPct']:.0f}%", "data/processed/tables/fact_deliveries.parquet"),
        "chaseTwoHundredPrePct": (f"{p['chaseTwoHundredPrePct']:.0f}%", "data/processed/tables/dim_match.parquet"),
        "chaseTwoHundredImpactPct": (f"{p['chaseTwoHundredImpactPct']:.0f}%", "data/processed/tables/dim_match.parquet"),
    }
    macros.update(claims_macros)
    return macros, warnings, claims_records


def main() -> None:
    macros, warnings, claims = compute_all()

    print(f"=== COMPUTED MACROS ({len(macros)}) ===")
    for k, (val, src) in macros.items():
        print(f"  {k:32s} = {val:12s} | {src}")

    # Verify against MACROS.txt (if present)
    if MACROS_TXT.exists():
        lines = [ln.strip() for ln in _read_text(MACROS_TXT).splitlines() if ln.strip() and not ln.strip().startswith("#")]
        expected_names = [ln.split("|")[0].strip() for ln in lines]
        missing_non_struct = [n for n in expected_names[31:] if n not in macros]
        if missing_non_struct:
            print(f"\nMISSING FROM MACROS: {missing_non_struct}")

    print(f"\n=== CLAIMS & ISSUES VERIFICATION ({len(claims)}) ===")
    for rec in claims:
        print(f"  [{rec['status']}] {rec['id']}: {rec['claim']}")
        print(f"         computed: {rec['computed']}")
        print(f"         detail:   {rec['detail']}")

    print(f"\n=== WARNINGS ({len(warnings)}) ===")
    for w in warnings:
        print(f"  {w}")


if __name__ == "__main__":
    main()
