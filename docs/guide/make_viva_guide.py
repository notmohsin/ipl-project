"""Generate factual LaTeX reference sections, appendices, and macros for the viva guide.

    .venv/bin/python docs/guide/make_viva_guide.py

Reads the student's lab build directly (TMDL + PBIR JSON) as the source of truth:
  powerbi/Final Submission/IPL Final Submission .SemanticModel/definition/
  powerbi/Final Submission/IPL Final Submission .Report/definition/
  powerbi/Final Submission/IPL Final Submission .Report/StaticResources/RegisteredResources/
and imports data-side recomputations from docs/guide/viva_data.py.

Writes ONLY into docs/guide/viva/ (never modifies deviations.md, powerbi/, src/, or data/).
"""

from __future__ import annotations

import json
import re
import sys
import textwrap
from collections import OrderedDict, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUIDE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(GUIDE_DIR))

import viva_data  # noqa: E402

LAB_SM = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .SemanticModel" / "definition"
LAB_REP = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .Report" / "definition"
LAB_RES = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .Report" / "StaticResources" / "RegisteredResources"
OUT = GUIDE_DIR / "viva"

TEX_HEADER = "% GENERATED - do not edit\n"
TXT_HEADER = "# GENERATED - do not edit\n"

EXPECTED_UNUSED_MEASURES = sorted([
    "Appearances", "Best Figures", "Boundary %", "Bowling Average", "Catches",
    "DRS Overturned %", "DRS Reviews", "Dot Ball %", "Dot Balls",
    "Expected Wins 2027", "Field First %", "Fifties", "Final Odds",
    "Five-Wicket Hauls", "Fours", "H2H Matches", "H2H Win %",
    "Highest Score", "Highest Team Total", "Hundreds", "Impact Subs",
    "Innings Batted", "League Batting Average", "Lower Order Runs %",
    "Matches Played", "Picks Winner CI High", "Picks Winner CI Low",
    "Pre-2023 Trend Forecast (fixed)", "Run Rate Prev Season",
    "Run Rate YoY Change", "Runs Run", "Runs from Extras",
    "Runs from Fours", "Runs from Sixes", "Scorecard Matches",
    "Six Run Share",
])

EXPECTED_UNUSED_TABLES = sorted([
    "fact_team_innings",
    "fact_batting_innings",
    "fact_bowling_innings",
    "fact_fielding",
    "fact_reviews",
])

# ----------------------------------------------------------------------------- LaTeX escaping & helpers
UNI = {
    "–": "--", "—": "---", "→": r"$\rightarrow$", "←": r"$\leftarrow$",
    "×": r"$\times$", "≥": r"$\geq$", "≤": r"$\leq$", "−": r"$-$",
    "·": r"\textperiodcentered{}", "±": r"$\pm$", "…": r"\ldots{}",
    "’": "'", "‘": "`", "“": "``", "”": "''", "é": r"\'e",
    "ç": r"\c{c}", "≈": r"$\approx$", "↔": r"$\leftrightarrow$",
}

ASCII_CODE_MAP = {
    "–": "--", "—": "---", "’": "'", "‘": "`", "“": '"', "”": '"',
    "→": "->", "←": "<-", "×": "x", "≥": ">=", "≤": "<=", "−": "-",
    "·": ".", "±": "+/-", "…": "...", "é": "e", "ç": "c", "≈": "~=",
    "↔": "<->",
}


def esc(s) -> str:
    out = []
    for ch in str(s):
        if ch == "\\":
            out.append(r"\textbackslash{}")
        elif ch in "&%$#_{}":
            out.append("\\" + ch)
        elif ch == "~":
            out.append(r"\textasciitilde{}")
        elif ch == "^":
            out.append(r"\textasciicircum{}")
        elif ch == "<":
            out.append(r"\textless{}")
        elif ch == ">":
            out.append(r"\textgreater{}")
        elif ch == "|":
            out.append(r"\textbar{}")
        elif ord(ch) > 127:
            out.append(UNI.get(ch, ch))
        else:
            out.append(ch)
    return "".join(out)


def code_ascii(s: str) -> str:
    s = s.replace("\t", "    ")
    out = []
    for ch in s:
        if ord(ch) > 127:
            out.append(ASCII_CODE_MAP.get(ch, "?"))
        else:
            out.append(ch)
    return "".join(out)


def tt(s) -> str:
    return r"\code{" + esc(s) + "}"


def tt_wrap(s) -> str:
    """Monospace code that allows line breaks at camelCase boundaries and punctuation."""
    txt = esc(s)
    # Break after punctuation and before uppercase letters in camelCase identifiers
    txt = re.sub(r"([a-z])([A-Z])", r"\1\\allowbreak{}\2", txt)
    txt = re.sub(r"([;,\[\]=])", r"\1\\allowbreak{}", txt)
    return r"\code{" + txt + "}"


def rp(width: str) -> str:
    return r">{\raggedright\arraybackslash}p{" + width + "}"


def typed(s) -> str:
    return r"\typed{" + esc(s) + "}"


def hexc(h: str) -> str:
    return r"\texttt{" + esc(h.upper()) + "}"


def num_fmt(x) -> str:
    if isinstance(x, bool):
        return "True" if x else "False"
    if isinstance(x, float):
        return f"{x:g}"
    return str(x)


def read_utf8(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def read_json(path: Path):
    return json.loads(read_utf8(path))


def write_tex(filename: str, body: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / filename).write_text(TEX_HEADER + body.rstrip() + "\n", encoding="utf-8")


def write_txt(filename: str, body: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / filename).write_text(TXT_HEADER + body.rstrip() + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- Metadata & descriptions
TABLE_META = {
    "dim_batting_position": ("Batting positions 1--11 and their group (Top order, Middle order, Lower order)", "Dimension (loaded as-is)"),
    "dim_date": ("Calendar dates 2008-01-01 to 2026-12-31 with Year, Month, Weekday", "DAX calculated date dimension"),
    "dim_match": ("One row per IPL match: date, teams, toss, result, stage, match flags", "Dimension / match header (Power Query cleaned)"),
    "dim_opponent": ("The 10 active 2027 franchises as Team B for matchup simulation", "Disconnected parameter dimension"),
    "dim_phase": ("Overs 0--19 (display 1--20) mapped to Powerplay, Middle, Death", "Dimension (Power Query generated)"),
    "dim_player": ("One row per player (Cricsheet registry ID, name, career span)", "Dimension (PQ cleaned: Remove blank rows)"),
    "dim_score_band": ("Six 1st-innings score bands (<140 to 220+) with min/max bounds", "Disconnected parameter dimension"),
    "dim_season": ("One row per IPL season (2008--2026) with edition and era labels", "Dimension (PQ Group By on dim_match)"),
    "dim_team": ("The 19 raw Cricsheet team names merged into 15 franchises", "Dimension (PQ merged with map_franchise)"),
    "dim_venue": ("The 41 raw ground names merged into 36 standardised venues", "Dimension (PQ merged with map_venue)"),
    "dim_wicket_kind": ("Dismissal kinds (caught, bowled, run out, etc.) and bowler credit", "Dimension (loaded as-is)"),
    "elo_season": ("Season-end Elo rating and rank per franchise and season", "Model extras table (loaded as-is)"),
    "fact_appearances": ("One row per player per match (including impact_sub_in flag)", "Fact table (used on Page 3)"),
    "fact_batting_innings": ("One row per batter per innings (runs, balls, 4s, 6s, 50/100)", "Fact table (unused; PQ Remove blank rows)"),
    "fact_bowling_innings": ("One row per bowler per innings (overs, runs, wickets, figures)", "Fact table (unused on pages)"),
    "fact_deliveries": ("One row per ball bowled across all IPL matches (grain: delivery)", "Core fact table (drives most visuals)"),
    "fact_fielding": ("One row per fielding dismissal (catches, stumpings, run-outs)", "Fact table (unused on pages)"),
    "fact_reviews": ("One row per DRS review (2018--2026): umpire, call, overturned", "Fact table (unused on pages)"),
    "fact_team_innings": ("One row per team innings (totals, wickets, extras, overs)", "Fact table (unused on pages)"),
    "match_factors": ("Winner vs loser edge win rates across 11 factors and 3 eras", "Disconnected summary table"),
    "model_scorecard": ("Six predictors vs winner accuracy and Wilson CIs on 2022--26", "Disconnected summary table"),
    "pred_2027": ("Ten 2027 franchises: 2026 end Elo, 2027 rating, simulated odds", "Forecast table (one side of path/elo)"),
    "pred_2027_path": ("Long form of pred_2027 stage odds (playoffs, final, title)", "Forecast detail (many side to pred_2027)"),
    "team_season": ("One row per franchise-season: run-rate gap, win %, champion flag", "Season summary fact (linked only to dim_season)"),
    "_Measures": ("Single dummy column holding all 100 DAX measures", "Measure container table"),
}

FMT_DESC = {
    "#,0": "Whole number (\\code{\\#,0})",
    "0": "Whole number (\\code{0})",
    "0.0": "Decimal, 1 place (\\code{0.0})",
    "0.00": "Decimal, 2 places (\\code{0.00})",
    "0.0%": "Percentage, 1 place (\\code{0.0\\%})",
    "+0.0;-0.0;0.0": "Signed decimal, 1 place (\\code{+0.0;-0.0;0.0})",
    "+0.00;-0.00;0.00": "Signed decimal, 2 places (\\code{+0.00;-0.00;0.00})",
    None: "Text / unformatted",
}

MEASURE_MEANINGS = {
    "Total Runs": "Total runs (bat + extras) excluding super overs.",
    "Batter Runs": "Runs off the bat excluding super overs.",
    "Legal Balls": "Legal deliveries (no wides/no-balls) excluding super overs.",
    "Balls Faced": "Balls faced by batters (excludes wides) excluding super overs.",
    "Fours": "Count of four-run boundaries excluding super overs.",
    "Sixes": "Count of six-run boundaries excluding super overs.",
    "Dot Balls": "Legal deliveries with zero total runs excluding super overs.",
    "Matches": "Row count of dim_match in filter context (ignores dim_team).",
    "Matches (balls)": "Distinct matches in fact_deliveries (respects batting team).",
    "Seasons": "Distinct seasons with deliveries in current filter context.",
    "Run Rate": "Total runs per 6 legal balls.",
    "Strike Rate": "Batter runs per 100 balls faced.",
    "Boundary %": "Share of legal balls that were fours or sixes.",
    "Dot Ball %": "Share of legal balls that were dot balls.",
    "Sixes per Match": "Average sixes hit per match in fact_deliveries.",
    "Dismissals": "Dismissals in non-super-overs via inactive player_out_id link.",
    "Batting Average": "Batter runs per dismissal.",
    "Lower Order Runs %": "Share of batter runs scored by batting position group 4.",
    "Runs Conceded": "Bowler runs conceded via inactive bowler_id link.",
    "Balls Bowled": "Legal balls bowled via inactive bowler_id link.",
    "Bowler Wickets": "Bowler-credited wickets via inactive bowler_id link.",
    "Economy": "Runs conceded per 6 balls bowled.",
    "Bowling Average": "Runs conceded per bowler wicket.",
    "Bowling Strike Rate": "Balls bowled per bowler wicket.",
    "League Economy": "Economy across all players (REMOVEFILTERS on dim_player).",
    "Run Rate Conceded": "Run rate conceded via inactive bowling_team_id link.",
    "Wins": "Matches won via inactive dim_match[winner_id] link.",
    "Matches Played": "Matches in dim_match where selected team is team1 or team2.",
    "Decided Matches Played": "Non-no-result matches played by selected team.",
    "Win %": "Wins divided by decided matches played.",
    "Titles": "Wins in matches where stage equals Final.",
    "Avg First Innings Total": "Mean 1st-innings runs across valid full-length matches.",
    "200+ Innings %": "Share of valid 1st innings reaching 200 or more runs.",
    "Field First %": "Share of matches where toss winner chose to field.",
    "Toss Winner Win %": "Share of decided matches won by the toss winner.",
    "Chasing Win %": "Share of non-DLS decided matches won by chasing side.",
    "Run Rate Prev Season": "Run Rate in season_year - 1 (REMOVEFILTERS dim_season).",
    "Run Rate YoY Change": "Year-over-year change in Run Rate vs previous season.",
    "Pre-2023 Trend Forecast": "LINESTX linear trend fitted on 2008--2022 Avg 1st Innings Total.",
    "Pre-2023 Trend Forecast (fixed)": "Hardcoded slope/intercept fallback for Pre-2023 Trend Forecast.",
    "Above Trend": "Avg First Innings Total minus Pre-2023 Trend Forecast.",
    "Era Colour": "Hex gold (#E8A800) for >=2023, steel blue (#7FA6CC) earlier.",
    "Selected Player": "Selected player name or 'All players'.",
    "Selected Franchise": "Selected franchise name or 'All franchises'.",
    "No-Result Matches": "Matches where is_no_result is TRUE.",
    "DLS Matches": "Matches decided via Duckworth-Lewis-Stern (is_dls TRUE).",
    "Tied Matches": "Matches ending in a tie (is_tie TRUE).",
    "Reduced-Overs Matches": "Matches with reduced scheduled overs (is_reduced TRUE).",
    "Super Over Matches": "Matches containing at least one super over.",
    "Fifties": "Scores of 50--99 in fact_batting_innings (excl. super overs).",
    "Hundreds": "Scores of 100+ in fact_batting_innings (excl. super overs).",
    "Highest Score": "Max individual score in fact_batting_innings (excl. super overs).",
    "Innings Batted": "Rows in fact_batting_innings excluding super overs.",
    "Best Figures": "Best bowling figures (most wickets, fewest runs) excl. super overs.",
    "Five-Wicket Hauls": "Bowling spells with >=5 wickets excl. super overs.",
    "Highest Team Total": "Max team innings runs in fact_team_innings (excl. super overs).",
    "Impact Subs": "Duplicate of Impact Sub Appearances (impact_sub_in TRUE).",
    "Impact Sub Appearances": "Count of fact_appearances rows with impact_sub_in TRUE.",
    "Appearances": "Total player-match appearances in fact_appearances.",
    "Catches": "Caught and caught-and-bowled dismissals in fact_fielding.",
    "DRS Reviews": "Total DRS reviews in fact_reviews.",
    "DRS Overturned %": "Share of DRS reviews where is_upheld is TRUE.",
    "First Innings in Band": "Valid 1st innings falling inside selected dim_score_band range.",
    "First Innings in Band %": "Share of valid 1st innings in selected score band.",
    "Chase Win % by Band": "Chasing win % within selected 1st-innings score band.",
    "First Innings Runs per Match": "Phase-sliceable 1st-innings runs per valid match (for waterfall).",
    "Runs from Sixes": "6 times count of sixes.",
    "Runs from Fours": "4 times count of fours.",
    "Runs from Extras": "Sum of runs_extras excluding super overs.",
    "Runs Run": "Total runs minus runs from sixes, fours, and extras.",
    "Six Run Share": "Runs from sixes divided by Total Runs.",
    "Runs per Over": "Alias of Run Rate formatted to 1 decimal place.",
    "League Strike Rate": "Strike Rate across all players (REMOVEFILTERS dim_player).",
    "League Batting Average": "Batting Average across all players (REMOVEFILTERS dim_player).",
    "League Avg First Innings": "Avg First Innings Total across all venues (REMOVEFILTERS dim_venue).",
    "H2H Matches": "Decided matches between selected franchise and dim_opponent.",
    "H2H Win %": "Win % vs dim_opponent (blank if fewer than 8 matches).",
    "Title Odds": "Sum of pred_2027[Title %] for selected franchise(s).",
    "Final Odds": "Sum of pred_2027[Final %].",
    "Playoff Odds": "Sum of pred_2027[Playoffs %].",
    "Expected Wins 2027": "Sum of pred_2027[Expected Wins].",
    "Rating 2027": "Average 2027 starting Elo rating from pred_2027.",
    "Predicted Champion": "Franchise ranked #1 in pred_2027 (RCB).",
    "Champion Title Odds": "Title Odds of #1 ranked franchise (16.5%).",
    "Forecast Colour": "Hex gold (#E8A800) for rank 1, steel blue (#7FA6CC) otherwise.",
    "Stage Probability": "Selected franchise's path probability, or #1's when none selected.",
    "Path Title": "Dynamic funnel title for selected franchise or predicted champion.",
    "Team A Win Probability": "Elo win probability of pred_2027 team A vs dim_opponent team B.",
    "Matchup Label": "Dynamic gauge title showing Team A short v Team B short.",
    "Elo Rating": "Average season-end Elo rating from elo_season.",
    "Picks Winner %": "Average Picks Winner % from model_scorecard.",
    "Picks Winner CI Low": "Average lower 95% Wilson CI from model_scorecard.",
    "Picks Winner CI High": "Average upper 95% Wilson CI from model_scorecard.",
    "Scorecard Matches": "Sum of Matches in model_scorecard.",
    "Factor Win %": "Average Win % With Edge from match_factors.",
    "Run Rate Gap": "Average Run Rate Gap (For minus Against) from team_season.",
    "Season Win %": "Average Season Win % from team_season.",
    "Gap Win Correlation": "Pearson r between Run Rate Gap and Season Win % in team_season.",
    "Champions With Top Gap": "Count of champions ranked 1st or 2nd in Run Rate Gap (16 of 19).",
    "Champion Colour": "Hex gold (#E8A800) if team_season[Champion] is TRUE, else #7FA6CC.",
}


# ----------------------------------------------------------------------------- TMDL parsers
def parse_tmdl_ident(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1].replace("''", "'")
    return raw


def parse_tables() -> OrderedDict:
    tables = OrderedDict()
    for tp in sorted((LAB_SM / "tables").glob("*.tmdl")):
        tname = tp.stem
        lines = read_utf8(tp).splitlines()
        cols = []
        measures = []
        partitions = []
        data_category = None
        cur_col = None
        cur_meas = None
        cur_part = None
        in_source = False
        in_backticks = False

        for ln in lines:
            if in_backticks:
                if ln.strip() == "```":
                    in_backticks = False
                    in_source = False
                else:
                    cur_part["source_lines"].append(ln)
                continue

            if not ln.strip():
                if cur_meas and cur_meas["expr_lines"]:
                    cur_meas["expr_lines"].append("")
                elif cur_part and in_source:
                    cur_part["source_lines"].append("")
                continue

            # Top-level table metadata
            if ln.startswith("\tdataCategory:"):
                data_category = ln.split(":", 1)[1].strip()
                continue

            m_col = re.match(r"^\tcolumn\s+(.+)$", ln)
            if m_col:
                cur_meas = None
                cur_part = None
                in_source = False
                cur_col = {
                    "name": parse_tmdl_ident(m_col.group(1)),
                    "dataType": None,
                    "formatString": None,
                    "isHidden": False,
                    "isKey": False,
                    "summarizeBy": None,
                    "sortByColumn": None,
                    "sourceColumn": None,
                }
                cols.append(cur_col)
                continue

            m_meas = re.match(r"^\tmeasure\s+(.+?)\s*=\s*(.*)$", ln)
            if m_meas:
                cur_col = None
                cur_part = None
                in_source = False
                expr0 = m_meas.group(2)
                cur_meas = {
                    "name": parse_tmdl_ident(m_meas.group(1)),
                    "expr_lines": [expr0] if expr0.strip() else [],
                    "formatString": None,
                    "displayFolder": None,
                }
                measures.append(cur_meas)
                continue

            m_part = re.match(r"^\tpartition\s+(.+?)\s*=\s*(\w+)\s*$", ln)
            if m_part:
                cur_col = None
                cur_meas = None
                in_source = False
                cur_part = {
                    "name": parse_tmdl_ident(m_part.group(1)),
                    "kind": m_part.group(2),
                    "mode": None,
                    "source_lines": [],
                }
                partitions.append(cur_part)
                continue

            if cur_col is not None:
                s = ln.strip()
                if s == "isHidden":
                    cur_col["isHidden"] = True
                elif s == "isKey":
                    cur_col["isKey"] = True
                elif s.startswith("dataType:"):
                    cur_col["dataType"] = s.split(":", 1)[1].strip()
                elif s.startswith("formatString:"):
                    cur_col["formatString"] = s.split(":", 1)[1].strip()
                elif s.startswith("summarizeBy:"):
                    cur_col["summarizeBy"] = s.split(":", 1)[1].strip()
                elif s.startswith("sortByColumn:"):
                    cur_col["sortByColumn"] = parse_tmdl_ident(s.split(":", 1)[1])
                elif s.startswith("sourceColumn:"):
                    cur_col["sourceColumn"] = s.split(":", 1)[1].strip()
                continue

            if cur_meas is not None:
                if ln.startswith("\t\tformatString:"):
                    cur_meas["formatString"] = ln.split(":", 1)[1].strip()
                elif ln.startswith("\t\tdisplayFolder:"):
                    cur_meas["displayFolder"] = ln.split(":", 1)[1].strip()
                elif ln.startswith("\t\tlineageTag:"):
                    cur_meas = None
                elif ln.startswith("\t\t\t"):
                    cur_meas["expr_lines"].append(ln[3:])
                continue

            if cur_part is not None:
                if ln.startswith("\t\tmode:"):
                    cur_part["mode"] = ln.split(":", 1)[1].strip()
                elif ln.startswith("\t\tsource ="):
                    rhs = ln.split("=", 1)[1].strip()
                    in_source = True
                    if rhs == "```":
                        in_backticks = True
                    elif rhs:
                        cur_part["source_lines"].append(rhs)
                elif ln.startswith("\tannotation"):
                    cur_part = None
                    in_source = False
                elif in_source:
                    cur_part["source_lines"].append(ln[4:] if ln.startswith("\t\t\t\t") else ln.lstrip("\t"))
                continue

        # Clean up expressions / partition sources
        for m in measures:
            while m["expr_lines"] and not m["expr_lines"][-1].strip():
                m["expr_lines"].pop()
            while m["expr_lines"] and not m["expr_lines"][0].strip():
                m["expr_lines"].pop(0)
            m["expr"] = textwrap.dedent("\n".join(m["expr_lines"])).strip()

        for p in partitions:
            while p["source_lines"] and not p["source_lines"][-1].strip():
                p["source_lines"].pop()
            while p["source_lines"] and not p["source_lines"][0].strip():
                p["source_lines"].pop(0)
            p["source"] = textwrap.dedent("\n".join(p["source_lines"])).strip()

        tables[tname] = {
            "name": tname,
            "dataCategory": data_category,
            "columns": cols,
            "measures": measures,
            "partitions": partitions,
        }
    return tables


def parse_relationships() -> list[dict]:
    txt = read_utf8(LAB_SM / "relationships.tmdl")
    rels = []
    blocks = re.findall(r"relationship\s+(\S+)(.*?)(?=\nrelationship\s|\Z)", txt, re.S)
    for rid, body in blocks:
        active = "isActive: false" not in body
        fc = re.search(r"fromColumn:\s*(\S+)", body).group(1)
        tc = re.search(r"toColumn:\s*(\S+)", body).group(1)
        ft, fcol = fc.split(".", 1)
        tt_, tcol = tc.split(".", 1)
        rels.append({
            "id": rid,
            "from_table": ft,
            "from_col": fcol,
            "to_table": tt_,
            "to_col": tcol,
            "active": active,
        })
    return rels


def parse_expressions() -> list[dict]:
    txt = read_utf8(LAB_SM / "expressions.tmdl")
    exprs = []
    cur = None
    in_code = False
    for ln in txt.splitlines():
        m = re.match(r"^expression\s+(\S+)\s*=\s*(.*)$", ln)
        if m:
            rhs = m.group(2).strip()
            cur = {"name": m.group(1), "lines": [rhs] if rhs else [], "is_param": "IsParameterQuery=true" in rhs}
            exprs.append(cur)
            in_code = True
            continue
        if cur is not None:
            if ln.startswith("\tlineageTag:") or ln.startswith("\tannotation"):
                in_code = False
                cur = None
            elif in_code:
                cur["lines"].append(ln[2:] if ln.startswith("\t\t") else ln.lstrip("\t"))
    for e in exprs:
        while e["lines"] and not e["lines"][-1].strip():
            e["lines"].pop()
        e["code"] = textwrap.dedent("\n".join(e["lines"])).strip()
    return exprs


def parse_model_meta() -> dict:
    txt = read_utf8(LAB_SM / "model.tmdl")
    culture = re.search(r"culture:\s*(\S+)", txt).group(1)
    auto_dt = re.search(r"__PBI_TimeIntelligenceEnabled\s*=\s*(\S+)", txt).group(1)
    qorder_m = re.search(r"PBI_QueryOrder\s*=\s*(\[[^\]]+\])", txt)
    qorder = json.loads(qorder_m.group(1)) if qorder_m else []
    return {"culture": culture, "auto_date_time": auto_dt, "query_order": qorder}


# ----------------------------------------------------------------------------- PBIR parsers
def resolve_theme_color(color_id: int, percent: float, theme: dict) -> str:
    if color_id == 0:
        base = theme.get("background", "#FFFFFF")
    elif color_id == 1:
        base = theme.get("foreground", "#0B2545")
    else:
        dc = theme.get("dataColors", [])
        idx = color_id - 2
        base = dc[idx] if 0 <= idx < len(dc) else f"ThemeColor{color_id}"
    if percent:
        return f"{base} ({percent:+.0%})"
    return base


def lit_val(v: str):
    if v in ("true", "false"):
        return v == "true"
    if v.endswith("L"):
        return int(v[:-1])
    if v.endswith("D"):
        x = float(v[:-1])
        return int(x) if x.is_integer() else x
    if v.startswith("'") and v.endswith("'"):
        return v[1:-1].replace("''", "'")
    return v


def decode_pbir_val(x, theme: dict) -> str:
    if isinstance(x, dict):
        if "solid" in x:
            return decode_pbir_val(x["solid"]["color"], theme)
        if "expr" in x:
            return decode_pbir_val(x["expr"], theme)
        if "Literal" in x:
            v = lit_val(x["Literal"]["Value"])
            return num_fmt(v)
        if "Measure" in x:
            return f"[{x['Measure']['Property']}] (fx)"
        if "Column" in x:
            c = x["Column"]
            ent = c.get("Expression", {}).get("SourceRef", {}).get("Entity", "")
            return f"{ent}[{c['Property']}]"
        if "ThemeDataColor" in x:
            td = x["ThemeDataColor"]
            return resolve_theme_color(td["ColorId"], td.get("Percent", 0), theme)
        if "FillRule" in x:
            fr = x["FillRule"]
            inp = fr["Input"]["Measure"]["Property"]
            rule = fr["FillRule"]
            grad = rule.get("linearGradient3") or rule.get("linearGradient2") or {}
            lo = lit_val(grad["min"]["color"]["Literal"]["Value"])
            hi = lit_val(grad["max"]["color"]["Literal"]["Value"])
            if "mid" in grad:
                mid = lit_val(grad["mid"]["color"]["Literal"]["Value"])
                if "value" in grad["mid"]:
                    mv = num_fmt(lit_val(grad["mid"]["value"]["Literal"]["Value"]))
                    return f"gradient on [{inp}]: {lo} -> {mid} (at {mv}) -> {hi}"
                return f"gradient on [{inp}]: {lo} -> {mid} -> {hi}"
            return f"gradient on [{inp}]: {lo} -> {hi}"
    return str(x)


def fmt_field(field: dict) -> str:
    if "Column" in field:
        c = field["Column"]
        ent = c.get("Expression", {}).get("SourceRef", {}).get("Entity", "")
        return f"{ent}[{c['Property']}]"
    if "Measure" in field:
        return f"[{field['Measure']['Property']}]"
    return json.dumps(field)


CMP_OP = {0: "=", 1: ">", 2: ">=", 3: "<", 4: "<="}


def fmt_filter(f: dict) -> str:
    fld = fmt_field(f["field"])
    ftype = f.get("type", "")
    flt = f.get("filter")
    if not flt:
        return f"{fld}: (All / empty filter card)"
    if ftype == "TopN":
        q = flt["From"][0]["Expression"]["Subquery"]["Query"]
        by = fmt_field(q["OrderBy"][0]["Expression"])
        direction = q["OrderBy"][0].get("Direction", 2)
        top_n = q["Top"]
        return f"{fld}: Top {top_n} by {by}" + (" (Bottom)" if direction == 1 else "")
    where = flt.get("Where", [])
    if not where:
        return f"{fld}: (All)"
    cond = where[0].get("Condition", {})
    if "Comparison" in cond:
        c = cond["Comparison"]
        op = CMP_OP.get(c["ComparisonKind"], f"cmp{c['ComparisonKind']}")
        val = lit_val(c["Right"]["Literal"]["Value"])
        return f"{fld} {op} {val}"
    if "In" in cond:
        vals = [str(lit_val(v[0]["Literal"]["Value"])) for v in cond["In"]["Values"]]
        return f"{fld} in {{{', '.join(vals)}}}"
    return f"{fld}: {json.dumps(cond)}"


def fmt_selector(sel: dict | None, theme: dict) -> str:
    if not sel:
        return ""
    if "id" in sel:
        return f"({sel['id']})"
    if "metadata" in sel:
        return f"({sel['metadata']})"
    if "data" in sel:
        d = sel["data"][0]
        if "scopeId" in d:
            v = lit_val(d["scopeId"]["Comparison"]["Right"]["Literal"]["Value"])
            return f"({v})"
        if "dataViewWildcard" in d:
            return "(all series/points)"
    return ""


def walk_pbir_refs(obj, entities: set[str], measures: set[str]) -> None:
    if isinstance(obj, dict):
        if "Column" in obj and isinstance(obj["Column"], dict):
            ent = obj["Column"].get("Expression", {}).get("SourceRef", {}).get("Entity")
            if ent:
                entities.add(ent)
        if "Measure" in obj and isinstance(obj["Measure"], dict):
            ent = obj["Measure"].get("Expression", {}).get("SourceRef", {}).get("Entity")
            prop = obj["Measure"].get("Property")
            if ent:
                entities.add(ent)
            if prop:
                measures.add(prop)
        for v in obj.values():
            walk_pbir_refs(v, entities, measures)
    elif isinstance(obj, list):
        for v in obj:
            walk_pbir_refs(v, entities, measures)


def parse_theme() -> tuple[str, dict]:
    theme_files = sorted(LAB_RES.glob("*.json"))
    assert len(theme_files) == 1, f"Expected 1 theme file, found {theme_files}"
    return theme_files[0].name, read_json(theme_files[0])


def parse_bookmarks() -> list[dict]:
    bm_meta = read_json(LAB_REP / "bookmarks" / "bookmarks.json")
    out = []
    for item in bm_meta.get("items", []):
        name = item["name"]
        bm = read_json(LAB_REP / "bookmarks" / f"{name}.bookmark.json")
        out.append(bm)
    return out


def parse_report() -> dict:
    return read_json(LAB_REP / "report.json")


def parse_pages_and_visuals(theme: dict) -> list[dict]:
    order = read_json(LAB_REP / "pages" / "pages.json")["pageOrder"]
    pages = []
    for idx, pid in enumerate(order, 1):
        pdir = LAB_REP / "pages" / pid
        pj = read_json(pdir / "page.json")
        visuals = []
        for vp in sorted((pdir / "visuals").glob("*/visual.json")):
            vj = read_json(vp)
            v = vj["visual"]
            vt = v["visualType"]
            pos = vj["position"]

            # References (everywhere in visual.json)
            ents, meas = set(), set()
            walk_pbir_refs(vj, ents, meas)

            # Query wells
            wells = []
            for role, qobj in v.get("query", {}).get("queryState", {}).items():
                projs = []
                for p in qobj.get("projections", []):
                    fname = fmt_field(p["field"])
                    dname = p.get("displayName")
                    projs.append(f"{fname} (as '{dname}')" if dname else fname)
                wells.append((role, projs))

            # Sort definition
            sorts = []
            for s in v.get("query", {}).get("sortDefinition", {}).get("sort", []):
                dir_str = s.get("direction", "Ascending")
                sorts.append(f"{fmt_field(s['field'])} {dir_str}")

            # Filters
            filters = [fmt_filter(f) for f in vj.get("filterConfig", {}).get("filters", [])]

            # Textbox paragraphs
            tb_lines = []
            if vt == "textbox":
                for gp in v.get("objects", {}).get("general", []):
                    for para in gp.get("properties", {}).get("paragraphs", []):
                        runs = [r.get("value", "") for r in para.get("textRuns", [])]
                        line = "".join(runs).strip()
                        if line:
                            tb_lines.append(line)

            # Title & subtitle from visualContainerObjects
            vco = v.get("visualContainerObjects", {})
            title_txt = None
            title_show = None
            if "title" in vco:
                tprops = vco["title"][0].get("properties", {})
                if "show" in tprops:
                    title_show = decode_pbir_val(tprops["show"], theme)
                if "text" in tprops:
                    title_txt = decode_pbir_val(tprops["text"], theme)

            subtitle_txt = None
            subtitle_show = None
            if "subTitle" in vco:
                sprops = vco["subTitle"][0].get("properties", {})
                if "show" in sprops:
                    subtitle_show = decode_pbir_val(sprops["show"], theme)
                if "text" in sprops:
                    subtitle_txt = decode_pbir_val(sprops["text"], theme)

            alt_text = None
            if "general" in vco:
                gprops = vco["general"][0].get("properties", {})
                if "altText" in gprops:
                    alt_text = decode_pbir_val(gprops["altText"], theme)

            # Objects formatting summary
            obj_notes = []
            for obj_name, lst in v.get("objects", {}).items():
                if vt == "textbox" and obj_name == "general":
                    continue
                for item in lst:
                    props = item.get("properties", {})
                    if not props:
                        continue
                    sel_str = fmt_selector(item.get("selector"), theme)
                    parts = []
                    for k, val in props.items():
                        if obj_name == "general" and k == "filter":
                            # Slicer default selection
                            flt_where = val.get("filter", {}).get("Where", [])
                            if flt_where:
                                cond = flt_where[0].get("Condition", {})
                                if "In" in cond:
                                    vs = [str(lit_val(x[0]["Literal"]["Value"])) for x in cond["In"]["Values"]]
                                    parts.append(f"default={', '.join(vs)}")
                                else:
                                    parts.append("default filter set")
                            continue
                        parts.append(f"{k}={decode_pbir_val(val, theme)}")
                    if parts:
                        obj_notes.append(f"{obj_name}{sel_str}: {', '.join(parts)}")

            # Container background/border/visualLink
            for vco_key in ("background", "border", "visualLink"):
                if vco_key in vco:
                    for item in vco[vco_key]:
                        props = item.get("properties", {})
                        parts = [f"{k}={decode_pbir_val(val, theme)}" for k, val in props.items()]
                        if parts:
                            obj_notes.append(f"container.{vco_key}: {', '.join(parts)}")

            visuals.append({
                "id": vj["name"],
                "type": vt,
                "pos": pos,
                "hidden": bool(vj.get("isHidden", False)),
                "howCreated": vj.get("howCreated"),
                "drillFilterOtherVisuals": v.get("drillFilterOtherVisuals"),
                "syncGroup": v.get("syncGroup"),
                "wells": wells,
                "sorts": sorts,
                "filters": filters,
                "textbox_lines": tb_lines,
                "title": title_txt,
                "title_show": title_show,
                "subtitle": subtitle_txt,
                "subtitle_show": subtitle_show,
                "alt_text": alt_text,
                "obj_notes": obj_notes,
                "entities": ents,
                "measures": meas,
            })

        # Deterministic sort: top-to-bottom, left-to-right, then id
        visuals.sort(key=lambda x: (round(x["pos"].get("y", 0)), round(x["pos"].get("x", 0)), x["id"]))

        p_ents, p_meas = set(), set()
        walk_pbir_refs(pj, p_ents, p_meas)
        for vis in visuals:
            p_ents |= vis["entities"]
            p_meas |= vis["measures"]

        pages.append({
            "index": idx,
            "id": pid,
            "displayName": pj.get("displayName", pid),
            "visibility": pj.get("visibility", "Visible"),
            "hidden": pj.get("visibility", "Visible") != "Visible",
            "width": pj.get("width"),
            "height": pj.get("height"),
            "pageBinding": pj.get("pageBinding"),
            "pageFilters": [fmt_filter(f) for f in pj.get("filterConfig", {}).get("filters", [])],
            "visualInteractions": pj.get("visualInteractions", []),
            "visuals": visuals,
            "entities": p_ents,
            "measures": p_meas,
        })
    return pages


# ----------------------------------------------------------------------------- Usage & Assertions
def analyze_and_assert(tables: OrderedDict, rels: list[dict], exprs: list[dict], pages: list[dict], bookmarks: list[dict]):
    # Flatten all measures
    measures = OrderedDict()
    folders = OrderedDict()
    for tname, t in tables.items():
        for m in t["measures"]:
            measures[m["name"]] = m
            folders.setdefault(m["displayFolder"] or "Uncategorized", []).append(m["name"])

    # Direct usage per page (includes query, filterConfig, objects/FillRule, vco/title expr, pageBinding/pageFilters, sort)
    direct_pages_by_measure = defaultdict(list)
    for p in pages:
        for mname in p["measures"]:
            direct_pages_by_measure[mname].append(p["displayName"])

    direct_used = set(direct_pages_by_measure.keys())

    # Transitive DAX dependencies: if measure A is used on page P and references [B], then B is used on page P
    # Build measure -> referenced measures
    meas_deps = {}
    for mname, m in measures.items():
        refs = [r for r in re.findall(r"\[([^\]]+)\]", m["expr"]) if r in measures and r != mname]
        meas_deps[mname] = list(OrderedDict.fromkeys(refs))

    pages_by_measure = {mname: list(direct_pages_by_measure.get(mname, [])) for mname in measures}
    changed = True
    while changed:
        changed = False
        for mname, deps in meas_deps.items():
            if pages_by_measure[mname]:
                for dep in deps:
                    for pname in pages_by_measure[mname]:
                        if pname not in pages_by_measure[dep]:
                            pages_by_measure[dep].append(pname)
                            changed = True

    used_measures = {m for m, ps in pages_by_measure.items() if ps}
    unused_measures = sorted(set(measures.keys()) - used_measures)

    # Which tables are referenced on pages (directly in PBIR OR in DAX of any USED measure)?
    report_entities = set()
    for p in pages:
        report_entities |= p["entities"]
    used_measure_tables = set()
    for mname in used_measures:
        expr = measures[mname]["expr"]
        for tname in tables:
            if re.search(rf"\b{re.escape(tname)}\b", expr):
                used_measure_tables.add(tname)
    active_tables = report_entities | used_measure_tables
    unused_tables = sorted(set(tables.keys()) - active_tables)

    # Relationships on unused tables
    unused_table_rels = [r for r in rels if r["from_table"] in unused_tables or r["to_table"] in unused_tables]

    # Inactive relationships used by USERELATIONSHIP in measures
    inactive_rels = [r for r in rels if not r["active"]]
    active_rels = [r for r in rels if r["active"]]
    uer_to_measures = defaultdict(list)
    for mname, m in measures.items():
        for ft_fc, tt_tc in re.findall(r"USERELATIONSHIP\s*\(\s*([^,]+?)\s*,\s*([^)]+?)\s*\)", m["expr"]):
            ft, fc = ft_fc.strip().split("[", 1)
            fc = fc.rstrip("]")
            tt_, tc = tt_tc.strip().split("[", 1)
            tc = tc.rstrip("]")
            uer_to_measures[(ft.strip(), fc.strip(), tt_.strip(), tc.strip())].append(mname)

    used_inactive_rels = []
    for r in inactive_rels:
        key = (r["from_table"], r["from_col"], r["to_table"], r["to_col"])
        r["used_by_measures"] = uer_to_measures.get(key, [])
        if r["used_by_measures"]:
            used_inactive_rels.append(r)

    # Disconnected tables (0 relationships)
    rel_tables = {r["from_table"] for r in rels} | {r["to_table"] for r in rels}
    disconnected_tables = sorted(set(tables.keys()) - rel_tables - {"_Measures"})

    # Hard assertions required by spec
    assert len(tables) == 25, f"Expected 25 tables, got {len(tables)}: {sorted(tables)}"
    dax_tables = [t for t in tables.values() if any(p["kind"] == "calculated" for p in t["partitions"])]
    loaded_tables = [t for t in tables.values() if any(p["kind"] == "m" for p in t["partitions"])]
    assert len(dax_tables) == 1 and dax_tables[0]["name"] == "dim_date", f"Unexpected DAX tables: {[t['name'] for t in dax_tables]}"
    assert len(loaded_tables) == 24, f"Expected 24 M tables, got {len(loaded_tables)}"

    assert len(rels) == 45, f"Expected 45 relationships, got {len(rels)}"
    assert len(active_rels) == 30, f"Expected 30 active relationships, got {len(active_rels)}"
    assert len(inactive_rels) == 15, f"Expected 15 inactive relationships, got {len(inactive_rels)}"

    assert len(measures) == 100, f"Expected 100 measures, got {len(measures)}"
    assert len(folders) == 15, f"Expected 15 display folders, got {len(folders)}: {list(folders)}"
    assert set(measures.keys()) == set(MEASURE_MEANINGS.keys()), (
        f"MEASURE_MEANINGS mismatch: missing={set(measures)-set(MEASURE_MEANINGS)}, extra={set(MEASURE_MEANINGS)-set(measures)}"
    )

    visible_pages = [p for p in pages if not p["hidden"]]
    hidden_pages = [p for p in pages if p["hidden"]]
    assert len(pages) == 14, f"Expected 14 pages, got {len(pages)}"
    assert len(visible_pages) == 11, f"Expected 11 visible pages, got {len(visible_pages)}"
    assert len(hidden_pages) == 3, f"Expected 3 hidden pages, got {len(hidden_pages)}"

    assert unused_measures == EXPECTED_UNUSED_MEASURES, (
        f"Unused measures mismatch!\nComputed ({len(unused_measures)}): {unused_measures}\nExpected ({len(EXPECTED_UNUSED_MEASURES)}): {EXPECTED_UNUSED_MEASURES}"
    )
    assert unused_tables == EXPECTED_UNUSED_TABLES, (
        f"Unused tables mismatch: got {unused_tables}, expected {EXPECTED_UNUSED_TABLES}"
    )
    assert len(unused_table_rels) == 19, f"Expected 19 relationships on unused tables, got {len(unused_table_rels)}"
    assert len(used_inactive_rels) == 4, (
        f"Expected 4 inactive relationships used by measures, got {len(used_inactive_rels)}: {used_inactive_rels}"
    )

    # Counts for macros
    all_visuals = [v for p in pages for v in p["visuals"]]
    vtype_counts = defaultdict(int)
    for v in all_visuals:
        vtype_counts[v["type"]] += 1
    sort_by_cols = sum(1 for t in tables.values() for c in t["columns"] if c["sortByColumn"])
    interactions_count = sum(len(p["visualInteractions"]) for p in pages)
    non_chrome = [v for v in all_visuals if v["type"] not in ("textbox", "pageNavigator", "slicer", "actionButton")]

    struct_macros = {
        "nTables": (str(len(tables)), "SemanticModel/definition/tables/*.tmdl"),
        "nLoadedTables": (str(len(loaded_tables)), "SemanticModel/definition/tables/*.tmdl"),
        "nDaxTables": (str(len(dax_tables)), "SemanticModel/definition/tables/*.tmdl"),
        "nUnusedTables": (str(len(unused_tables)), "SemanticModel + Report PBIR"),
        "nUnusedTableRels": (str(len(unused_table_rels)), "SemanticModel/definition/relationships.tmdl"),
        "nRels": (str(len(rels)), "SemanticModel/definition/relationships.tmdl"),
        "nActiveRels": (str(len(active_rels)), "SemanticModel/definition/relationships.tmdl"),
        "nInactiveRels": (str(len(inactive_rels)), "SemanticModel/definition/relationships.tmdl"),
        "nUsedInactiveRels": (str(len(used_inactive_rels)), "SemanticModel + _Measures.tmdl"),
        "nUnusedInactiveRels": (str(len(inactive_rels) - len(used_inactive_rels)), "SemanticModel + _Measures.tmdl"),
        "nMeasures": (str(len(measures)), "SemanticModel/definition/tables/_Measures.tmdl"),
        "nFolders": (str(len(folders)), "SemanticModel/definition/tables/_Measures.tmdl"),
        "nUsedMeasures": (str(len(used_measures)), "Report PBIR + transitive DAX"),
        "nDirectUsedMeasures": (str(len(direct_used)), "Report PBIR"),
        "nUnusedMeasures": (str(len(unused_measures)), "SemanticModel + Report PBIR"),
        "nPages": (str(len(pages)), "Report/definition/pages/pages.json"),
        "nVisiblePages": (str(len(visible_pages)), "Report/definition/pages/*/page.json"),
        "nHiddenPages": (str(len(hidden_pages)), "Report/definition/pages/*/page.json"),
        "nVisualsTotal": (str(len(all_visuals)), "Report/definition/pages/*/visuals/*/visual.json"),
        "nDataVisuals": (str(len(non_chrome)), "Report/definition/pages/*/visuals/*/visual.json"),
        "nCardsNew": (str(vtype_counts["cardVisual"]), "Report/definition/pages/*/visuals/*/visual.json"),
        "nCardsClassic": (str(vtype_counts["card"]), "Report/definition/pages/*/visuals/*/visual.json"),
        "nTextboxes": (str(vtype_counts["textbox"]), "Report/definition/pages/*/visuals/*/visual.json"),
        "nNavigators": (str(vtype_counts["pageNavigator"]), "Report/definition/pages/*/visuals/*/visual.json"),
        "nSlicers": (str(vtype_counts["slicer"]), "Report/definition/pages/*/visuals/*/visual.json"),
        "nActionButtons": (str(vtype_counts["actionButton"]), "Report/definition/pages/*/visuals/*/visual.json"),
        "nBookmarks": (str(len(bookmarks)), "Report/definition/bookmarks/bookmarks.json"),
        "nInteractions": (str(interactions_count), "Report/definition/pages/*/page.json"),
        "nSortByCols": (str(sort_by_cols), "SemanticModel/definition/tables/*.tmdl"),
        "nPowerQueryExprs": (str(len(exprs)), "SemanticModel/definition/expressions.tmdl"),
        "nDisconnectedTables": (str(len(disconnected_tables)), "SemanticModel/definition/relationships.tmdl"),
    }

    return {
        "measures": measures,
        "folders": folders,
        "pages_by_measure": pages_by_measure,
        "direct_pages_by_measure": direct_pages_by_measure,
        "used_measures": used_measures,
        "unused_measures": unused_measures,
        "unused_tables": unused_tables,
        "unused_table_rels": unused_table_rels,
        "used_inactive_rels": used_inactive_rels,
        "disconnected_tables": disconnected_tables,
        "struct_macros": struct_macros,
    }


# ----------------------------------------------------------------------------- Section & Appendix writers
def gen_sec_tables(tables: OrderedDict, analysis: dict, data_macros: dict) -> str:
    row_macro_map = {
        "dim_match": "rowsDimMatch",
        "dim_player": "rowsDimPlayer",
        "dim_team": "rowsDimTeam",
        "dim_venue": "rowsDimVenue",
        "dim_season": "rowsDimSeason",
        "dim_phase": "rowsDimPhase",
        "dim_date": "rowsDimDate",
        "dim_wicket_kind": "rowsDimWicketKind",
        "dim_batting_position": "rowsDimBattingPosition",
        "dim_opponent": "rowsDimOpponent",
        "dim_score_band": "rowsDimScoreBand",
        "fact_deliveries": "rowsFactDeliveries",
        "fact_team_innings": "rowsFactTeamInnings",
        "fact_batting_innings": "rowsFactBattingInnings",
        "fact_bowling_innings": "rowsFactBowlingInnings",
        "fact_appearances": "rowsFactAppearances",
        "fact_fielding": "rowsFactFielding",
        "fact_reviews": "rowsFactReviews",
        "pred_2027": "rowsPredTwoSeven",
        "pred_2027_path": "rowsPredPath",
        "elo_season": "rowsEloSeason",
        "model_scorecard": "rowsModelScorecard",
        "match_factors": "rowsMatchFactors",
        "team_season": "rowsTeamSeason",
        "_Measures": "rowsMeasures",
    }

    rows = []
    for tname, t in tables.items():
        grain, role = TABLE_META[tname]
        rcount = data_macros[row_macro_map[tname]][0]
        status = r"\textcolor{coral}{Unused on pages}" if tname in analysis["unused_tables"] else "Active in report"
        rows.append(
            f"{tt(tname)} & {rcount} & {len(t['columns'])} & {esc(role)} ({status}) & {esc(grain)}\\\\"
        )

    tbl = (
        r"\begin{longtable}{@{}p{3.4cm}rrp{3.6cm}p{4.6cm}@{}}" "\n"
        r"\toprule \textsf{\textbf{Table}} & \textsf{\textbf{Rows}} & \textsf{\textbf{Cols}} & "
        r"\textsf{\textbf{Role \& usage}} & \textsf{\textbf{What one row means (grain)}}\\ \midrule\endhead" "\n"
        + "\n".join(rows) + "\n"
        r"\bottomrule\end{longtable}" "\n"
    )

    # Column properties summary (hidden, sortByColumn, summarizeBy: sum)
    col_notes = []
    for tname, t in tables.items():
        hidden = [c["name"] for c in t["columns"] if c["isHidden"]]
        sorts = [(c["name"], c["sortByColumn"]) for c in t["columns"] if c["sortByColumn"]]
        sums = [c["name"] for c in t["columns"] if c["summarizeBy"] == "sum"]
        if hidden or sorts or sums:
            parts = []
            if hidden:
                parts.append("Hidden: " + ", ".join(tt(x) for x in hidden))
            if sorts:
                parts.append("Sort by: " + ", ".join(f"{tt(a)} $\\rightarrow$ {tt(b)}" for a, b in sorts))
            if sums:
                parts.append("Summarize By Sum: " + ", ".join(tt(x) for x in sums))
            col_notes.append(f"\\item {tt(tname)}: " + "; ".join(parts) + ".")

    notes_tex = (
        r"\subsection*{Column visibility, sort-by columns, and summarization}" "\n"
        r"\begin{itemize}" "\n" + "\n".join(col_notes) + "\n" r"\end{itemize}" "\n"
    )
    return tbl + "\n" + notes_tex


def rel_rows(rels: list[dict], unused_tables: list[str]) -> list[str]:
    rows = []
    for i, r in enumerate(rels, 1):
        state = r"\textcolor{blue}{\textbf{Active}}" if r["active"] else r"\textcolor{slate}{Inactive}"
        notes = []
        if r.get("used_by_measures"):
            notes.append(tt("USERELATIONSHIP") + " in " + ", ".join(esc(m) for m in r["used_by_measures"]))
        elif not r["active"]:
            notes.append("unused inactive")
        if r["from_table"] in unused_tables or r["to_table"] in unused_tables:
            notes.append("on unused table")
        note_str = "; ".join(notes) if notes else "default filter path"
        rows.append(
            f"{i} & {tt(r['from_table'])}[{tt(r['from_col'])}] & "
            f"{tt(r['to_table'])}[{tt(r['to_col'])}] & {state} & {note_str}\\\\"
        )
    return rows


def gen_sec_relationships(rels: list[dict], analysis: dict) -> str:
    summary = (
        f"The semantic model defines \\textbf{{{len(rels)}}} single-direction many-to-one relationships: "
        f"\\textbf{{{sum(1 for r in rels if r['active'])}}} active and "
        f"\\textbf{{{sum(1 for r in rels if not r['active'])}}} inactive. "
        f"Only \\textbf{{{len(analysis['used_inactive_rels'])}}} of the 15 inactive relationships are "
        f"activated by \\code{{USERELATIONSHIP}} in any measure "
        f"(\\code{{fact\\_deliveries[bowler\\_id]}}, \\code{{fact\\_deliveries[player\\_out\\_id]}}, "
        f"\\code{{fact\\_deliveries[bowling\\_team\\_id]}}, and \\code{{dim\\_match[winner\\_id]}}). "
        f"The \\textbf{{{len(analysis['unused_tables'])}}} tables absent from all report pages carry "
        f"\\textbf{{{len(analysis['unused_table_rels'])}}} relationships. "
        f"Four tables are completely disconnected from the relationship graph: "
        + ", ".join(tt(t) for t in analysis["disconnected_tables"]) + ". "
        f"Notably, \\code{{team\\_season}} relates only to \\code{{dim\\_season[season\\_year]}} "
        f"(and not to \\code{{dim\\_team}}), so franchise slicers and cross-filters do not filter "
        f"\\code{{team\\_season}} visuals on Page~7.\n\n"
    )
    rows = rel_rows(rels, analysis["unused_tables"])
    tbl = (
        "{\\small\n"
        f"\\begin{{longtable}}{{@{{}}r{rp('4.4cm')}{rp('3.9cm')}l{rp('3.4cm')}@{{}}}}\n"
        r"\toprule \textsf{\textbf{\#}} & \textsf{\textbf{From (many)}} & \textsf{\textbf{To (one)}} & "
        r"\textsf{\textbf{State}} & \textsf{\textbf{Usage note}}\\ \midrule\endhead" "\n"
        + "\n".join(rows) + "\n"
        r"\bottomrule\end{longtable}" "\n}\n"
    )
    return summary + tbl


def gen_sec_measures_table(analysis: dict) -> str:
    rows = []
    for i, (mname, m) in enumerate(analysis["measures"].items(), 1):
        folder = m["displayFolder"] or "Uncategorized"
        fmt = FMT_DESC.get(m["formatString"], tt_wrap(m["formatString"]))
        fmt = fmt.replace("+", "+\\allowbreak{}").replace(";", ";\\allowbreak{}") if "\\code" in fmt else fmt
        meaning = MEASURE_MEANINGS[mname]
        pages = analysis["pages_by_measure"][mname]
        if pages:
            pstr = ", ".join(esc(p) for p in pages)
        else:
            pstr = r"\textcolor{coral}{not used on a page}"
        rows.append(
            f"{i} & {tt_wrap(mname)} & {esc(folder)} & {fmt} & {esc(meaning)} & {pstr}\\\\"
        )
    return (
        "{\\footnotesize\n"
        f"\\begin{{longtable}}{{@{{}}r{rp('3.1cm')}{rp('1.7cm')}{rp('2.3cm')}{rp('4.0cm')}{rp('2.9cm')}@{{}}}}\n"
        r"\toprule \textsf{\textbf{\#}} & \textsf{\textbf{Measure}} & \textsf{\textbf{Folder}} & "
        r"\textsf{\textbf{Format}} & \textsf{\textbf{One-line meaning}} & \textsf{\textbf{Pages used}}\\ \midrule\endhead" "\n"
        + "\n".join(rows) + "\n"
        r"\bottomrule\end{longtable}" "\n}\n"
    )


def gen_sec_pages(pages: list[dict]) -> str:
    out = []
    for p in pages:
        vis_tag = "Hidden" if p["hidden"] else "Visible"
        out.append(
            r"\subsection*{" + f"Page {p['index']}: {esc(p['displayName'])}"
            + f" ({vis_tag}, {p['width']}$\\times${p['height']}, {len(p['visuals'])} visuals)" + "}"
        )
        if p["pageBinding"]:
            pb = p["pageBinding"]
            params = ", ".join(fmt_field(par["fieldExpr"]) for par in pb.get("parameters", [])) or "none"
            out.append(f"\\textbf{{Page binding:}} {esc(pb['type'])} (fields: {esc(params)}).\\par")
        if p["pageFilters"]:
            out.append(r"\textbf{Page filters:} " + "; ".join(esc(f) for f in p["pageFilters"]) + r".\par")
        if p["visualInteractions"]:
            out.append(f"\\textbf{{Custom visual interactions:}} {len(p['visualInteractions'])} explicit overrides (see Interactivity section).\\par")

        for j, v in enumerate(p["visuals"], 1):
            pos = v["pos"]
            pos_str = f"{round(pos.get('x', 0))}, {round(pos.get('y', 0))}, {round(pos.get('width', 0))}, {round(pos.get('height', 0))}"
            vlabel = v["type"]
            if v["type"] == "cardVisual":
                vlabel = "cardVisual (new Card)"
            elif v["type"] == "card":
                vlabel = "card (classic Card)"
            if v["hidden"]:
                vlabel += " [HIDDEN]"

            out.append(r"\vstep{" + str(j) + "}{" + esc(vlabel) + "}{" + pos_str + "}")
            out.append(r"\vrow{Visual ID}{\code{" + esc(v["id"]) + "}}")
            if v["title"] or v["title_show"] is not None:
                tbits = []
                if v["title"]:
                    tbits.append(esc(v["title"]))
                if v["title_show"] is not None:
                    tbits.append(f"show={v['title_show']}")
                out.append(r"\vrow{Title}{" + "; ".join(tbits) + "}")
            if v["subtitle"] or v["subtitle_show"] is not None:
                sbits = []
                if v["subtitle"]:
                    sbits.append(esc(v["subtitle"]))
                if v["subtitle_show"] is not None:
                    sbits.append(f"show={v['subtitle_show']}")
                out.append(r"\vrow{Subtitle}{" + "; ".join(sbits) + "}")
            if v["textbox_lines"]:
                out.append(r"\vrow{Text}{" + " / ".join(esc(ln) for ln in v["textbox_lines"]) + "}")
            if v["wells"]:
                wstr = "; ".join(f"\\textbf{{{esc(role)}}}: {', '.join(tt_wrap(pr) for pr in projs)}" for role, projs in v["wells"])
                out.append(r"\vrow{Fields}{" + wstr + "}")
            if v["filters"]:
                out.append(r"\vrow{Filters}{" + "; ".join(esc(f).replace("[", "[\\allowbreak{}") for f in v["filters"]) + "}")
            if v["sorts"]:
                out.append(r"\vrow{Sort}{" + "; ".join(esc(s) for s in v["sorts"]) + "}")
            if v["syncGroup"]:
                sg = v["syncGroup"]
                out.append(r"\vrow{Sync group}{\code{" + esc(sg.get("groupName")) + f"}} (fieldChanges={sg.get('fieldChanges')}, filterChanges={sg.get('filterChanges')})" + "}")
            if v["obj_notes"]:
                notes_esc = "; ".join(
                    esc(n).replace("=", "=\\allowbreak{}").replace(",", ",\\allowbreak{}").replace("(", "\\allowbreak{}(")
                    for n in v["obj_notes"]
                )
                out.append(r"\vrow{Formatting}{" + notes_esc + "}")
            if v["alt_text"]:
                out.append(r"\vrow{Alt text}{" + esc(v["alt_text"]) + "}")
    return "\n".join(out)


def gen_sec_interactivity(pages: list[dict], bookmarks: list[dict], theme_name: str, theme: dict, report_meta: dict) -> str:
    out = []
    # 1. Drill-through and tooltip bindings
    out.append(r"\subsection*{Drill-through and tooltip page bindings}")
    bind_rows = []
    for p in pages:
        if p["pageBinding"] or p["hidden"]:
            pb = p["pageBinding"] or {}
            btype = pb.get("type", "None")
            params = ", ".join(fmt_field(x["fieldExpr"]) for x in pb.get("parameters", [])) or "none"
            pflt = "; ".join(p["pageFilters"]) or "none"
            bind_rows.append(f"{esc(p['displayName'])} & {esc(p['visibility'])} & {esc(btype)} & {esc(params)} & {esc(pflt)}\\\\")
    out.append(
        "{\\footnotesize\n"
        f"\\begin{{longtable}}{{@{{}}{rp('2.7cm')}{rp('3.1cm')}{rp('2.0cm')}{rp('3.3cm')}{rp('3.3cm')}@{{}}}}\n"
        r"\toprule \textsf{\textbf{Page}} & \textsf{\textbf{Visibility}} & \textsf{\textbf{Binding}} & "
        r"\textsf{\textbf{Parameter field}} & \textsf{\textbf{Page filter}}\\ \midrule\endhead" "\n"
        + "\n".join(bind_rows) + "\n" r"\bottomrule\end{longtable}" "\n}\n"
    )
    out.append(
        "Note on \\emph{Season tooltip}: \\code{page.json} sets \\code{pageBinding.type = Tooltip} "
        "with empty \\code{parameters} and no \\code{filterConfig}, and no visual in the lab PBIR "
        "carries a \\code{visualTooltip} container binding.\n"
    )

    # 2. Visual interactions
    out.append(r"\subsection*{Edited visual interactions}")
    vis_lookup = {}
    for p in pages:
        for v in p["visuals"]:
            vis_lookup[(p["id"], v["id"])] = v
    inter_rows = []
    for p in pages:
        for inter in p["visualInteractions"]:
            src = vis_lookup.get((p["id"], inter["source"]), {})
            tgt = vis_lookup.get((p["id"], inter["target"]), {})
            src_desc = f"{src.get('type', '?')} ({src.get('title') or inter['source']})"
            tgt_desc = f"{tgt.get('type', '?')} ({tgt.get('title') or inter['target']})"
            inter_rows.append(f"{esc(p['displayName'])} & {esc(src_desc)} & {esc(tgt_desc)} & {tt(inter['type'])}\\\\")
    if inter_rows:
        out.append(
            "{\\small\n"
            f"\\begin{{longtable}}{{@{{}}{rp('2.8cm')}{rp('4.4cm')}{rp('4.9cm')}l@{{}}}}\n"
            r"\toprule \textsf{\textbf{Page}} & \textsf{\textbf{Source visual}} & \textsf{\textbf{Target visual}} & "
            r"\textsf{\textbf{Type}}\\ \midrule\endhead" "\n"
            + "\n".join(inter_rows) + "\n" r"\bottomrule\end{longtable}" "\n}\n"
        )

    # 3. Synced slicers
    out.append(r"\subsection*{Synced slicers}")
    sync_rows = []
    for p in pages:
        for v in p["visuals"]:
            if v["syncGroup"]:
                sg = v["syncGroup"]
                fields = ", ".join(", ".join(pr) for _, pr in v["wells"])
                sync_rows.append(
                    f"{esc(p['displayName'])} & {tt(sg.get('groupName'))} & {tt(fields)} & "
                    f"{sg.get('fieldChanges')} & {sg.get('filterChanges')}\\\\"
                )
    out.append(
        "{\\small\n"
        f"\\begin{{longtable}}{{@{{}}{rp('3.2cm')}{rp('2.4cm')}{rp('4.6cm')}ll@{{}}}}\n"
        r"\toprule \textsf{\textbf{Page}} & \textsf{\textbf{Sync group}} & \textsf{\textbf{Field}} & "
        r"\textsf{\textbf{Field sync}} & \textsf{\textbf{Filter sync}}\\ \midrule\endhead" "\n"
        + "\n".join(sync_rows) + "\n" r"\bottomrule\end{longtable}" "\n}\n"
    )

    # 4. Bookmarks & action buttons
    out.append(r"\subsection*{Bookmarks and action buttons}")
    bm_items = []
    for bm in bookmarks:
        targets = ", ".join(tt(x) for x in bm.get("options", {}).get("targetVisualNames", []))
        suppress = bm.get("options", {}).get("suppressData")
        bm_items.append(f"\\item \\textbf{{{esc(bm.get('displayName'))}}} (\\code{{{esc(bm['name'])}}}): targets {targets}, \\code{{suppressData={suppress}}}.")
    out.append(r"\begin{itemize}" "\n" + "\n".join(bm_items) + "\n" r"\end{itemize}" "\n")

    btn_rows = []
    for p in pages:
        for v in p["visuals"]:
            if v["type"] == "actionButton":
                txt = "; ".join(n for n in v["obj_notes"] if n.startswith("text") or n.startswith("container.visualLink"))
                btn_rows.append(f"{esc(p['displayName'])} & {{\\scriptsize{tt(v['id'])}}} & {esc(txt)}\\\\")
    if btn_rows:
        out.append(
            "{\\small\n"
            f"\\begin{{longtable}}{{@{{}}{rp('2.8cm')}{rp('3.3cm')}{rp('8.5cm')}@{{}}}}\n"
            r"\toprule \textsf{\textbf{Page}} & \textsf{\textbf{Button ID}} & \textsf{\textbf{Label \& action}}\\ \midrule\endhead" "\n"
            + "\n".join(btn_rows) + "\n" r"\bottomrule\end{longtable}" "\n}\n"
        )

    # 5. Theme & report settings
    out.append(r"\subsection*{Theme and report-level settings}")
    dcolors = ", ".join(hexc(c) for c in theme.get("dataColors", [])[:8])
    settings = report_meta.get("settings", {})
    out.append(
        f"{{\\sloppy Custom theme {tt_wrap(theme_name)} (\\emph{{{esc(theme.get('name'))}}}): "
        f"background {hexc(theme.get('background', ''))}, foreground {hexc(theme.get('foreground', ''))}, "
        f"table accent {hexc(theme.get('tableAccent', ''))}; first 8 data colours: {dcolors}. "
        f"Report locale: \\code{{{esc(settings.get('locale'))}}}, "
        f"\\code{{useEnhancedTooltips={settings.get('useEnhancedTooltips')}}}, "
        f"\\code{{defaultDrillFilterOtherVisuals={settings.get('defaultDrillFilterOtherVisuals')}}}.\\par}}\n"
    )
    return "\n".join(out)


def gen_app_visuals(pages: list[dict]) -> str:
    rows = []
    for p in pages:
        for v in p["visuals"]:
            pos = v["pos"]
            pos_str = f"{round(pos.get('x',0))}, {round(pos.get('y',0))}, {round(pos.get('width',0))}, {round(pos.get('height',0))}"
            label = v["title"] or (v["textbox_lines"][0][:55] if v["textbox_lines"] else "---")
            if v["hidden"]:
                label = "[HIDDEN] " + label
            fields = "; ".join(f"{r}: {', '.join(ps)}" for r, ps in v["wells"]) or "---"
            fields_tex = esc(fields).replace("[", "[\\allowbreak{}").replace(",", ",\\allowbreak{}")
            rows.append(
                f"{esc(p['displayName'])} & {{\\scriptsize{tt(v['id'])}}} & {tt_wrap(v['type'])} & {pos_str} & "
                f"{esc(label)} & {fields_tex}\\\\"
            )
    return (
        "{\\footnotesize\n"
        f"\\begin{{longtable}}{{@{{}}{rp('2.0cm')}{rp('3.0cm')}{rp('2.1cm')}{rp('1.9cm')}{rp('2.5cm')}{rp('2.5cm')}@{{}}}}\n"
        r"\toprule \textsf{\textbf{Page}} & \textsf{\textbf{Visual ID}} & \textsf{\textbf{Type}} & "
        r"\textsf{\textbf{x, y, w, h}} & \textsf{\textbf{Title / text}} & \textsf{\textbf{Fields}}\\ \midrule\endhead" "\n"
        + "\n".join(rows) + "\n"
        r"\bottomrule\end{longtable}" "\n}\n"
    )


def gen_app_relationships(rels: list[dict], analysis: dict) -> str:
    rows = rel_rows(rels, analysis["unused_tables"])
    return (
        "{\\small\n"
        f"\\begin{{longtable}}{{@{{}}r{rp('4.4cm')}{rp('3.9cm')}l{rp('3.4cm')}@{{}}}}\n"
        r"\toprule \textsf{\textbf{\#}} & \textsf{\textbf{From (many)}} & \textsf{\textbf{To (one)}} & "
        r"\textsf{\textbf{State}} & \textsf{\textbf{Usage note}}\\ \midrule\endhead" "\n"
        + "\n".join(rows) + "\n"
        r"\bottomrule\end{longtable}" "\n}\n"
    )


def gen_app_powerquery(tables: OrderedDict, exprs: list[dict]) -> str:
    out = []
    out.append(r"\subsection*{Shared expressions and parameters (\code{expressions.tmdl})}")
    for e in exprs:
        out.append(r"\subsubsection*{" + esc(e["name"]) + (" (Parameter)" if e["is_param"] else "") + "}")
        out.append(r"\begin{lstlisting}[language=PQ]" "\n" + code_ascii(e["code"]) + "\n" r"\end{lstlisting}")

    out.append(r"\subsection*{Table partitions (\code{tables/*.tmdl})}")
    for tname, t in tables.items():
        for p in t["partitions"]:
            lang = "DAX" if p["kind"] == "calculated" else "PQ"
            out.append(r"\subsubsection*{" + esc(tname) + f" ({p['kind']}, mode={p['mode']})" + "}")
            out.append(r"\begin{lstlisting}[language=" + lang + "]\n" + code_ascii(p["source"]) + "\n" r"\end{lstlisting}")
    return "\n".join(out)


def gen_app_measures(analysis: dict) -> str:
    out = []
    idx = 0
    for folder, mnames in analysis["folders"].items():
        out.append(r"\subsection*{Folder: " + esc(folder) + f" ({len(mnames)} measures)" + "}")
        for mname in mnames:
            idx += 1
            m = analysis["measures"][mname]
            fmt = FMT_DESC.get(m["formatString"], tt(m["formatString"]))
            pages = analysis["pages_by_measure"][mname]
            pstr = ", ".join(esc(p) for p in pages) if pages else "not used on a page"
            out.append(r"\measurehead{" + str(idx) + "}{" + esc(mname) + "}{" + fmt + "}")
            out.append(r"{\small\color{slate}Pages: " + pstr + r"}\par")
            body = f"{mname} =\n" + textwrap.indent(m["expr"], "    ") if "\n" in m["expr"] else f"{mname} = {m['expr']}"
            out.append(r"\begin{lstlisting}[language=DAX]" "\n" + code_ascii(body) + "\n" r"\end{lstlisting}")
    return "\n".join(out)


# ----------------------------------------------------------------------------- Main & full-coverage verification
def main() -> None:
    tables = parse_tables()
    rels = parse_relationships()
    exprs = parse_expressions()
    model_meta = parse_model_meta()
    theme_name, theme = parse_theme()
    bookmarks = parse_bookmarks()
    report_meta = parse_report()
    pages = parse_pages_and_visuals(theme)

    analysis = analyze_and_assert(tables, rels, exprs, pages, bookmarks)

    # Data-side recomputations + claims verification
    data_macros, warnings, claims_records = viva_data.compute_all()

    all_macros = OrderedDict()
    for k, v in analysis["struct_macros"].items():
        all_macros[k] = v
    for k, v in data_macros.items():
        if k in all_macros:
            raise AssertionError(f"Duplicate macro name: {k}")
        all_macros[k] = v

    # Validate letter-only macro names
    for mname in all_macros:
        assert re.fullmatch(r"[A-Za-z]+", mname), f"Macro name must be letters only: {mname}"

    # Write numbers.tex
    num_lines = [f"\\newcommand{{\\{k}}}{{{esc(val)}}}" for k, (val, _) in all_macros.items()]
    write_tex("numbers.tex", "\n".join(num_lines))

    # Write MACROS.txt
    macro_lines = ["# Macro inventory for docs/guide/viva/numbers.tex",
                   "# Format: macro_name | value | source", ""]
    for k, (val, src) in all_macros.items():
        macro_lines.append(f"{k} | {val} | {src}")
    if warnings:
        macro_lines.append("")
        macro_lines.append("# WARNINGS (computed values differing from spec):")
        for w in warnings:
            macro_lines.append(f"WARNING: {w}")
    write_txt("MACROS.txt", "\n".join(macro_lines))

    # Write CLAIMS.txt
    claim_lines = ["# Verification of unverified claims and known issues 11 & 12",
                   "# Format: id | status | computed_value | claim", ""]
    for rec in claims_records:
        claim_lines.append(f"{rec['id']} | {rec['status']} | {rec['computed']} | {rec['claim']}")
        if rec.get("detail"):
            claim_lines.append(f"  detail: {rec['detail']}")
    write_txt("CLAIMS.txt", "\n".join(claim_lines))

    # Write Part B factual sections & Appendices
    write_tex("sec_tables.tex", gen_sec_tables(tables, analysis, data_macros))
    write_tex("sec_relationships.tex", gen_sec_relationships(rels, analysis))
    write_tex("sec_measures_table.tex", gen_sec_measures_table(analysis))
    write_tex("sec_pages.tex", gen_sec_pages(pages))
    write_tex("sec_interactivity.tex", gen_sec_interactivity(pages, bookmarks, theme_name, theme, report_meta))

    write_tex("app_visuals.tex", gen_app_visuals(pages))
    write_tex("app_relationships.tex", gen_app_relationships(rels, analysis))
    write_tex("app_powerquery.tex", gen_app_powerquery(tables, exprs))
    write_tex("app_measures.tex", gen_app_measures(analysis))

    # Full-coverage assertions on generated outputs
    app_vis_txt = (OUT / "app_visuals.tex").read_text(encoding="utf-8").replace("\\allowbreak{}", "")
    sec_pages_txt = (OUT / "sec_pages.tex").read_text(encoding="utf-8").replace("\\allowbreak{}", "")
    for p in pages:
        assert esc(p["displayName"]) in sec_pages_txt, f"Missing page in sec_pages.tex: {p['displayName']}"
        for v in p["visuals"]:
            assert esc(v["id"]) in app_vis_txt, f"Missing visual in app_visuals.tex: {v['id']}"
            assert esc(v["id"]) in sec_pages_txt, f"Missing visual in sec_pages.tex: {v['id']}"

    app_meas_txt = (OUT / "app_measures.tex").read_text(encoding="utf-8").replace("\\allowbreak{}", "")
    sec_meas_txt = (OUT / "sec_measures_table.tex").read_text(encoding="utf-8").replace("\\allowbreak{}", "")
    for mname in analysis["measures"]:
        assert esc(mname) in app_meas_txt, f"Missing measure in app_measures.tex: {mname}"
        assert esc(mname) in sec_meas_txt, f"Missing measure in sec_measures_table.tex: {mname}"

    app_rels_txt = (OUT / "app_relationships.tex").read_text(encoding="utf-8")
    sec_rels_txt = (OUT / "sec_relationships.tex").read_text(encoding="utf-8")
    for r in rels:
        assert esc(r["from_col"]) in app_rels_txt and esc(r["to_col"]) in app_rels_txt
        assert esc(r["from_col"]) in sec_rels_txt and esc(r["to_col"]) in sec_rels_txt

    app_pq_txt = (OUT / "app_powerquery.tex").read_text(encoding="utf-8")
    for e in exprs:
        assert esc(e["name"]) in app_pq_txt, f"Missing expression in app_powerquery.tex: {e['name']}"
    for tname in tables:
        assert esc(tname) in app_pq_txt, f"Missing table partition in app_powerquery.tex: {tname}"

    # Verify no non-ASCII left inside lstlisting blocks
    bad = set()
    for f in OUT.glob("*.tex"):
        for blk in re.findall(r"\\begin\{lstlisting\}.*?\\end\{lstlisting\}", f.read_text(encoding="utf-8"), re.S):
            bad |= {ch for ch in blk if ord(ch) > 127}
    assert not bad, f"Non-ASCII characters inside lstlisting blocks: {bad}"

    print(f"Generated {len(all_macros)} macros, {len(claims_records)} claims, "
          f"{len(pages)} pages, {sum(len(p['visuals']) for p in pages)} visuals, "
          f"{len(tables)} tables, {len(rels)} relationships, {len(analysis['measures'])} measures.")
    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings:
            print("  -", w)


if __name__ == "__main__":
    main()
