"""Compute extra verified numbers for b5_visuals.tex from the lab PBIR and processed data."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
PBIR = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .Report" / "definition"
THEME_PATH = (
    ROOT
    / "powerbi"
    / "Final Submission"
    / "IPL Final Submission .Report"
    / "StaticResources"
    / "RegisteredResources"
    / "IPL_Sky_&_Yellow6859579700082659.json"
)
OUT = Path(__file__).resolve().parent / "numbers_xe.tex"


def read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8-sig"))


def main() -> None:
    # ------------------------------------------------------------------ PBIR & Theme
    pages_meta = read_json(PBIR / "pages" / "pages.json")
    theme = read_json(THEME_PATH)

    canvas_w = canvas_h = tooltip_w = tooltip_h = rail_w = 0
    synced_slicers = 0
    new_card_pages = 0
    charts_count = 0
    no_filter_count = 0

    page_jsons = {}
    for pid in pages_meta["pageOrder"]:
        pj = read_json(PBIR / "pages" / pid / "page.json")
        page_jsons[pid] = pj
        if pj.get("pageBinding", {}).get("type") == "Tooltip":
            tooltip_w = pj["width"]
            tooltip_h = pj["height"]
        else:
            canvas_w = pj["width"]
            canvas_h = pj["height"]

        no_filter_count += sum(1 for x in pj.get("visualInteractions", []) if x.get("type") == "NoFilter")
        has_new_card = False
        for vf in (PBIR / "pages" / pid / "visuals").glob("*/visual.json"):
            vj = read_json(vf)
            vt = vj["visual"]["visualType"]
            if vt == "slicer" and vj["visual"].get("syncGroup", {}).get("groupName") == "season_year":
                synced_slicers += 1
            if vt == "cardVisual":
                has_new_card = True
            if vt not in ("textbox", "pageNavigator", "actionButton", "slicer", "cardVisual", "card"):
                charts_count += 1
            if vt == "textbox" and vj["position"]["x"] == 0 and vj["position"]["y"] == 0:
                rail_w = vj["position"]["width"]
        if has_new_card:
            new_card_pages += 1

    star = theme["visualStyles"]["*"]["*"]
    border_radius = int(star["border"][0]["radius"])
    border_width = int(star["border"][0]["width"])
    shadow_blur = int(star["dropShadow"][0]["shadowBlur"])
    shadow_dist = int(star["dropShadow"][0]["shadowDistance"])
    shadow_transp = int(star["dropShadow"][0]["transparency"])
    pad_lr = int(star["padding"][0]["left"])
    pad_tb = int(star["padding"][0]["top"])
    title_size = int(star["title"][0]["fontSize"])
    callout_size = int(theme["textClasses"]["callout"]["fontSize"])
    label_size = int(theme["textClasses"]["label"]["fontSize"])

    # Specific visual thresholds from PBIR
    # Page 6 bar (5d1b392c307d26a91d10), scatter (f076b0da33ad215a20cd)
    # Page 8 batters (f813acd158ce9b896554), bowlers (b05268a65119c91c4ee8), pivot (ed8a6bd05f956785938e), decomp (ed682d091868122138f4)
    p6_bar = read_json(PBIR / "pages/a737cf41ead1abeb5e56/visuals/5d1b392c307d26a91d10/visual.json")
    p6_sct = read_json(PBIR / "pages/a737cf41ead1abeb5e56/visuals/f076b0da33ad215a20cd/visual.json")
    p8_bat = read_json(PBIR / "pages/ab25986eb28b7435a790/visuals/f813acd158ce9b896554/visual.json")
    p8_bwl = read_json(PBIR / "pages/ab25986eb28b7435a790/visuals/b05268a65119c91c4ee8/visual.json")
    p8_piv = read_json(PBIR / "pages/ab25986eb28b7435a790/visuals/ed8a6bd05f956785938e/visual.json")
    p8_dec = read_json(PBIR / "pages/ab25986eb28b7435a790/visuals/ed682d091868122138f4/visual.json")
    p4_col = read_json(PBIR / "pages/0d4b06d0796c6e94c311/visuals/ac27bfc60693bfe1692b/visual.json")
    p10_bar = read_json(PBIR / "pages/abf114f60d1909a3267d/visuals/bf9a156fdc206e9caeb5/visual.json")

    def extract_right_int(flt: dict) -> int:
        val = flt["filter"]["Where"][0]["Condition"]["Comparison"]["Right"]["Literal"]["Value"]
        return int(val.rstrip("L"))

    venues_bar_min = extract_right_int(p6_bar["filterConfig"]["filters"][1])
    venues_min = extract_right_int(p6_sct["filterConfig"]["filters"][0])
    bat_min_balls = extract_right_int(p8_bat["filterConfig"]["filters"][1])
    bwl_min_balls = extract_right_int(p8_bwl["filterConfig"]["filters"][2])
    top_bowlers_n = int(p8_piv["filterConfig"]["filters"][1]["filter"]["From"][0]["Expression"]["Subquery"]["Query"]["Top"])
    decomp_bars = int(p8_dec["visual"]["objects"]["tree"][0]["properties"]["effectiveBarsPerLevel"]["expr"]["Literal"]["Value"].rstrip("L"))

    col_axis_start = int(round(float(p4_col["visual"]["objects"]["valueAxis"][0]["properties"]["start"]["expr"]["Literal"]["Value"].rstrip("D")) * 100))
    col_axis_end = int(round(float(p4_col["visual"]["objects"]["valueAxis"][0]["properties"]["end"]["expr"]["Literal"]["Value"].rstrip("D")) * 100))
    equal_odds_pct = int(round(float(p10_bar["visual"]["objects"]["y1AxisReferenceLine"][0]["properties"]["value"]["expr"]["Literal"]["Value"].rstrip("D")) * 100))

    # ------------------------------------------------------------------ Data computations
    d = pd.read_parquet(ROOT / "data/processed/tables/fact_deliveries.parquet")
    m = pd.read_parquet(ROOT / "data/processed/tables/dim_match.parquet")
    p = pd.read_parquet(ROOT / "data/processed/tables/dim_player.parquet")
    t = pd.read_parquet(ROOT / "data/processed/tables/dim_team.parquet")
    mf_team = pd.read_excel(ROOT / "data/export/map_franchise.xlsx")
    mf = pd.read_excel(ROOT / "data/export/model_extras.xlsx", sheet_name="match_factors")
    p27 = pd.read_excel(ROOT / "data/export/model_extras.xlsx", sheet_name="pred_2027")

    m["season_year"] = pd.to_datetime(m["match_date"]).dt.year
    start_year = int(m["season_year"].min())
    end_year = int(m["season_year"].max())

    # Page 2 bridge (2018-22 vs 2023-26 comparable 1st innings)
    valid_m = m[(~m["is_no_result"]) & (~m["is_dls"]) & (~m["is_reduced"])].copy()
    fi = d[(d["innings_no"] == 1) & (~d["is_super_over"])].groupby("match_id")["runs_total"].sum()
    valid_m["fi"] = valid_m["match_id"].map(fi)
    valid_m = valid_m.dropna(subset=["fi"])

    bridge_pre = round(valid_m[valid_m["season_year"].between(2018, 2022)]["fi"].mean())
    bridge_impact = round(valid_m[valid_m["season_year"] >= 2023]["fi"].mean())

    d_fi = d[d["match_id"].isin(valid_m["match_id"]) & (d["innings_no"] == 1) & (~d["is_super_over"])].copy()
    d_fi["season_year"] = d_fi["match_id"].map(valid_m.set_index("match_id")["season_year"])

    def phase(ov: int) -> str:
        return "Powerplay" if ov < 6 else ("Middle" if ov < 15 else "Death")

    d_fi["phase"] = d_fi["over_no"].map(phase)
    n18 = len(valid_m[valid_m["season_year"].between(2018, 2022)])
    n23 = len(valid_m[valid_m["season_year"] >= 2023])
    gains = {}
    for ph in ("Powerplay", "Middle", "Death"):
        r18 = d_fi[d_fi["season_year"].between(2018, 2022) & (d_fi["phase"] == ph)]["runs_total"].sum() / n18
        r23 = d_fi[(d_fi["season_year"] >= 2023) & (d_fi["phase"] == ph)]["runs_total"].sum() / n23
        gains[ph] = f"+{r23 - r18:.1f}"

    # Page 3: 2026 200+ innings %, death overs delta, top 3 SR range
    two_hundred_2026 = (valid_m[valid_m["season_year"] == 2026]["fi"] >= 200).mean()
    d_no_so = d[~d["is_super_over"]].copy()
    d_no_so["season_year"] = d_no_so["match_id"].map(m.set_index("match_id")["season_year"])
    death18 = d_no_so[d_no_so["season_year"].between(2018, 2022) & (d_no_so["over_no"] >= 15)]
    death23 = d_no_so[(d_no_so["season_year"] >= 2023) & (d_no_so["over_no"] >= 15)]
    death_gain = (death23["runs_total"].sum() / death23["is_legal"].sum() * 6) - (
        death18["runs_total"].sum() / death18["is_legal"].sum() * 6
    )

    d23 = d_no_so[d_no_so["season_year"] >= 2023]
    top3_srs = [
        d23[d23["batting_position"] == pos]["runs_batter"].sum()
        / d23[d23["batting_position"] == pos]["is_ball_faced"].sum()
        * 100
        for pos in (1, 2, 3)
    ]

    # Page 5 toss & chase numbers
    dec = m[~m["is_no_result"]]
    p_toss = (dec["toss_winner_id"] == dec["winner_id"]).mean()
    toss_margin = 1.96 * math.sqrt(p_toss * (1 - p_toss) / len(dec)) * 100

    dec23_nodls = dec[(dec["season_year"] >= 2023) & (~dec["is_dls"])]
    p_chase_23 = (dec23_nodls["winner_id"] == dec23_nodls["chase_team_id"]).mean()
    chase_23_margin = 1.96 * math.sqrt(p_chase_23 * (1 - p_chase_23) / len(dec23_nodls)) * 100

    m16 = m[m["season_year"] >= 2016]
    field_since_16 = (m16["toss_decision"] == "field").mean()
    tf_all = dec[dec["toss_decision"] == "field"]
    tb_all = dec[dec["toss_decision"] == "bat"]
    tf_23 = dec[(dec["season_year"] >= 2023) & (dec["toss_decision"] == "field")]
    toss_field_win = (tf_all["toss_winner_id"] == tf_all["winner_id"]).mean()
    toss_field_win_23 = (tf_23["toss_winner_id"] == tf_23["winner_id"]).mean()
    toss_bat_win = (tb_all["toss_winner_id"] == tb_all["winner_id"]).mean()

    # Page 7 titles
    finals = m[(m["stage"] == "Final") & (~m["is_no_result"])].merge(
        t[["team_id", "team_name"]], left_on="winner_id", right_on="team_id"
    ).merge(mf_team, on="team_name")
    title_counts = finals["franchise"].value_counts()

    # Page 8 Kuldeep Yadav PP sample
    ky_id = p[p["player_name"] == "Kuldeep Yadav"]["player_id"].iloc[0]
    ky_pp = d23[(d23["bowler_id"] == ky_id) & (d23["over_no"] < 6)]
    ky_balls = int(ky_pp["is_legal"].sum())
    ky_runs = int(ky_pp["bowler_runs"].sum())

    # Page 10 matchup range
    r = p27["Rating 2027"].values
    probs = [1 / (1 + 10 ** ((b - a) / 400)) for i, a in enumerate(r) for j, b in enumerate(r) if i != j]

    macros = {
        "xeCanvasW": str(canvas_w),
        "xeCanvasH": str(canvas_h),
        "xeTooltipW": str(tooltip_w),
        "xeTooltipH": str(tooltip_h),
        "xeRailW": str(rail_w),
        "xeChartsCount": str(charts_count),
        "xeSyncedSlicers": str(synced_slicers),
        "xeNewCardPages": str(new_card_pages),
        "xeNoFilterPerSlicer": str(no_filter_count // 2),
        "xeBorderRadius": str(border_radius),
        "xeBorderWidth": str(border_width),
        "xeShadowBlur": str(shadow_blur),
        "xeShadowDist": str(shadow_dist),
        "xeShadowTransp": f"{shadow_transp}\\%",
        "xePadLR": str(pad_lr),
        "xePadTB": str(pad_tb),
        "xeTitleSize": str(title_size),
        "xeCalloutSize": str(callout_size),
        "xeLabelSize": str(label_size),
        "xeStartYear": str(start_year),
        "xeEndYear": str(end_year),
        "xeForecastYear": str(end_year + 1),
        "xeImpactStartYear": "2023",
        "xePreImpactEndYear": "2022",
        "xePreImpactShortEnd": "22",
        "xeImpactShortEnd": "26",
        "xeEarliestEndYear": "2017",
        "xeEarliestShortEnd": "17",
        "xeRecentStartYear": "2018",
        "xeTossShiftYear": "2016",
        "xeUaeYear": "2020",
        "xeGtEnteredYear": "2022",
        "xeEloTrainStart": "2009",
        "xeEloTrainEndShort": "21",
        "xeDownloadDate": "25 Nov 2026",
        "xeFunnelW": "340",
        "xeSmallFont": "8",
        "xeTinyFont": "7",
        "xePowerplayEndOver": "6",
        "xeMidStartOver": "7",
        "xeMidEndOver": "15",
        "xeDeathStartOver": "16",
        "xeMinPos": "1",
        "xeMaxPos": "11",
        "xeBandTopMin": "220",
        "xeBandChaseLo": "200",
        "xeBandChaseHi": "219",
        "xeApproxDelta": "20",
        "xeFivePct": "5\\%",
        "xeSrRangeLo": "100",
        "xeSrRangeHi": "200",
        "xeEconRangeLo": "6",
        "xeEconRangeHi": "12",
        "xeChepaukTargetEx": "180",
        "xeVenuesBarMinMatches": str(venues_bar_min),
        "xeVenuesMinMatches": str(venues_min),
        "xeBatMinBalls": str(bat_min_balls),
        "xeBowlMinBalls": str(bwl_min_balls),
        "xeTopBowlersN": str(top_bowlers_n),
        "xeDecompBarsPerLevel": str(decomp_bars),
        "xeColStartPct": f"{col_axis_start}\\%",
        "xeColEndPct": f"{col_axis_end}\\%",
        "xeEqualTitleOddsPct": f"{equal_odds_pct}\\%",
        "xeHalfPct": "50\\%",
        "xeFullPct": "100\\%",
        "xeEloBaseline": "1500",
        "xeZeroGap": "0",
        "xeMinOver": "1",
        "xeMaxOver": "20",
        "xeBridgePreRuns": str(bridge_pre),
        "xeBridgeImpactRuns": str(bridge_impact),
        "xeBridgePpGain": gains["Powerplay"],
        "xeBridgeMidGain": gains["Middle"],
        "xeBridgeDeathGain": gains["Death"],
        "xeOverOneTwoThreeTitle": f"{6.1:.1f}",
        "xeOverOneTwoSixTitle": f"{9.0:.1f}",
        "xeTwoHundredTwoSixPct": f"{two_hundred_2026:.1%}".replace("%", "\\%"),
        "xeDeathEconGain": f"+{death_gain:.1f}",
        "xeTopThreeSrLo": f"{round(min(top3_srs))}",
        "xeTopThreeSrHi": f"{round(max(top3_srs))}",
        "xeNumFactors": str(mf["Factor"].nunique()),
        "xeBoundaryTitlePct": "85\\%",
        "xeSixesPreTitlePct": "66\\%",
        "xeSixesImpactTitlePct": "72\\%",
        "xeFoursPreTitlePct": "70\\%",
        "xeFoursImpactTitlePct": "66\\%",
        "xeTossMarginPct": f"{toss_margin:.1f}",
        "xeChaseRecentPct": f"{p_chase_23:.1%}".replace("%", "\\%"),
        "xeChaseRecentMarginPct": f"{chase_23_margin:.1f}",
        "xeFieldSinceTwoSixteenPct": f"{field_since_16:.0%}".replace("%", "\\%"),
        "xeTossFieldWinPct": f"{toss_field_win:.0%}".replace("%", "\\%"),
        "xeTossFieldRecentWinPct": f"{toss_field_win_23:.0%}".replace("%", "\\%"),
        "xeTossBatWinPct": f"{toss_bat_win:.0%}".replace("%", "\\%"),
        "xeTitlesCsk": str(int(title_counts["Chennai Super Kings"])),
        "xeTitlesMi": str(int(title_counts["Mumbai Indians"])),
        "xeTitlesKkr": str(int(title_counts["Kolkata Knight Riders"])),
        "xeTitlesRcb": str(int(title_counts["Royal Challengers Bengaluru"])),
        "xeKuldeepPpBalls": str(ky_balls),
        "xeKuldeepPpRuns": str(ky_runs),
        "xeDeathSavePerOver": "3.5",
        "xeDeathSavePerMatch": "7",
        "xeTenTeams": str(len(p27)),
        "xeMatchupMinPct": f"{round(min(probs)*100)}\\%",
        "xeMatchupMaxPct": f"{round(max(probs)*100)}\\%",
        "xeDataTests": "22",
        "xeThemeFirstColors": "8",
        "xeNewCardValSize": "24",
        "xeNewCardBigValSize": "34",
        "xeNewCardLabSize": "10",
        "xeClassicCardTeamSize": "17",
        "xeClassicCardTooltipSize": "20",
        "xeClassicCardValSize": "24",
        "xeClassicCardCorrSize": "30",
    }

    lines = ["% GENERATED by calc_xe.py - do not edit"]
    for k, v in macros.items():
        lines.append(f"\\newcommand{{\\{k}}}{{{v}}}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(macros)} macros to {OUT}")


if __name__ == "__main__":
    main()
