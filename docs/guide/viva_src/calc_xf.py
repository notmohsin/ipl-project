"""Compute extra verified numbers for docs/guide/viva_src/c_practice.tex (prefix: xf)."""
from __future__ import annotations

import pathlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[3]
DATA_EXPORT = ROOT / "data" / "export"
DATA_PROC = ROOT / "data" / "processed" / "tables"
OUT_TEX = pathlib.Path(__file__).resolve().parent / "numbers_xf.tex"


def main() -> None:
    dm = pd.read_parquet(DATA_PROC / "dim_match.parquet")
    fd = pd.read_parquet(DATA_PROC / "fact_deliveries.parquet")
    dp = pd.read_parquet(DATA_PROC / "dim_player.parquet")
    dp_xlsx = pd.read_excel(DATA_EXPORT / "dim_player.xlsx")
    fbi_xlsx = pd.read_excel(DATA_EXPORT / "fact_batting_innings.xlsx")
    dt = pd.read_excel(DATA_EXPORT / "dim_team.xlsx").merge(
        pd.read_excel(DATA_EXPORT / "map_franchise.xlsx"), on="team_name", how="left"
    )
    dv = pd.read_excel(DATA_EXPORT / "dim_venue.xlsx").merge(
        pd.read_excel(DATA_EXPORT / "map_venue.xlsx"), on="venue_name", how="left"
    )
    dsb = pd.read_excel(DATA_EXPORT / "model_extras.xlsx", sheet_name="dim_score_band")
    p27 = pd.read_excel(DATA_EXPORT / "model_extras.xlsx", sheet_name="pred_2027")
    dopp = pd.read_excel(DATA_EXPORT / "model_extras.xlsx", sheet_name="dim_opponent")

    # Build dim_season exactly as in Power Query
    dm["match_date"] = pd.to_datetime(dm["match_date"])
    ds = dm.groupby("season_label", as_index=False)["match_date"].min()
    ds["season_year"] = ds["match_date"].dt.year
    dm = dm.merge(ds[["season_label", "season_year"]], on="season_label", how="left")

    macros: dict[str, str] = {}

    # 1. Run Rate for Royal Challengers Bengaluru in 2024
    rcb_rows = dt[dt["franchise"] == "Royal Challengers Bengaluru"]
    rcb_ids = set(rcb_rows["team_id"].tolist())
    dm_2024_ids = set(dm[dm["season_year"] == 2024]["match_id"].tolist())
    fd_rcb_24 = fd[
        (fd["match_id"].isin(dm_2024_ids))
        & (fd["batting_team_id"].isin(rcb_ids))
        & (~fd["is_super_over"])
    ]
    rcb_runs_24 = int(fd_rcb_24["runs_total"].sum())
    rcb_balls_24 = int(fd_rcb_24[fd_rcb_24["is_legal"]].shape[0])
    rcb_rr_24 = rcb_runs_24 / rcb_balls_24 * 6.0
    macros["xfRcbRawIds"] = str(len(rcb_rows))
    macros["xfRcbRunsTwoFour"] = f"{rcb_runs_24:,}"
    macros["xfRcbBallsTwoFour"] = f"{rcb_balls_24:,}"
    macros["xfRcbRrTwoFour"] = f"{rcb_rr_24:.2f}"

    # 2. Win % for Chennai Super Kings (all seasons)
    csk_ids = set(dt[dt["franchise"] == "Chennai Super Kings"]["team_id"].tolist())
    csk_all = dm[dm["team1_id"].isin(csk_ids) | dm["team2_id"].isin(csk_ids)]
    csk_dec = csk_all[~csk_all["is_no_result"]]
    csk_wins = int(csk_all[csk_all["winner_id"].isin(csk_ids)].shape[0])
    csk_dec_n = int(csk_dec.shape[0])
    macros["xfCskWins"] = f"{csk_wins:,}"
    macros["xfCskDecided"] = f"{csk_dec_n:,}"
    macros["xfCskTotalMatches"] = f"{len(csk_all):,}"
    macros["xfCskNrMatches"] = f"{len(csk_all) - csk_dec_n:,}"
    macros["xfCskWinPct"] = f"{csk_wins / csk_dec_n * 100:.1f}\\%"

    # Also MI for H2H and reference
    mi_ids = set(dt[dt["franchise"] == "Mumbai Indians"]["team_id"].tolist())

    # 3. Bumrah Death overs 2023-2026
    bum_id = dp[dp["player_name"] == "JJ Bumrah"]["player_id"].iloc[0]
    dm_23_26_ids = set(dm[dm["season_year"] >= 2023]["match_id"].tolist())
    fd_bum = fd[
        (fd["match_id"].isin(dm_23_26_ids))
        & (fd["bowler_id"] == bum_id)
        & (fd["over_no"] >= 15)
        & (~fd["is_super_over"])
    ]
    bum_runs = int(fd_bum["bowler_runs"].sum())
    bum_balls = int(fd_bum[fd_bum["is_legal"]].shape[0])
    bum_wkts = int(fd_bum[fd_bum["is_bowler_wicket"]].shape[0])
    macros["xfBumrahRunsTwoThreePlus"] = f"{bum_runs:,}"
    macros["xfBumrahBallsTwoThreePlus"] = f"{bum_balls:,}"
    macros["xfBumrahWktsTwoThreePlus"] = f"{bum_wkts:,}"
    macros["xfBumrahEconTwoThreePlusTwoDec"] = f"{bum_runs / bum_balls * 6.0:.2f}"
    macros["xfBumrahSrTwoThreePlus"] = f"{bum_balls / bum_wkts:.1f}"

    # 4. H2H Win % (TREATAS): CSK vs MI
    h2h = dm[
        (~dm["is_no_result"])
        & (
            (dm["team1_id"].isin(csk_ids) & dm["team2_id"].isin(mi_ids))
            | (dm["team1_id"].isin(mi_ids) & dm["team2_id"].isin(csk_ids))
        )
    ]
    csk_wins_mi = int(h2h[h2h["winner_id"].isin(csk_ids)].shape[0])
    macros["xfHToHMatchesCskMi"] = str(len(h2h))
    macros["xfHToHWinsCskMi"] = str(csk_wins_mi)
    macros["xfHToHWinPctCskMi"] = f"{csk_wins_mi / len(h2h) * 100:.1f}\\%"
    macros["xfHToHMinThreshold"] = "8"

    # 5. Chase Win % by Band: 200-219 in 2023-26 Impact Player
    b200 = dsb[dsb["Band Min"] == 200].iloc[0]
    bmin, bmax = int(b200["Band Min"]), int(b200["Band Max"])
    valid_23_26 = dm[
        (~dm["is_no_result"])
        & (~dm["is_dls"])
        & (~dm["is_reduced"])
        & (dm["season_year"] >= 2023)
    ]
    fi_all = fd[fd["innings_no"] == 1].groupby("match_id", as_index=False)["runs_total"].sum()
    m_band = valid_23_26.merge(fi_all, on="match_id", how="inner")
    m_200 = m_band[(m_band["runs_total"] >= bmin) & (m_band["runs_total"] < bmax)]
    m_200_chased = m_200[m_200["winner_id"] == m_200["chase_team_id"]]
    macros["xfBandTwoHundredMin"] = str(bmin)
    macros["xfBandTwoHundredMax"] = str(bmax)
    macros["xfBandTwoHundredInBandTwoThreePlus"] = str(len(m_200))
    macros["xfBandTwoHundredChasedTwoThreePlus"] = str(len(m_200_chased))
    macros["xfBandTwoHundredChasePctTwoThreePlus"] = f"{len(m_200_chased) / len(m_200) * 100:.1f}\\%"

    # 6. Pre-2023 Trend Forecast: overall and Gujarat Titans collapse
    valid_pre = dm[
        (~dm["is_no_result"])
        & (~dm["is_dls"])
        & (~dm["is_reduced"])
        & (dm["season_year"] <= 2022)
    ].merge(fi_all, on="match_id", how="inner")
    by_yr = valid_pre.groupby("season_year")["runs_total"].mean()
    slope_all, intercept_all = np.polyfit(by_yr.index.values, by_yr.values, 1)
    fc_2026 = slope_all * 2026 + intercept_all
    valid_26 = dm[
        (~dm["is_no_result"])
        & (~dm["is_dls"])
        & (~dm["is_reduced"])
        & (dm["season_year"] == 2026)
    ].merge(fi_all, on="match_id", how="inner")
    actual_2026 = valid_26["runs_total"].mean()

    gt_ids = set(dt[dt["franchise"] == "Gujarat Titans"]["team_id"].tolist())
    fi_gt = fd[(fd["innings_no"] == 1) & (fd["batting_team_id"].isin(gt_ids))].groupby(
        "match_id", as_index=False
    )["runs_total"].sum()
    gt_pre = dm[
        (~dm["is_no_result"])
        & (~dm["is_dls"])
        & (~dm["is_reduced"])
        & (dm["season_year"] <= 2022)
    ].merge(fi_gt, on="match_id", how="inner")
    gt_2022_mean = float(gt_pre["runs_total"].mean())
    x_pre = np.arange(2008, 2023)
    y_gt = np.zeros_like(x_pre, dtype=float)
    y_gt[-1] = gt_2022_mean
    s_gt, i_gt = np.polyfit(x_pre, y_gt, 1)

    macros["xfTrendSlope"] = f"{slope_all:.3f}"
    macros["xfTrendTwoSix"] = f"{fc_2026:.1f}"
    macros["xfActualTwoSix"] = f"{actual_2026:.1f}"
    macros["xfGtTwoTwoValidBatFirst"] = str(len(gt_pre))
    macros["xfGtTwoTwoAvgFi"] = f"{gt_2022_mean:.1f}"
    macros["xfGtPreSeasonsBlank"] = "14"
    macros["xfGtCollapsedTwoTwo"] = f"{s_gt * 2022 + i_gt:.1f}"
    macros["xfGtCollapsedTwoSix"] = f"{s_gt * 2026 + i_gt:.1f}"

    # 7. Chasing Win % denominators & Jaipur
    jaipur_vids = set(dv[dv["venue"] == "Sawai Mansingh Stadium"]["venue_id"].tolist())
    m_no_dls = dm[(~dm["is_no_result"]) & (~dm["is_dls"])]
    j_no_dls = m_no_dls[m_no_dls["venue_id"].isin(jaipur_vids)]
    j_chase_wins = int((j_no_dls["winner_id"] == j_no_dls["chase_team_id"]).sum())
    j_valid_fi = dm[
        (~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"]) & (dm["venue_id"].isin(jaipur_vids))
    ].merge(fi_all, on="match_id", how="inner")
    macros["xfJaipurDecidedNoDls"] = str(len(j_no_dls))
    macros["xfJaipurChaseWins"] = str(j_chase_wins)
    macros["xfJaipurAvgFiAll"] = f"{j_valid_fi['runs_total'].mean():.1f}"
    macros["xfLeagueChaseWinsNoDls"] = f"{int((m_no_dls['winner_id'] == m_no_dls['chase_team_id']).sum()):,}"
    macros["xfLeagueDecidedNoDls"] = f"{len(m_no_dls):,}"
    macros["xfLeagueDlsExcludedFromChase"] = str(int((~dm["is_no_result"] & dm["is_dls"]).sum()))
    macros["xfLeagueReducedOnlyExcluded"] = str(int(len(m_no_dls) - len(dm[(~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])])))

    # 8. Page 10 & filter thresholds & blank rows check
    csk_row27 = p27[p27["Franchise"] == "Chennai Super Kings"].iloc[0]
    csk_r27 = float(csk_row27["Rating 2027"])
    mi_r27 = float(dopp[dopp["Opponent"] == "Mumbai Indians"]["Opponent Rating"].iloc[0])
    rcb_row27 = p27[p27["Franchise"] == "Royal Challengers Bengaluru"].iloc[0]
    csk_vs_mi_prob = 1.0 / (1.0 + 10.0 ** ((mi_r27 - csk_r27) / 400.0))
    macros["xfRcbEloTwoSixEnd"] = f"{rcb_row27['Elo 2026 End']:.1f}"
    macros["xfRcbRatingTwoSeven"] = f"{rcb_row27['Rating 2027']:.0f}"
    macros["xfRcbFinalPct"] = f"{rcb_row27['Final %'] * 100:.1f}\\%"
    macros["xfCskRatingTwoSeven"] = f"{csk_r27:.0f}"
    macros["xfCskPlayoffsPct"] = f"{csk_row27['Playoffs %'] * 100:.1f}\\%"
    macros["xfCskFinalPct"] = f"{csk_row27['Final %'] * 100:.1f}\\%"
    macros["xfCskTitlePct"] = f"{csk_row27['Title %'] * 100:.1f}\\%"
    macros["xfMiRatingTwoSeven"] = f"{mi_r27:.0f}"
    macros["xfCskVsMiWinProb"] = f"{csk_vs_mi_prob * 100:.1f}\\%"

    # Blank rows in Excel exports
    macros["xfDimPlayerBlankRows"] = str(int(dp_xlsx["player_id"].isna().sum()))
    macros["xfFactBatBlankRows"] = str(int(fbi_xlsx["batting_innings_id"].isna().sum()))

    # Static report filter constants (as verified in PBIR/TMDL)
    macros["xfCskTitles"] = "5"
    macros["xfMiTitles"] = "5"
    macros["xfKkrTitles"] = "3"
    macros["xfRcbTitles"] = "2"
    macros["xfPageFiveMinYear"] = "2018"
    macros["xfPageEightMinYear"] = "2023"
    macros["xfPageEightMinBallsBat"] = "500"
    macros["xfPageEightMinBallsBowl"] = "200"
    macros["xfPageEightTopBowlers"] = "12"
    macros["xfPageSixMinMatchesBar"] = "12"
    macros["xfPageSixMinMatchesScatter"] = "20"
    macros["xfPageEightTwoTwoYear"] = "2022"
    macros["xfYrStart"] = "2008"
    macros["xfYrEnd"] = "2026"
    macros["xfYrForecast"] = "2027"
    macros["xfYrTwoFour"] = "2024"
    macros["xfEloBase"] = "1500"
    macros["xfFiftyPct"] = "50\\%"
    macros["xfTenPct"] = "10\\%"

    # Pairwise min/max win probability across 2027 ratings
    ratings = p27["Rating 2027"].to_numpy(dtype=float)
    probs = [
        1.0 / (1.0 + 10.0 ** ((b - a) / 400.0))
        for i, a in enumerate(ratings)
        for j, b in enumerate(ratings)
        if i != j
    ]
    macros["xfPairwiseMinPct"] = f"{min(probs) * 100:.0f}\\%"
    macros["xfPairwiseMaxPct"] = f"{max(probs) * 100:.0f}\\%"

    # Waterfall & toss field-first verification
    valid_wf = dm[(~dm["is_no_result"]) & (~dm["is_dls"]) & (~dm["is_reduced"])].merge(fi_all, on="match_id", how="inner")
    wf_pre = float(valid_wf[(valid_wf["season_year"] >= 2018) & (valid_wf["season_year"] <= 2022)]["runs_total"].mean())
    wf_post = float(valid_wf[valid_wf["season_year"] >= 2023]["runs_total"].mean())
    ff_16 = dm[dm["season_year"] >= 2016]
    ff_16_pct = (ff_16["toss_decision"] == "field").mean() * 100.0
    macros["xfWfPre"] = f"{wf_pre:.0f}"
    macros["xfWfPost"] = f"{wf_post:.0f}"
    macros["xfWfDiff"] = f"{wf_post - wf_pre:.0f}"
    macros["xfFieldFirstSinceTwoOneSix"] = f"{ff_16_pct:.0f}\\%"
    macros["xfOverOne"] = "1"
    macros["xfOverTwenty"] = "20"
    macros["xfYrTwoOneSix"] = "2016"
    macros["xfYrTwoTwoOne"] = "2021"
    macros["xfBallsPerInnings"] = "120"
    macros["xfTwoTwentyScore"] = "220"
    macros["xfAlphaFivePct"] = "5\\%"
    macros["xfMatrixWidthPx"] = "640"
    macros["xfMinBallsPhase"] = "30"

    # Count automated tests in tests/test_data.py (via pytest collection)
    import subprocess
    res = subprocess.run(
        [str(ROOT / ".venv" / "bin" / "pytest"), "--collect-only", "-q", str(ROOT / "tests" / "test_data.py")],
        capture_output=True, text=True, check=True,
    )
    collected = [ln for ln in res.stdout.splitlines() if "::test_" in ln]
    macros["xfDataTests"] = str(len(collected))

    lines = ["% GENERATED by docs/guide/viva_src/calc_xf.py - do not edit"]
    for k, v in macros.items():
        lines.append(f"\\newcommand{{\\{k}}}{{{v}}}")
    OUT_TEX.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(macros)} macros to {OUT_TEX}")
    for k, v in macros.items():
        print(f"  \\{k} = {v}")


if __name__ == "__main__":
    main()
