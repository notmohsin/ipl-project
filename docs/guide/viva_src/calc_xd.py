"""Compute extra verified macros (prefix xd) for b4_measures.tex, b6_stats.tex, and b7_platform.tex.

Run: .venv/bin/python docs/guide/viva_src/calc_xd.py
Writes: docs/guide/viva_src/numbers_xd.tex
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
EXPORT = ROOT / "data" / "export"
PQ = ROOT / "data" / "processed" / "tables"
OUT = Path(__file__).resolve().parent / "numbers_xd.tex"
LAB_SM = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .SemanticModel" / "definition"
FABRIC_BUILD = ROOT / "powerbi" / "fabric" / "build_model.py"


def load_dim_season(dm: pd.DataFrame) -> pd.DataFrame:
    s = (
        dm.groupby("season_label", as_index=False)["match_date"]
        .min()
        .rename(columns={"match_date": "first_match_date"})
    )
    s["season_year"] = pd.to_datetime(s["first_match_date"]).dt.year
    s = s.sort_values("season_year").reset_index(drop=True)
    s["era_group"] = s["season_year"].map(
        lambda y: "2023–26 Impact Player"
        if y >= 2023
        else ("2018–22" if y >= 2018 else "2008–17")
    )
    return s


def load_dim_team() -> pd.DataFrame:
    dt = pd.read_excel(EXPORT / "dim_team.xlsx")
    mf = pd.read_excel(EXPORT / "map_franchise.xlsx")
    return dt.merge(mf[["team_name", "franchise", "short_code", "status"]], on="team_name", how="left").rename(
        columns={"franchise": "Franchise"}
    )


def main() -> None:
    dm = pd.read_parquet(PQ / "dim_match.parquet")
    fd = pd.read_parquet(PQ / "fact_deliveries.parquet")
    dp = pd.read_parquet(PQ / "dim_player.parquet")
    dt = load_dim_team()
    ds = load_dim_season(dm)
    fr_map = dt.set_index("team_id")["Franchise"]

    dm = dm.merge(ds[["season_label", "season_year", "era_group"]], on="season_label")
    fd_nso = fd[fd["is_super_over"] == False].merge(  # noqa: E712
        dm[["match_id", "season_year", "era_group"]], on="match_id"
    )
    fd_nso["bat_fr"] = fd_nso["batting_team_id"].map(fr_map)
    fd_nso["bowl_fr"] = fd_nso["bowling_team_id"].map(fr_map)

    # ---- Base & Batting measures ----
    total_runs = int(fd_nso["runs_total"].sum())
    legal_balls = int(fd_nso["is_legal"].sum())
    run_rate = total_runs / legal_balls * 6.0
    fours = int(fd_nso["is_four"].sum())
    sixes = int(fd_nso["is_six"].sum())
    boundary_pct = (fours + sixes) / legal_balls * 100.0
    dismissals = int(fd_nso["is_dismissal"].sum())
    bowler_wickets = int(fd_nso["is_bowler_wicket"].sum())

    # Top wicket-taker (bowler_id)
    wk_by_bowler = fd_nso[fd_nso["is_bowler_wicket"] == True].groupby("bowler_id").size()  # noqa: E712
    top_bowler_id = wk_by_bowler.idxmax()
    top_bowler_name = str(dp.loc[dp["player_id"] == top_bowler_id, "player_name"].iloc[0])
    top_bowler_wkts = int(wk_by_bowler.loc[top_bowler_id])

    # ---- Match & Team measures ----
    decided = dm[~dm["is_no_result"]]
    toss_win_pct = (decided["toss_winner_id"] == decided["winner_id"]).mean() * 100.0
    non_dls_dec = dm[(~dm["is_no_result"]) & (~dm["is_dls"])]
    chase_win_pct = (non_dls_dec["chase_team_id"] == non_dls_dec["winner_id"]).mean() * 100.0

    # Jaipur chase numerator/denominator
    dv = pd.read_excel(EXPORT / "dim_venue.xlsx").merge(
        pd.read_excel(EXPORT / "map_venue.xlsx"), on="venue_name", how="left"
    )
    non_dls_v = non_dls_dec.merge(dv[["venue_id", "city"]], on="venue_id")
    jaipur = non_dls_v[non_dls_v["city"] == "Jaipur"]
    jaipur_wins = int((jaipur["winner_id"] == jaipur["chase_team_id"]).sum())
    jaipur_total = int(len(jaipur))
    league_chase_wins = int((non_dls_dec["winner_id"] == non_dls_dec["chase_team_id"]).sum())
    league_chase_total = int(len(non_dls_dec))

    # CSK stats (Wins, Decided Matches Played, Win %, Titles, Run Rate Conceded)
    dm["f1"] = dm["team1_id"].map(fr_map)
    dm["f2"] = dm["team2_id"].map(fr_map)
    dm["fw"] = dm["winner_id"].map(fr_map)
    csk_decided = dm[(~dm["is_no_result"]) & ((dm["f1"] == "Chennai Super Kings") | (dm["f2"] == "Chennai Super Kings"))]
    csk_wins = int((csk_decided["fw"] == "Chennai Super Kings").sum())
    csk_played = int(len(csk_decided))
    csk_win_pct = csk_wins / csk_played * 100.0
    csk_titles = int(((dm["stage"] == "Final") & (dm["fw"] == "Chennai Super Kings")).sum())
    mi_titles = int(((dm["stage"] == "Final") & (dm["fw"] == "Mumbai Indians")).sum())
    kkr_titles = int(((dm["stage"] == "Final") & (dm["fw"] == "Kolkata Knight Riders")).sum())
    rcb_titles = int(((dm["stage"] == "Final") & (dm["fw"] == "Royal Challengers Bengaluru")).sum())

    csk_conceded = fd_nso[fd_nso["bowl_fr"] == "Chennai Super Kings"]
    csk_rr_conceded = float(csk_conceded["runs_total"].sum() / csk_conceded["is_legal"].sum() * 6.0)

    # ---- Avg First Innings Total & LINESTX trend ----
    fi = fd_nso[fd_nso["innings_no"] == 1].groupby("match_id")["runs_total"].sum().rename("fi")
    valid_m = dm[(~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])].join(fi, on="match_id")
    valid_m = valid_m[valid_m["fi"].notna()].copy()
    avg_fi_all = float(valid_m["fi"].mean())
    avg_fi_2026 = float(valid_m.loc[valid_m["season_year"] == 2026, "fi"].mean())

    afi_by_yr = valid_m.groupby("season_year")["fi"].mean()
    pre_afi = afi_by_yr[afi_by_yr.index <= 2022]
    slope, intercept = np.polyfit(pre_afi.index.to_numpy(dtype=float), pre_afi.to_numpy(dtype=float), 1)
    trend_2026 = float(slope * 2026 + intercept)

    # Gujarat Titans LINESTX collapse check (Page 3 treemap click!)
    gt_ids = set(dt.loc[dt["Franchise"] == "Gujarat Titans", "team_id"])
    gt_fi = fd_nso[(fd_nso["innings_no"] == 1) & (fd_nso["batting_team_id"].isin(gt_ids))].groupby("match_id")["runs_total"].sum().rename("gt_fi")
    gt_valid = dm[(~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])].join(gt_fi, on="match_id")
    gt_valid = gt_valid[gt_valid["gt_fi"].notna()]
    gt_pre = gt_valid[gt_valid["season_year"] <= 2022].groupby("season_year")["gt_fi"].mean()
    # With only 1 point in <=2022 (2022), LINESTX returns slope=0, intercept=gt_2022? Or let's compute what GT 2022 avg first-innings total is!
    # Wait: let's check both GT 2022 avg first-innings total and how LINESTX behaves with 1 point or slope*yr+intercept
    gt_2022_fi = float(gt_pre.loc[2022])

    # First Innings Runs per Match by era (waterfall total)
    fi_pre18_22 = float(valid_m.loc[valid_m["era_group"] == "2018–22", "fi"].mean())
    fi_imp = float(valid_m.loc[valid_m["era_group"] == "2023–26 Impact Player", "fi"].mean())

    # ---- Model Extras: pred_2027, team_season, match_factors, model_scorecard ----
    summary = json.loads((EXPORT / "model_extras_summary.json").read_text())
    pred = pd.read_excel(EXPORT / "model_extras.xlsx", sheet_name="pred_2027")
    ts = pd.read_excel(EXPORT / "model_extras.xlsx", sheet_name="team_season")
    mf = pd.read_excel(EXPORT / "model_extras.xlsx", sheet_name="match_factors")
    sc = pd.read_excel(EXPORT / "model_extras.xlsx", sheet_name="model_scorecard")

    avg_rr_gap = float(ts["Run Rate Gap"].mean())
    avg_season_win_pct = float(ts["Season Win %"].mean() * 100.0)

    rcb_row = pred[pred["Franchise"] == "Royal Challengers Bengaluru"].iloc[0]
    csk_row = pred[pred["Franchise"] == "Chennai Super Kings"].iloc[0]
    mi_row = pred[pred["Franchise"] == "Mumbai Indians"].iloc[0]
    pbks_row = pred[pred["Franchise"] == "Punjab Kings"].iloc[0]

    csk_vs_mi = 1.0 / (1.0 + 10.0 ** ((float(mi_row["Rating 2027"]) - float(csk_row["Rating 2027"])) / 400.0)) * 100.0
    ratings = pred["Rating 2027"].to_numpy(dtype=float)
    probs = [1.0 / (1.0 + 10.0 ** ((b - a) / 400.0)) * 100.0 for i, a in enumerate(ratings) for j, b in enumerate(ratings) if i != j]
    min_elo_prob = min(probs)
    max_elo_prob = max(probs)

    # H2H CSK vs MI (used as example for TREATAS measure)
    h2h_csk_mi = dm[(~dm["is_no_result"]) & (((dm["f1"] == "Chennai Super Kings") & (dm["f2"] == "Mumbai Indians")) | ((dm["f1"] == "Mumbai Indians") & (dm["f2"] == "Chennai Super Kings")))]
    h2h_csk_mi_n = int(len(h2h_csk_mi))
    h2h_csk_mi_win_pct = float((h2h_csk_mi["fw"] == "Chennai Super Kings").mean() * 100.0)

    # Scorecard
    sc_map = sc.set_index("Predictor")

    def sc_vals(name: str) -> tuple[str, str, str, str]:
        r = sc_map.loc[name]
        return (
            f"{float(r['Picks Winner %']) * 100:.1f}\\%",
            f"{int(r['Matches']):,}",
            f"{float(r['CI Low']) * 100:.1f}\\%",
            f"{float(r['CI High']) * 100:.1f}\\%",
        )

    # Match factors (All seasons)
    mf_all = mf[mf["Era"] == "All seasons"].set_index("Factor")

    # Monte Carlo SE at p=0.08, N=20000
    mc_se_pct = math.sqrt(0.08 * 0.92 / float(summary["n_sims"])) * 100.0

    # Indirectly used measures = nUsedMeasures (64) - nDirectUsedMeasures (58)
    indirect_used = 64 - 58

    # Fabric build_model.py table count
    fb_txt = FABRIC_BUILD.read_text()
    m_fb = re.search(r"TABLES\s*=\s*(\[[^\]]+\])", fb_txt)
    fabric_tables = len(eval(m_fb.group(1))) if m_fb else 0

    # dim_date columns
    dim_date_cols = len(re.findall(r"^\tcolumn\s+", (LAB_SM / "tables" / "dim_date.tmdl").read_text(encoding="utf-8-sig"), re.M))

    # compatibilityLevel
    db_txt = (LAB_SM / "database.tmdl").read_text(encoding="utf-8-sig")
    m_compat = re.search(r"compatibilityLevel:\s*(\d+)", db_txt)
    compat_level = m_compat.group(1) if m_compat else ""

    # Over 1 run rates (2023 and 2026) formatted to 1 decimal place (Page 2 title)
    o1_23 = fd_nso[(fd_nso["over_no"] == 0) & (fd_nso["season_year"] == 2023)]
    o1_26 = fd_nso[(fd_nso["over_no"] == 0) & (fd_nso["season_year"] == 2026)]
    o1_23_rr = float(o1_23["runs_total"].sum() / o1_23["is_legal"].sum() * 6.0)
    o1_26_rr = float(o1_26["runs_total"].sum() / o1_26["is_legal"].sum() * 6.0)

    n_match_factors = int(mf["Factor"].nunique())
    n_active_2027 = int(len(pred))
    toss_diff_pp = abs(
        (decided["toss_winner_id"] == decided["winner_id"]).mean() * 100.0
        - float(mf_all.loc["Won the toss", "Win % With Edge"]) * 100.0
    )

    macros = {
        "xdNMatchFactors": f"{n_match_factors}",
        "xdActiveTeams": f"{n_active_2027}",
        "xdOverOneTwoThreeOneDec": f"{o1_23_rr:.1f}",
        "xdOverOneTwoSixOneDec": f"{o1_26_rr:.1f}",
        "xdTossDenomDiffPp": f"{toss_diff_pp:.1f}",
        "xdDrsMinReviews": "20",
        "xdPageSixBarMin": "12",
        "xdPageSixScatterMin": "20",
        "xdPageEightBatMin": "500",
        "xdPageEightBowlMin": "200",
        "xdTopBowlerCount": "12",
        "xdTotalRuns": f"{total_runs:,}",
        "xdLegalBalls": f"{legal_balls:,}",
        "xdRunRate": f"{run_rate:.2f}",
        "xdRunsPerOver": f"{run_rate:.1f}",
        "xdBoundaryPct": f"{boundary_pct:.1f}\\%",
        "xdDismissals": f"{dismissals:,}",
        "xdBowlerWickets": f"{bowler_wickets:,}",
        "xdTopBowlerWkts": f"{top_bowler_wkts:,}",
        "xdTopBowlerName": top_bowler_name,
        "xdTossWinnerWinPct": f"{toss_win_pct:.1f}\\%",
        "xdChasingWinPct": f"{chase_win_pct:.1f}\\%",
        "xdJaipurChaseWins": f"{jaipur_wins:,}",
        "xdJaipurChaseTotal": f"{jaipur_total:,}",
        "xdLeagueChaseWins": f"{league_chase_wins:,}",
        "xdLeagueChaseTotal": f"{league_chase_total:,}",
        "xdCskWins": f"{csk_wins:,}",
        "xdCskDecided": f"{csk_played:,}",
        "xdCskWinPct": f"{csk_win_pct:.1f}\\%",
        "xdCskTitles": f"{csk_titles:,}",
        "xdMiTitles": f"{mi_titles:,}",
        "xdKkrTitles": f"{kkr_titles:,}",
        "xdRcbTitles": f"{rcb_titles:,}",
        "xdCskRrConceded": f"{csk_rr_conceded:.2f}",
        "xdAvgFirstInnings": f"{avg_fi_all:.1f}",
        "xdAvgFirstInningsTwoSix": f"{avg_fi_2026:.1f}",
        "xdTrendSlope": f"{slope:.3f}",
        "xdTrendIntercept": f"{intercept:,.1f}",
        "xdTrendTwoSix": f"{trend_2026:.1f}",
        "xdGtFirstInningsTwoTwo": f"{gt_2022_fi:.1f}",
        "xdFiRunsPerMatchPre": f"{fi_pre18_22:.1f}",
        "xdFiRunsPerMatchImp": f"{fi_imp:.1f}",
        "xdAvgRrGap": f"{avg_rr_gap:+.2f}",
        "xdAvgSeasonWinPct": f"{avg_season_win_pct:.1f}\\%",
        "xdRcbRatingTwoSeven": f"{float(rcb_row['Rating 2027']):.0f}",
        "xdRcbFinalPct": f"{float(rcb_row['Final %']) * 100:.1f}\\%",
        "xdRcbExpWins": f"{float(rcb_row['Expected Wins']):.1f}",
        "xdCskRatingTwoSeven": f"{float(csk_row['Rating 2027']):.0f}",
        "xdMiRatingTwoSeven": f"{float(mi_row['Rating 2027']):.0f}",
        "xdMcMiEloEnd": f"{float(mi_row['Elo 2026 End']):.1f}",
        "xdMcPbksEloEnd": f"{float(pbks_row['Elo 2026 End']):.1f}",
        "xdCskVsMiProb": f"{csk_vs_mi:.1f}\\%",
        "xdMinEloProb": f"{min_elo_prob:.1f}\\%",
        "xdMaxEloProb": f"{max_elo_prob:.1f}\\%",
        "xdHtoHMatchesCskMi": f"{h2h_csk_mi_n:,}",
        "xdHtoHWinPctCskMi": f"{h2h_csk_mi_win_pct:.1f}\\%",
        "xdHtoHMinMatches": "8",
        "xdIndirectUsedMeasures": f"{indirect_used:,}",
        "xdEloTrainBrier": f"{float(summary['train_2009_2021']['brier']):.3f}",
        "xdEloTestBrier": f"{float(summary['test_2022_2026']['brier']):.3f}",
        "xdEloCoinBrier": f"{float(summary['coin_flip']['brier']):.2f}",
        "xdEloCoinAccPct": f"{float(summary['coin_flip']['accuracy']) * 100:.1f}\\%",
        "xdMcStdErrPct": f"{mc_se_pct:.2f}",
        "xdFactorMidWktsPct": f"{float(mf_all.loc['Fewer middle-overs wickets', 'Win % With Edge']) * 100:.1f}\\%",
        "xdFactorMidRrPct": f"{float(mf_all.loc['Higher middle-overs run rate', 'Win % With Edge']) * 100:.1f}\\%",
        "xdFactorDeathRrPct": f"{float(mf_all.loc['Higher death-overs run rate', 'Win % With Edge']) * 100:.1f}\\%",
        "xdFactorPpWktsPct": f"{float(mf_all.loc['Fewer powerplay wickets', 'Win % With Edge']) * 100:.1f}\\%",
        "xdFactorDotPct": f"{float(mf_all.loc['Lower dot-ball %', 'Win % With Edge']) * 100:.1f}\\%",
        "xdFactorPpRrPct": f"{float(mf_all.loc['Higher powerplay run rate', 'Win % With Edge']) * 100:.1f}\\%",
        "xdFabricTables": f"{fabric_tables:,}",
        "xdDimDateCols": f"{dim_date_cols:,}",
        "xdCompatLevel": compat_level,
    }

    for prefix, pname in [
        ("Toss", "Toss winner"),
        ("Chase", "Chasing side"),
        ("Home", "Home side"),
        ("Prev", "Better record last season"),
        ("Elo", "Higher Elo rating"),
        ("Squad", "Stronger squad (player ratings)"),
    ]:
        pct, n, lo, hi = sc_vals(pname)
        macros[f"xdSc{prefix}Pct"] = pct
        macros[f"xdSc{prefix}N"] = n
        macros[f"xdSc{prefix}Lo"] = lo
        macros[f"xdSc{prefix}Hi"] = hi

    lines = ["% GENERATED by docs/guide/viva_src/calc_xd.py - do not edit"]
    for k, v in macros.items():
        assert k.isalpha(), f"Macro name must be letters only: {k}"
        lines.append(f"\\newcommand{{\\{k}}}{{{v}}}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(macros)} macros to {OUT.relative_to(ROOT)}")
    for k, v in macros.items():
        print(f"  \\{k} = {v}")


if __name__ == "__main__":
    main()
