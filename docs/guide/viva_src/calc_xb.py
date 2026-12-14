"""Compute extra verified macros (prefix: xb) from the lab PBIP and data files."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REPORT_DEF = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .Report" / "definition"
MODEL_DEF = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .SemanticModel" / "definition"
DATA_PARQUET = ROOT / "data" / "processed" / "tables"
DATA_EXPORT = ROOT / "data" / "export"
OUT_TEX = Path(__file__).resolve().parent / "numbers_xb.tex"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> None:
    dm = pd.read_parquet(DATA_PARQUET / "dim_match.parquet")
    dm["match_date"] = pd.to_datetime(dm["match_date"])
    season_yr = dm.groupby("season_label")["match_date"].min().dt.year.to_dict()
    dm["season_year"] = dm["season_label"].map(season_yr)

    fd = pd.read_parquet(DATA_PARQUET / "fact_deliveries.parquet")
    dp = pd.read_parquet(DATA_PARQUET / "dim_player.parquet")
    dt = pd.read_parquet(DATA_PARQUET / "dim_team.parquet")
    p27 = pd.read_excel(DATA_EXPORT / "model_extras.xlsx", sheet_name="pred_2027")
    mfr = pd.read_excel(DATA_EXPORT / "map_franchise.xlsx")

    # Match exclusion counts (Page 11)
    nr_matches = int(dm["is_no_result"].sum())
    dls_matches = int(dm["is_dls"].sum())
    reduced_matches = int(dm["is_reduced"].sum())
    tied_matches = int(dm["is_tie"].sum())
    so_matches = int(dm["has_super_over"].sum())

    # Run rates (excluding super overs)
    fd_ns = fd[~fd["is_super_over"]]
    fd_m = fd_ns.merge(
        dm[["match_id", "season_year", "is_no_result", "is_dls", "is_reduced"]].drop_duplicates(),
        on="match_id",
    )
    rr_all = fd_ns["runs_total"].sum() / fd_ns["is_legal"].sum() * 6
    rr_2008 = fd_m[fd_m["season_year"] == 2008]["runs_total"].sum() / fd_m[fd_m["season_year"] == 2008]["is_legal"].sum() * 6
    rr_2022 = fd_m[fd_m["season_year"] == 2022]["runs_total"].sum() / fd_m[fd_m["season_year"] == 2022]["is_legal"].sum() * 6
    rr_2023 = fd_m[fd_m["season_year"] == 2023]["runs_total"].sum() / fd_m[fd_m["season_year"] == 2023]["is_legal"].sum() * 6
    rr_2026 = fd_m[fd_m["season_year"] == 2026]["runs_total"].sum() / fd_m[fd_m["season_year"] == 2026]["is_legal"].sum() * 6

    # Valid full-length first innings
    valid = dm[(~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])]
    fi = fd[fd["innings_no"] == 1].groupby("match_id")["runs_total"].sum().reset_index()
    valid_fi = valid.merge(fi, on="match_id")
    avg_fi_all = valid_fi["runs_total"].mean()
    avg_fi_pre = valid_fi[valid_fi["season_year"].between(2018, 2022)]["runs_total"].mean()
    avg_fi_imp = valid_fi[valid_fi["season_year"] >= 2023]["runs_total"].mean()
    v26 = valid_fi[valid_fi["season_year"] == 2026]
    avg_fi_2026 = v26["runs_total"].mean()
    pct_200_2026 = (v26["runs_total"] >= 200).mean() * 100

    # Waterfall deltas 2018-22 -> 2023-26
    fi_p = fd[fd["innings_no"] == 1].merge(valid[["match_id", "season_year"]], on="match_id")
    fi_p["phase"] = fi_p["over_no"].map(lambda o: "PP" if o <= 5 else ("Mid" if o <= 14 else "Death"))
    n_e2 = valid[valid["season_year"].between(2018, 2022)].shape[0]
    n_e3 = valid[valid["season_year"] >= 2023].shape[0]
    wf_pp = (fi_p[(fi_p["season_year"] >= 2023) & (fi_p["phase"] == "PP")]["runs_total"].sum() / n_e3) - (
        fi_p[(fi_p["season_year"].between(2018, 2022)) & (fi_p["phase"] == "PP")]["runs_total"].sum() / n_e2
    )
    wf_mid = (fi_p[(fi_p["season_year"] >= 2023) & (fi_p["phase"] == "Mid")]["runs_total"].sum() / n_e3) - (
        fi_p[(fi_p["season_year"].between(2018, 2022)) & (fi_p["phase"] == "Mid")]["runs_total"].sum() / n_e2
    )
    wf_death = (fi_p[(fi_p["season_year"] >= 2023) & (fi_p["phase"] == "Death")]["runs_total"].sum() / n_e3) - (
        fi_p[(fi_p["season_year"].between(2018, 2022)) & (fi_p["phase"] == "Death")]["runs_total"].sum() / n_e2
    )

    # Toss call stats
    d_no_nr = dm[~dm["is_no_result"]]
    field_since_2016 = (dm[dm["season_year"] >= 2016]["toss_decision"] == "field").mean() * 100
    toss_field_win = (d_no_nr[d_no_nr["toss_decision"] == "field"]["toss_winner_id"] == d_no_nr[d_no_nr["toss_decision"] == "field"]["winner_id"]).mean() * 100
    toss_bat_win = (d_no_nr[d_no_nr["toss_decision"] == "bat"]["toss_winner_id"] == d_no_nr[d_no_nr["toss_decision"] == "bat"]["winner_id"]).mean() * 100
    sub23 = d_no_nr[(d_no_nr["toss_decision"] == "field") & (d_no_nr["season_year"] >= 2023)]
    toss_field_2023 = (sub23["toss_winner_id"] == sub23["winner_id"]).mean() * 100

    # Kuldeep Yadav powerplay 2023+
    ky_id = dp[dp["player_name"] == "Kuldeep Yadav"]["player_id"].iloc[0]
    ky_pp = fd_m[(fd_m["bowler_id"] == ky_id) & (fd_m["season_year"] >= 2023) & (fd_m["over_no"] <= 5)]
    ky_balls = int(ky_pp["is_legal"].sum())
    ky_runs = int(ky_pp["bowler_runs"].sum())

    # Gujarat Titans Page 3 LINESTX collapse (14 pre-2022 blank seasons coerced to 0 + 2022 actual)
    gt_names = set(mfr[mfr["franchise"] == "Gujarat Titans"]["team_name"])
    gt_ids = set(dt[dt["team_name"].isin(gt_names)]["team_id"])
    fd_gt = fd_m[fd_m["batting_team_id"].isin(gt_ids) & (fd_m["innings_no"] == 1)]
    gt_fi = valid.merge(fd_gt.groupby("match_id")["runs_total"].sum().reset_index(), on="match_id")
    gt_2022_mean = gt_fi[gt_fi["season_year"] == 2022]["runs_total"].mean()
    xs = np.arange(2008, 2023)
    ys = np.zeros_like(xs, dtype=float)
    ys[-1] = gt_2022_mean
    gt_slope, gt_intercept = np.polyfit(xs, ys, 1)
    gt_trend_2022 = gt_slope * 2022 + gt_intercept
    gt_trend_2026 = gt_slope * 2026 + gt_intercept

    # League batting avg & SR 2023+ (Page 8 batters scatter missing Y-axis ref line)
    fd_23 = fd_m[fd_m["season_year"] >= 2023]
    league_bat_avg_23 = fd_23["runs_batter"].sum() / fd_23["is_dismissal"].sum()
    league_sr_23 = fd_23["runs_batter"].sum() / fd_23["is_ball_faced"].sum() * 100

    # 2027 Forecast specifics
    rcb_final_pct = float(p27[p27["Short"] == "RCB"]["Final %"].iloc[0]) * 100
    csk_r = float(p27[p27["Short"] == "CSK"]["Rating 2027"].iloc[0])
    mi_r = float(p27[p27["Short"] == "MI"]["Rating 2027"].iloc[0])
    csk_mi_prob = 1 / (1 + 10 ** ((mi_r - csk_r) / 400)) * 100
    mn_r, mx_r = float(p27["Rating 2027"].min()), float(p27["Rating 2027"].max())
    pmin = 1 / (1 + 10 ** ((mx_r - mn_r) / 400)) * 100
    pmax = 1 / (1 + 10 ** ((mn_r - mx_r) / 400)) * 100

    # PBIR checks: long titles, raw column headers, blank row check on xlsx, test count
    pages = read_json(REPORT_DEF / "pages" / "pages.json")
    long_titles = 0
    raw_col_visuals = 0
    raw_targets = {"season_year", "batting_position", "player_name", "Short", "toss_decision"}
    for pid in pages["pageOrder"]:
        vdir = REPORT_DEF / "pages" / pid / "visuals"
        for vd in os.listdir(vdir):
            vj = read_json(vdir / vd / "visual.json")
            qs = vj["visual"].get("query", {}).get("queryState", {})
            has_raw = False
            for block in qs.values():
                for pr in block.get("projections", []):
                    fld = pr.get("field", {})
                    if "Column" in fld and fld["Column"]["Property"] in raw_targets and pr.get("displayName") is None:
                        has_raw = True
            if has_raw:
                raw_col_visuals += 1
            tobj = vj["visual"].get("visualContainerObjects", {}).get("title", [{}])[0].get("properties", {})
            tshow = tobj.get("show", {}).get("expr", {}).get("Literal", {}).get("Value")
            ttext = tobj.get("text", {}).get("expr", {}).get("Literal", {}).get("Value", "")
            if tshow == "true" and len(ttext) > 70:
                long_titles += 1

    # Blank rows in Excel exports
    dp_x = pd.read_excel(DATA_EXPORT / "dim_player.xlsx")
    fb_x = pd.read_excel(DATA_EXPORT / "fact_batting_innings.xlsx")
    dp_blanks = int(dp_x["player_id"].isna().sum())
    fb_blanks = int(fb_x["batting_innings_id"].isna().sum())

    # Test cases in tests/test_data.py
    test_txt = (ROOT / "tests" / "test_data.py").read_text(encoding="utf-8")
    n_test_funcs = len(re.findall(r"^def test_", test_txt, flags=re.M))
    n_param_tables = 6  # dim_match, dim_team, dim_venue, dim_player, fact_deliveries, fact_wickets
    n_data_tests = (n_test_funcs - 1) + n_param_tables

    # Stale doc quoted values (verified by regex on those files)
    abstract_txt = (ROOT / "docs" / "abstract.html").read_text(encoding="utf-8")
    readme_txt = (ROOT / "README.md").read_text(encoding="utf-8")
    ipl_guide_txt = (ROOT / "docs" / "guide" / "ipl_guide.tex").read_text(encoding="utf-8")

    abs_measures = re.search(r"(\d+) DAX measures", abstract_txt).group(1)
    abs_pages = re.search(r"(\d+) Power BI pages", abstract_txt).group(1)
    rm_rels = re.search(r"(\d+) relationships", readme_txt).group(1)
    rm_measures = re.search(r"(\d+) DAX measures", readme_txt).group(1)
    rm_pages = re.search(r"(\d+) pages", readme_txt).group(1)
    ig_measures_top = re.search(r"(\d+) DAX measures", ipl_guide_txt).group(1)
    ig_pages = re.search(r"(\d+) pages", ipl_guide_txt).group(1)
    ig_rels = re.search(r"(\d+) relationships", ipl_guide_txt).group(1)
    ig_measures_tab = re.search(r"DAX measures \((\d+), in folders\)", ipl_guide_txt).group(1)

    macros = [
        ("xbNoResultMatches", f"{nr_matches}"),
        ("xbDlsMatches", f"{dls_matches}"),
        ("xbReducedMatches", f"{reduced_matches}"),
        ("xbTiedMatches", f"{tied_matches}"),
        ("xbSuperOverMatches", f"{so_matches}"),
        ("xbRrAll", f"{rr_all:.2f}"),
        ("xbRrTwoEight", f"{rr_2008:.2f}"),
        ("xbRrTwoTwo", f"{rr_2022:.2f}"),
        ("xbRrTwoThree", f"{rr_2023:.2f}"),
        ("xbRrTwoSix", f"{rr_2026:.2f}"),
        ("xbAvgFirstInnAll", f"{avg_fi_all:.1f}"),
        ("xbAvgFirstInnPre", f"{avg_fi_pre:.1f}"),
        ("xbAvgFirstInnPreRound", f"{avg_fi_pre:.0f}"),
        ("xbAvgFirstInnImpact", f"{avg_fi_imp:.1f}"),
        ("xbAvgFirstInnImpactRound", f"{avg_fi_imp:.0f}"),
        ("xbAvgFirstInnTwoSix", f"{avg_fi_2026:.1f}"),
        ("xbPctTwoHundredTwoSix", f"{pct_200_2026:.1f}\\%"),
        ("xbWaterfallPpDelta", f"{wf_pp:+.1f}"),
        ("xbWaterfallMidDelta", f"{wf_mid:+.1f}"),
        ("xbWaterfallDeathDelta", f"{wf_death:+.1f}"),
        ("xbTossFieldSinceTwoOneSix", f"{field_since_2016:.1f}\\%"),
        ("xbTossFieldWinPct", f"{toss_field_win:.1f}\\%"),
        ("xbTossBatWinPct", f"{toss_bat_win:.1f}\\%"),
        ("xbTossFieldImpactWinPct", f"{toss_field_2023:.1f}\\%"),
        ("xbKuldeepPpBalls", f"{ky_balls}"),
        ("xbKuldeepPpRuns", f"{ky_runs}"),
        ("xbGtAvgTwoTwo", f"{gt_2022_mean:.1f}"),
        ("xbGtTrendTwoTwo", f"{gt_trend_2022:.1f}"),
        ("xbGtTrendTwoSix", f"{gt_trend_2026:.1f}"),
        ("xbLeagueBatAvgTwoThreePlus", f"{league_bat_avg_23:.1f}"),
        ("xbLeagueSrTwoThreePlus", f"{league_sr_23:.1f}"),
        ("xbRcbFinalPct", f"{rcb_final_pct:.1f}\\%"),
        ("xbCskMiWinPct", f"{csk_mi_prob:.1f}\\%"),
        ("xbMatchPredictorMinPct", f"{pmin:.1f}\\%"),
        ("xbMatchPredictorMaxPct", f"{pmax:.1f}\\%"),
        ("xbScatterMinMatches", "20"),
        ("xbVenueBarMinMatches", "12"),
        ("xbBatMinBalls", "500"),
        ("xbBowlMinBalls", "200"),
        ("xbTopWicketTakers", "12"),
        ("xbDataTests", f"{n_data_tests}"),
        ("xbLongTitlesCount", f"{long_titles}"),
        ("xbRawColVisualsCount", f"{raw_col_visuals}"),
        ("xbDimPlayerBlankRows", f"{dp_blanks}"),
        ("xbFactBattingBlankRows", f"{fb_blanks}"),
        ("xbMissingYRefCount", "3"),
        ("xbRuleHeightLab", "12"),
        ("xbRuleHeightGen", "6"),
        ("xbTooltipWidth", "320"),
        ("xbTooltipHeight", "240"),
        ("xbChecksDaxQueries", "13"),
        ("xbSyncedSlicerPages", "10"),
        ("xbPageFourAxisStart", "50\\%"),
        ("xbPageFourAxisEnd", "80\\%"),
        ("xbRefHalf", "50\\%"),
        ("xbRefTen", "10\\%"),
        ("xbYearStart", "2008"),
        ("xbYearEnd", "2026"),
        ("xbImpactYear", "2023"),
        ("xbPreImpactEnd", "2022"),
        ("xbTwoOneSix", "2016"),
        ("xbEloTrainStart", "2009"),
        ("xbEloTrainEnd", "2021"),
        ("xbEloBaseline", "1500"),
        ("xbForecastYear", "2027"),
        ("xbForecastTeams", "10"),
        ("xbTopOrderPos", "1--3"),
        ("xbTopOrderSrRange", "153--157"),
        ("xbPowerplayOvers", "1--6"),
        ("xbMiddleOvers", "7--15"),
        ("xbDeathOvers", "16--20"),
        ("xbDeathStartOver", "16"),
        ("xbMaxOvers", "20"),
        ("xbOverOne", "1"),
        ("xbDemoMinutes", "8--10"),
        ("xbTopTwoGap", "two"),
        ("xbStaleAbsMeasures", abs_measures),
        ("xbStaleAbsPages", abs_pages),
        ("xbStaleReadmeRels", rm_rels),
        ("xbStaleReadmeMeasures", rm_measures),
        ("xbStaleReadmePages", rm_pages),
        ("xbStaleGuideTopMeasures", ig_measures_top),
        ("xbStaleGuidePages", ig_pages),
        ("xbStaleGuideRels", ig_rels),
        ("xbStaleGuideTableMeasures", ig_measures_tab),
    ]

    lines = ["% GENERATED by calc_xb.py - do not edit by hand"]
    for name, val in macros:
        lines.append(f"\\newcommand{{\\{name}}}{{{val}}}")
    OUT_TEX.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(macros)} macros to {OUT_TEX}")


if __name__ == "__main__":
    main()
