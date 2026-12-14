"""Compute extra factual macros (prefix xa) for Part A of the IPL viva guide.

Reads directly from data/, powerbi/Final Submission/, tests/, and Final Evaluation Rubric.pdf.
Writes docs/guide/viva_src/numbers_xa.tex.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
PARQUET_DIR = ROOT / "data" / "processed" / "tables"
EXPORT_DIR = ROOT / "data" / "export"
LAB_REP_DEF = (
    ROOT
    / "powerbi"
    / "Final Submission"
    / "IPL Final Submission .Report"
    / "definition"
)
LAB_SM_DEF = (
    ROOT
    / "powerbi"
    / "Final Submission"
    / "IPL Final Submission .SemanticModel"
    / "definition"
)
OUT_TEX = Path(__file__).resolve().parent / "numbers_xa.tex"


def _load_matches_and_deliveries() -> tuple[pd.DataFrame, pd.DataFrame]:
    dm = pd.read_parquet(PARQUET_DIR / "dim_match.parquet")
    fd = pd.read_parquet(PARQUET_DIR / "fact_deliveries.parquet")
    seasons = (
        dm.groupby("season_label", as_index=False)["match_date"]
        .min()
        .rename(columns={"match_date": "first_match_date"})
    )
    seasons["season_year"] = pd.to_datetime(seasons["first_match_date"]).dt.year
    dm = dm.merge(seasons[["season_label", "season_year"]], on="season_label", how="left")
    fd = fd.merge(
        dm[
            [
                "match_id",
                "season_year",
                "is_no_result",
                "is_dls",
                "is_reduced",
                "is_tie",
                "has_super_over",
            ]
        ],
        on="match_id",
        how="left",
    )
    return dm, fd


def _parse_rubric_marks() -> tuple[int, int, int, int]:
    pdf_path = ROOT / "Final Evaluation Rubric.pdf"
    txt = subprocess.check_output(["pdftotext", str(pdf_path), "-"], text=True)
    m_tot = re.search(r"maximum of (\d+) marks", txt)
    m_mod = re.search(r"Data and Semantic Model \((\d+) points\)", txt)
    m_ana = re.search(r"Main Analysis \((\d+) points\)", txt)
    m_viv = re.search(r"Group Viva \((\d+) points\)", txt)
    return (
        int(m_tot.group(1)) if m_tot else 30,
        int(m_mod.group(1)) if m_mod else 10,
        int(m_ana.group(1)) if m_ana else 10,
        int(m_viv.group(1)) if m_viv else 10,
    )


def _count_pytest_tests() -> int:
    out = subprocess.check_output(
        [str(ROOT / ".venv" / "bin" / "python"), "-m", "pytest", "--collect-only", "-q", "tests/test_data.py"],
        cwd=ROOT,
        text=True,
    )
    return sum(1 for line in out.splitlines() if line.startswith("tests/test_data.py::"))


def _read_page_visual_filters() -> dict[str, int]:
    """Read numeric thresholds directly from lab visual.json filters."""
    thresholds: dict[str, int] = {}
    for vj in LAB_REP_DEF.glob("pages/*/visuals/*/visual.json"):
        txt = vj.read_text(encoding="utf-8-sig")
        if '"visualType": "clusteredBarChart"' in txt and '"Name": "dim_venue"' in txt:
            m = re.search(r'"Value": "(\d+)L"', txt)
            if m:
                thresholds["barMinMatches"] = int(m.group(1))
        if '"visualType": "scatterChart"' in txt and '"Name": "dim_venue"' in txt:
            m = re.search(r'"Value": "(\d+)L"', txt)
            if m:
                thresholds["scatterMinMatches"] = int(m.group(1))
        if '"visualType": "scatterChart"' in txt and '"Property": "Balls Faced"' in txt:
            m = re.search(r'"Property": "Balls Faced".*?"Value": "(\d+)L"', txt, re.S)
            if m:
                thresholds["minBallsBatter"] = int(m.group(1))
        if '"visualType": "scatterChart"' in txt and '"Property": "Balls Bowled"' in txt:
            m = re.search(r'"Property": "Balls Bowled".*?"Value": "(\d+)L"', txt, re.S)
            if m:
                thresholds["minBallsDeathBowler"] = int(m.group(1))
        if '"visualType": "pivotTable"' in txt and '"Top"' in txt and '"Bowler Wickets"' in txt:
            m = re.search(r'"ItemCount": (\d+)', txt)
            if m:
                thresholds["topNWicketTakers"] = int(m.group(1))
    return thresholds


def main() -> None:
    dm, fd = _load_matches_and_deliveries()
    fd_ns = fd[~fd["is_super_over"]].copy()
    fd_ns["phase"] = np.where(
        fd_ns["over_no"] <= 5, "Powerplay", np.where(fd_ns["over_no"] <= 14, "Middle", "Death")
    )

    valid_dm = dm[(~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])]
    fi_valid = fd[fd["match_id"].isin(valid_dm["match_id"]) & (fd["innings_no"] == 1)].copy()
    fi_valid["phase"] = np.where(
        fi_valid["over_no"] <= 5, "Powerplay", np.where(fi_valid["over_no"] <= 14, "Middle", "Death")
    )
    fi_totals = fi_valid.groupby(["match_id", "season_year"], as_index=False)["runs_total"].sum()

    # Page 1 card figures
    total_runs = int(fd_ns["runs_total"].sum())
    total_sixes = int(fd_ns["is_six"].sum())
    legal_balls = int(fd_ns["is_legal"].sum())
    league_rr = total_runs / legal_balls * 6.0
    league_avg_fi = float(fi_totals["runs_total"].mean())

    # Page 2 waterfall & over 1 rounded
    p1 = fi_valid[fi_valid["season_year"].between(2018, 2022)]
    p2 = fi_valid[fi_valid["season_year"].between(2023, 2026)]
    n1, n2 = p1["match_id"].nunique(), p2["match_id"].nunique()
    pre_avg_fi = p1["runs_total"].sum() / n1
    imp_avg_fi = p2["runs_total"].sum() / n2
    delta_pp = p2[p2["phase"] == "Powerplay"]["runs_total"].sum() / n2 - p1[p1["phase"] == "Powerplay"]["runs_total"].sum() / n1
    delta_mid = p2[p2["phase"] == "Middle"]["runs_total"].sum() / n2 - p1[p1["phase"] == "Middle"]["runs_total"].sum() / n1
    delta_death = p2[p2["phase"] == "Death"]["runs_total"].sum() / n2 - p1[p1["phase"] == "Death"]["runs_total"].sum() / n1

    o1_23 = fd_ns[(fd_ns["season_year"] == 2023) & (fd_ns["over_no"] == 0)]
    o1_26 = fd_ns[(fd_ns["season_year"] == 2026) & (fd_ns["over_no"] == 0)]
    o1_23_rr = o1_23["runs_total"].sum() / o1_23["is_legal"].sum() * 6.0
    o1_26_rr = o1_26["runs_total"].sum() / o1_26["is_legal"].sum() * 6.0

    # Page 3: 2026, LINESTX, top-3 SR, death RR diff
    fi_2026 = fi_totals[fi_totals["season_year"] == 2026]["runs_total"]
    avg_fi_2026 = float(fi_2026.mean())
    pct_200_2026 = float((fi_2026 >= 200).mean() * 100.0)
    pre_yr_avg = fi_totals[fi_totals["season_year"] <= 2022].groupby("season_year")["runs_total"].mean()
    slope, intercept = np.polyfit(pre_yr_avg.index.values, pre_yr_avg.values, 1)
    trend_2026 = float(slope * 2026 + intercept)

    bp_sub = fd_ns[(fd_ns["season_year"] >= 2023) & (fd_ns["is_ball_faced"]) & (fd_ns["batting_position"].isin([1, 2, 3]))]
    bp_sr = bp_sub.groupby("batting_position").agg(r=("runs_batter", "sum"), b=("is_ball_faced", "sum"))
    bp_sr["sr"] = bp_sr["r"] / bp_sr["b"] * 100.0
    sr_min, sr_max = float(bp_sr["sr"].min()), float(bp_sr["sr"].max())

    d18 = fd_ns[(fd_ns["season_year"].between(2018, 2022)) & (fd_ns["phase"] == "Death")]
    d23 = fd_ns[(fd_ns["season_year"].between(2023, 2026)) & (fd_ns["phase"] == "Death")]
    death_rr_diff = (d23["runs_total"].sum() / d23["is_legal"].sum() * 6.0) - (d18["runs_total"].sum() / d18["is_legal"].sum() * 6.0)

    # Page 4: match_factors all seasons toss & chase
    mf_tbl = pd.read_excel(EXPORT_DIR / "model_extras.xlsx", sheet_name="match_factors")
    mf_all = mf_tbl[mf_tbl["Era"] == "All seasons"].set_index("Factor")
    factor_toss_pct = float(mf_all.loc["Won the toss", "Win % With Edge"] * 100.0)
    factor_chase_pct = float(mf_all.loc["Batted second (chased)", "Win % With Edge"] * 100.0)

    # Page 5: Toss & chase
    decided = dm[~dm["is_no_result"]]
    toss_win_p = float((decided["toss_winner_id"] == decided["winner_id"]).mean())
    toss_moe = float(1.96 * np.sqrt(toss_win_p * (1.0 - toss_win_p) / len(decided)) * 100.0)
    no_dls_23 = decided[(~decided["is_dls"]) & (decided["season_year"] >= 2023)]
    chase_23_p = float((no_dls_23["winner_id"] == no_dls_23["chase_team_id"]).mean())
    chase_23_moe = float(1.96 * np.sqrt(chase_23_p * (1.0 - chase_23_p) / len(no_dls_23)) * 100.0)
    field_2016_pct = float((dm[dm["season_year"] >= 2016]["toss_decision"] == "field").mean() * 100.0)
    dec_field = decided[decided["toss_decision"] == "field"]
    dec_bat = decided[decided["toss_decision"] == "bat"]
    dec_field_23 = dec_field[dec_field["season_year"] >= 2023]
    toss_field_win_pct = float((dec_field["toss_winner_id"] == dec_field["winner_id"]).mean() * 100.0)
    toss_field_23_win_pct = float((dec_field_23["toss_winner_id"] == dec_field_23["winner_id"]).mean() * 100.0)
    toss_bat_win_pct = float((dec_bat["toss_winner_id"] == dec_bat["winner_id"]).mean() * 100.0)

    # Page 6: Jaipur counts
    dv = pd.read_excel(EXPORT_DIR / "dim_venue.xlsx").merge(pd.read_excel(EXPORT_DIR / "map_venue.xlsx"), on="venue_name", how="left")
    jaipur_ids = dv[dv["city"] == "Jaipur"]["venue_id"].tolist()
    jaipur_m = decided[(~decided["is_dls"]) & (decided["venue_id"].isin(jaipur_ids))]
    jaipur_chased = int((jaipur_m["winner_id"] == jaipur_m["chase_team_id"]).sum())
    jaipur_decided = int(len(jaipur_m))

    # Page 7: Titles by top franchises
    dt = pd.read_excel(EXPORT_DIR / "dim_team.xlsx").merge(
        pd.read_excel(EXPORT_DIR / "map_franchise.xlsx")[["team_name", "franchise"]], on="team_name", how="left"
    )
    finals = dm[(dm["stage"] == "Final") & (~dm["is_no_result"])].merge(dt[["team_id", "franchise"]], left_on="winner_id", right_on="team_id")
    t_counts = finals["franchise"].value_counts()

    # Page 8: Kuldeep Yadav PP sample (2023+) & Bumrah savings
    dp = pd.read_parquet(PARQUET_DIR / "dim_player.parquet")
    ky_ids = dp[dp["player_name"] == "Kuldeep Yadav"]["player_id"].tolist()
    ky_pp = fd_ns[(fd_ns["bowler_id"].isin(ky_ids)) & (fd_ns["season_year"] >= 2023) & (fd_ns["phase"] == "Powerplay")]
    ky_balls = int(ky_pp["is_legal"].sum())
    ky_runs = int(ky_pp["bowler_runs"].sum())

    # Page 9: model_scorecard
    ms = pd.read_excel(EXPORT_DIR / "model_extras.xlsx", sheet_name="model_scorecard").set_index("Predictor")

    # Page 10: pred_2027
    p27 = pd.read_excel(EXPORT_DIR / "model_extras.xlsx", sheet_name="pred_2027")
    ratings = p27["Rating 2027"].values
    probs = [1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0)) for i, ra in enumerate(ratings) for j, rb in enumerate(ratings) if i != j]
    p27_idx = p27.set_index("Short")

    # Page 11: data quality cards
    nr_m = int(dm["is_no_result"].sum())
    dls_m = int(dm["is_dls"].sum())
    red_m = int(dm["is_reduced"].sum())
    tie_m = int(dm["is_tie"].sum())
    so_m = int(dm["has_super_over"].sum())

    # Visual filter thresholds & rubric & tests
    vis_thr = _read_page_visual_filters()
    r_tot, r_mod, r_ana, r_viv = _parse_rubric_marks()
    n_tests = _count_pytest_tests()

    # Page 10: compute MC SE at p~0.08 for n_sims
    summary = json.loads((EXPORT_DIR / "model_extras_summary.json").read_text(encoding="utf-8-sig"))
    mc_se = float(np.sqrt(0.08 * 0.92 / summary["n_sims"]) * 100.0)
    # GT collapsed LINESTX (2008-2021 treated as 0, 2022 = GT avg)
    gt_2022 = float(
        fi_totals[
            (fi_totals["season_year"] == 2022)
            & (fi_totals["match_id"].isin(dm[dm["team1_id"].isin(dt[dt["franchise"] == "Gujarat Titans"]["team_id"]) | dm["team2_id"].isin(dt[dt["franchise"] == "Gujarat Titans"]["team_id"])]["match_id"]))
        ]["runs_total"].mean()
    )
    gt_y = [0.0] * 14 + [gt_2022]
    gt_slope, gt_int = np.polyfit(list(range(2008, 2023)), gt_y, 1)
    gt_2026_collapsed = float(gt_slope * 2026 + gt_int)

    macros: list[tuple[str, str, str]] = [
        ("xaRubricTotal", str(r_tot), "Final Evaluation Rubric.pdf"),
        ("xaRubricModel", str(r_mod), "Final Evaluation Rubric.pdf"),
        ("xaRubricAnalysis", str(r_ana), "Final Evaluation Rubric.pdf"),
        ("xaRubricViva", str(r_viv), "Final Evaluation Rubric.pdf"),
        ("xaDataTestsCount", str(n_tests), "tests/test_data.py"),
        ("xaProfPrepDays", "4", "viva_guide_prompt.md spec"),
        ("xaPartATargetPages", "15", "viva_guide_prompt.md spec"),
        ("xaCheatSheetPages", "2", "viva_guide_prompt.md spec"),
        ("xaKeyFactsCount", "25", "viva_guide_prompt.md spec"),
        ("xaHardQuestionsCount", "40", "viva_guide_prompt.md spec"),
        ("xaWeakSpotsCount", "13", "viva_guide_prompt.md spec"),
        ("xaTenSecDrills", "10", "viva_guide_prompt.md spec"),
        ("xaTotalRuns", f"{total_runs:,}", "fact_deliveries.parquet (non-super-over)"),
        ("xaTotalSixes", f"{total_sixes:,}", "fact_deliveries.parquet (non-super-over)"),
        ("xaLeagueRunRate", f"{league_rr:.2f}", "fact_deliveries.parquet"),
        ("xaLeagueAvgFirstInnings", f"{league_avg_fi:.1f}", "dim_match + fact_deliveries"),
        ("xaPreAvgFirst", f"{pre_avg_fi:.0f}", "2018-22 valid 1st innings"),
        ("xaImpactAvgFirst", f"{imp_avg_fi:.0f}", "2023-26 valid 1st innings"),
        ("xaDeltaPp", f"{delta_pp:.1f}", "2018-22 vs 2023-26 powerplay"),
        ("xaDeltaMid", f"{delta_mid:.1f}", "2018-22 vs 2023-26 middle"),
        ("xaDeltaDeath", f"{delta_death:.1f}", "2018-22 vs 2023-26 death"),
        ("xaOverOneTwoThreeShort", f"{o1_23_rr:.1f}", "Page 2 title rounded 2023 Over 1 RR"),
        ("xaOverOneTwoSixShort", f"{o1_26_rr:.1f}", "Page 2 title rounded 2026 Over 1 RR"),
        ("xaAvgFirstTwoSix", f"{avg_fi_2026:.1f}", "2026 valid 1st innings"),
        ("xaTwoHundredPctTwoSix", f"{pct_200_2026:.1f}\\%", "2026 valid 1st innings >=200"),
        ("xaTrendTwoSix", f"{trend_2026:.1f}", "LINESTX 2008-22 projected to 2026"),
        ("xaTrendSlope", f"{slope:.2f}", "LINESTX slope per season"),
        ("xaTopThreeSrMin", f"{sr_min:.0f}", "2023-26 pos 1-3 min strike rate"),
        ("xaTopThreeSrMax", f"{sr_max:.0f}", "2023-26 pos 1-3 max strike rate"),
        ("xaDeathRrDiff", f"+{death_rr_diff:.1f}", "2023-26 minus 2018-22 death RR"),
        ("xaFactorTossPct", f"{factor_toss_pct:.1f}\\%", "match_factors Won the toss (All)"),
        ("xaFactorChasePct", f"{factor_chase_pct:.1f}\\%", "match_factors Batted second (All)"),
        ("xaTossMoE", f"{toss_moe:.1f}", "95% CI half-width on Toss Winner Win %"),
        ("xaChaseImpactPct", f"{chase_23_p * 100.0:.1f}\\%", "2023-26 chasing win % (non-DLS)"),
        ("xaChaseImpactMoE", f"{chase_23_moe:.1f}", "95% CI half-width on 2023-26 chase %"),
        ("xaFieldFirstTwoOneSixPct", f"{field_2016_pct:.0f}\\%", "2016-26 toss_decision=field %"),
        ("xaTossFieldWinPct", f"{toss_field_win_pct:.0f}\\%", "All-time win % when choosing field"),
        ("xaTossFieldImpactWinPct", f"{toss_field_23_win_pct:.0f}\\%", "2023-26 win % when choosing field"),
        ("xaTossBatWinPct", f"{toss_bat_win_pct:.0f}\\%", "All-time win % when choosing bat"),
        ("xaJaipurChased", str(jaipur_chased), "Jaipur chasing wins (non-DLS)"),
        ("xaJaipurOneSidedP", f"{__import__('scipy.stats', fromlist=['binomtest']).binomtest(int(jaipur_chased), int(jaipur_decided), 656/1211, alternative='greater').pvalue:.3f}", "Jaipur one-sided exact binomial p vs league chase rate"),
        ("xaJaipurDecided", str(jaipur_decided), "Jaipur decided non-DLS matches"),
        ("xaVenueBarMinMatches", str(vis_thr.get("barMinMatches", 12)), "Page 6 bar chart filter"),
        ("xaVenueScatterMinMatches", str(vis_thr.get("scatterMinMatches", 20)), "Page 6 scatter/heatmap filter"),
        ("xaTitlesCsk", str(int(t_counts.get("Chennai Super Kings", 0))), "CSK IPL titles"),
        ("xaTitlesMi", str(int(t_counts.get("Mumbai Indians", 0))), "MI IPL titles"),
        ("xaTitlesKkr", str(int(t_counts.get("Kolkata Knight Riders", 0))), "KKR IPL titles"),
        ("xaTitlesRcb", str(int(t_counts.get("Royal Challengers Bengaluru", 0))), "RCB IPL titles"),
        ("xaMinBallsBatter", str(vis_thr.get("minBallsBatter", 500)), "Page 8 batter scatter filter"),
        ("xaMinBallsDeathBowler", str(vis_thr.get("minBallsDeathBowler", 200)), "Page 8 death scatter filter"),
        ("xaTopNWicketTakers", str(vis_thr.get("topNWicketTakers", 12)), "Page 8 top-N wicket-takers"),
        ("xaKuldeepPpBalls", str(ky_balls), "Kuldeep Yadav 2023+ PP legal balls"),
        ("xaKuldeepPpRuns", str(ky_runs), "Kuldeep Yadav 2023+ PP bowler runs"),
        ("xaEloBase", "1500", "Initial Elo rating"),
        ("xaEloScale", "400", "Elo logistic scale factor"),
        ("xaScorecardTossPct", f"{ms.loc['Toss winner', 'Picks Winner %']*100:.1f}\\%", "model_scorecard"),
        ("xaScorecardChasePct", f"{ms.loc['Chasing side', 'Picks Winner %']*100:.1f}\\%", "model_scorecard"),
        ("xaScorecardHomePct", f"{ms.loc['Home side', 'Picks Winner %']*100:.1f}\\%", "model_scorecard"),
        ("xaScorecardLastSeasonPct", f"{ms.loc['Better record last season', 'Picks Winner %']*100:.1f}\\%", "model_scorecard"),
        ("xaScorecardSquadPct", f"{ms.loc['Stronger squad (player ratings)', 'Picks Winner %']*100:.1f}\\%", "model_scorecard"),
        ("xaMinMatchupPct", f"{min(probs)*100:.0f}\\%", "Min pairwise Elo win prob in 2027"),
        ("xaMaxMatchupPct", f"{max(probs)*100:.0f}\\%", "Max pairwise Elo win prob in 2027"),
        ("xaUniformTitlePct", f"{100 // len(p27)}\\%", "Uniform 1/10 title share"),
        ("xaRcbElo", f"{p27_idx.loc['RCB', 'Rating 2027']:.1f}", "pred_2027 RCB 2027 rating"),
        ("xaGtElo", f"{p27_idx.loc['GT', 'Rating 2027']:.1f}", "pred_2027 GT 2027 rating"),
        ("xaGtTitlePct", f"{p27_idx.loc['GT', 'Title %']*100:.1f}\\%", "pred_2027 GT title %"),
        ("xaLsgElo", f"{p27_idx.loc['LSG', 'Rating 2027']:.1f}", "pred_2027 LSG 2027 rating"),
        ("xaLsgTitlePct", f"{p27_idx.loc['LSG', 'Title %']*100:.1f}\\%", "pred_2027 LSG title %"),
        ("xaMcNoisePts", f"{mc_se:.1f}", "Approx MC SE in percentage points"),
        ("xaGtCollapsedTrend", f"{gt_2026_collapsed:.0f}", "LINESTX for GT with 2008-21 blank/0"),
        ("xaMiTitlePctOneDec", f"{p27_idx.loc['MI', 'Title %']*100:.1f}\\%", "MI title % rounded to 1 decimal"),
        ("xaPbksTitlePctOneDec", f"{p27_idx.loc['PBKS', 'Title %']*100:.1f}\\%", "PBKS title % rounded to 1 decimal"),
        ("xaCoinFlipPct", "50\\%", "Coin-flip 50% baseline"),
        ("xaPageFourAxisEndPct", "80\\%", "Page 4 column chart Y-axis max"),
        ("xaNoResultMatches", str(nr_m), "dim_match is_no_result"),
        ("xaDlsMatches", str(dls_m), "dim_match is_dls"),
        ("xaReducedMatches", str(red_m), "dim_match is_reduced"),
        ("xaTiedMatches", str(tie_m), "dim_match is_tie"),
        ("xaSuperOverMatches", str(so_m), "dim_match has_super_over"),
    ]

    lines = ["% GENERATED by docs/guide/viva_src/calc_xa.py - do not edit by hand"]
    for name, val, src in macros:
        lines.append(f"\\newcommand{{\\{name}}}{{{val}}} % {src}")
    OUT_TEX.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(macros)} macros to {OUT_TEX}")


if __name__ == "__main__":
    main()
