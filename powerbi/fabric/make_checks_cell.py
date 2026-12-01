"""Generate powerbi/fabric/checks_cell.py: a notebook cell that runs the checks.dax queries
against "IPL Model" and compares every number with docs/reference_numbers.md (pandas).

Run locally:  .venv/bin/python powerbi/fabric/make_checks_cell.py
Paste checks_cell.py into the Fabric notebook (after build cells). Prints PASS/FAIL per check.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "docs" / "reference_numbers.md"
OUT = Path(__file__).resolve().parent / "checks_cell.py"


def tables(md: str) -> dict[str, list[dict]]:
    out, name, rows, header = {}, None, [], None
    for line in md.splitlines() + [""]:
        if line.startswith("## "):
            name = line[3:].strip()
            rows, header = [], None
            continue
        if line.startswith("|"):
            cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            if header is None:
                header = cells
            elif not set(cells[0]) <= set(":- "):
                rows.append(dict(zip(header, cells)))
        elif header is not None and name:
            out[name] = rows
            header = None
    return out


ERA = {"A: 2008-17": "2008–17", "B: 2018-22": "2018–22", "C: 2023-26 (Impact Player)": "2023–26 Impact Player"}


def num(x):
    try:
        return float(x)
    except ValueError:
        return None


def build() -> list[dict]:
    t = tables(REF.read_text())
    checks = []

    def add(name, dax, key, cols, rows, tol):
        exp = {}
        for r in rows:
            k = r[key[1]] if isinstance(key, tuple) else r[key]
            exp[str(k)] = {dax_col: num(r[ref_col]) for dax_col, ref_col in cols.items()}
        checks.append({"name": name, "dax": dax, "key": key[0] if isinstance(key, tuple) else key,
                       "exp": exp, "tol": tol})

    add("Season scoring",
        """EVALUATE SUMMARIZECOLUMNS(dim_season[season_year],"Matches",[Matches],"Run Rate",[Run Rate],
        "Boundary %",[Boundary %]*100,"Dot Ball %",[Dot Ball %]*100,"Sixes per Match",[Sixes per Match],
        "Avg First Innings Total",[Avg First Innings Total],"200+ Innings %",[200+ Innings %]*100)""",
        ("dim_season[season_year]", "season"),
        {c: c for c in ["Matches", "Run Rate", "Boundary %", "Dot Ball %", "Sixes per Match",
                        "Avg First Innings Total", "200+ Innings %"]},
        t["Season scoring"], 0.0051)

    phase_rows = []
    for r in t["Run Rate by phase and season"]:
        for p in ("Powerplay", "Middle", "Death"):
            phase_rows.append({"k": f"{r['season']}|{p}", "Run Rate": r[p]})
    add("Run rate by phase and season",
        """EVALUATE SUMMARIZECOLUMNS(dim_season[season_year],dim_phase[Phase],"Run Rate",[Run Rate])""",
        ("dim_season[season_year]|dim_phase[Phase]", "k"), {"Run Rate": "Run Rate"}, phase_rows, 0.0051)

    add("Impact Player trend test",
        """EVALUATE SUMMARIZECOLUMNS(dim_season[season_year],"Forecast",[Pre-2023 Trend Forecast],
        "Above Trend",[Above Trend])""",
        ("dim_season[season_year]", "season"),
        {"Forecast": "Pre-2023 Trend Forecast", "Above Trend": "Above Trend"},
        t["Impact Player trend test"], 0.051)

    era_rows = [{**r, "k": ERA[r["era"]]} for r in t["Era comparison"]]
    add("Era comparison",
        """EVALUATE SUMMARIZECOLUMNS(dim_season[era_group],"Avg First Innings Total",[Avg First Innings Total],
        "200+ Innings %",[200+ Innings %]*100,"Run Rate",[Run Rate])""",
        ("dim_season[era_group]", "k"),
        {"Avg First Innings Total": "Avg First Innings Total", "200+ Innings %": "200+ Innings %",
         "Run Rate": "Run Rate"}, era_rows, 0.0051)

    pe = []
    for r in t["Run Rate by phase and era"]:
        if r["era"] in ERA:
            for p in ("Powerplay", "Middle", "Death"):
                pe.append({"k": f"{ERA[r['era']]}|{p}", "Run Rate": r[p]})
    add("Run rate by phase and era",
        """EVALUATE SUMMARIZECOLUMNS(dim_season[era_group],dim_phase[Phase],"Run Rate",[Run Rate])""",
        ("dim_season[era_group]|dim_phase[Phase]", "k"), {"Run Rate": "Run Rate"}, pe, 0.0051)

    bo = []
    for r in t["Batting order by era"]:
        for a, b in ERA.items():
            bo.append({"k": f"{r['grp']}|{b}", "Strike Rate": r[f"('Strike Rate', '{a}')"]})
    add("Batting order strike rate by era",
        """EVALUATE SUMMARIZECOLUMNS(dim_batting_position[position_group],dim_season[era_group],
        "Strike Rate",[Strike Rate])""",
        ("dim_batting_position[position_group]|dim_season[era_group]", "k"), {"Strike Rate": "Strike Rate"},
        bo, 0.051)

    lo = [{"k": b, "v": r[f"('Share of batter runs %', '{a}')"]}
          for r in t["Batting order by era"] if r["grp"].startswith("Lower") for a, b in ERA.items()]
    add("Lower order runs % by era",
        """EVALUATE SUMMARIZECOLUMNS(dim_season[era_group],"Lower Order Runs %",[Lower Order Runs %]*100)""",
        ("dim_season[era_group]", "k"), {"Lower Order Runs %": "v"}, lo, 0.051)

    toss = [r for r in t["Toss and chasing by season"] if r["season"] != "All seasons"]
    add("Toss and chasing by season",
        """EVALUATE SUMMARIZECOLUMNS(dim_season[season_year],"Field First %",[Field First %]*100,
        "Toss Winner Win %",[Toss Winner Win %]*100,"Chasing Win %",[Chasing Win %]*100)""",
        ("dim_season[season_year]", "season"),
        {c: c for c in ["Field First %", "Toss Winner Win %", "Chasing Win %"]}, toss, 0.051)
    allr = [dict(r, k="all") for r in t["Toss and chasing by season"] if r["season"] == "All seasons"]
    add("Toss and chasing overall",
        """EVALUATE ROW("k","all","Field First %",[Field First %]*100,"Toss Winner Win %",[Toss Winner Win %]*100,
        "Chasing Win %",[Chasing Win %]*100)""",
        ("[k]", "k"), {c: c for c in ["Field First %", "Toss Winner Win %", "Chasing Win %"]}, allr, 0.051)

    add("Venues (25+ matches)",
        """EVALUATE SUMMARIZECOLUMNS(dim_venue[Venue],"Matches",[Matches],
        "Avg First Innings Total",[Avg First Innings Total],"Chasing Win %",[Chasing Win %]*100)""",
        ("dim_venue[Venue]", "venue"),
        {"Matches": "Matches", "Avg First Innings Total": "Avg First Innings Total",
         "Chasing Win %": "Chasing Win %"}, t["Venues (25+ matches)"], 0.051)

    add("Franchises",
        """EVALUATE SUMMARIZECOLUMNS(dim_team[Franchise],"Matches",[Decided Matches Played],"Seasons",[Seasons],
        "Win %",[Win %]*100,"Titles",[Titles])""",
        ("dim_team[Franchise]", "Franchise"),
        {"Matches": "Matches", "Seasons": "Seasons", "Win %": "Win %", "Titles": "Titles"},
        t["Franchises"], 0.051)

    add("Top 10 run scorers",
        """EVALUATE SUMMARIZECOLUMNS(dim_player[player_name],"Runs",[Batter Runs],"Balls Faced",[Balls Faced],
        "Strike Rate",[Strike Rate])""",
        ("dim_player[player_name]", "batter_id"),
        {"Runs": "Runs", "Balls Faced": "Balls Faced", "Strike Rate": "Strike Rate"},
        t["Top 10 run scorers"], 0.051)

    add("Top 10 wicket takers",
        """EVALUATE SUMMARIZECOLUMNS(dim_player[player_name],"Wickets",[Bowler Wickets],"Balls",[Balls Bowled],
        "Runs",[Runs Conceded],"Economy",[Economy])""",
        ("dim_player[player_name]", "bowler_id"),
        {"Wickets": "Wickets", "Balls": "Balls", "Runs": "Runs", "Economy": "Economy"},
        t["Top 10 wicket takers"], 0.0051)

    add("Death specialists 2023-26",
        """EVALUATE SUMMARIZECOLUMNS(dim_player[player_name],TREATAS({"Death"},dim_phase[Phase]),
        FILTER(ALL(dim_season[season_year]),dim_season[season_year]>=2023),
        "Balls",[Balls Bowled],"Runs",[Runs Conceded],"Wickets",[Bowler Wickets],"Economy",[Economy])""",
        ("dim_player[player_name]", "bowler_id"),
        {"Balls": "Balls", "Runs": "Runs", "Wickets": "Wickets", "Economy": "Economy"},
        t["Death specialists 2023-26 (200+ balls)"], 0.0051)

    checks.append({"name": "Franchise filter reaches Seasons (GT = 5) and League Economy death 2023+ = 10.70",
                   "dax": """EVALUATE ROW("k","x","GT Seasons",CALCULATE([Seasons],dim_team[Franchise]="Gujarat Titans"),
                   "League Economy",CALCULATE([League Economy],dim_phase[Phase]="Death",dim_season[season_year]>=2023),
                   "DRS Overturned %",[DRS Overturned %]*100,"Death RR 2023+",CALCULATE([Run Rate],dim_phase[Phase]="Death",dim_season[season_year]>=2023))""",
                   "key": "[k]", "exp": {"x": {"GT Seasons": 5, "League Economy": 10.70,
                                               "DRS Overturned %": 29.6, "Death RR 2023+": 10.85}},
                   "tol": 0.051})
    return checks


CELL = r'''# ==== IPL Model verification (generated by powerbi/fabric/make_checks_cell.py) ====
import json, math
import sempy.fabric as fabric
CHECKS = json.loads(r"""__CHECKS__""")

def keyof(row, keyspec):
    parts = []
    for k in keyspec.split("|"):
        v = row[k]
        if isinstance(v, float) and v.is_integer(): v = int(v)
        parts.append(str(v))
    return "|".join(parts)

total_bad = 0
for c in CHECKS:
    try:
        df = fabric.evaluate_dax("IPL Model", c["dax"])
    except Exception as e:
        print("ERROR", c["name"], str(e)[:300]); total_bad += 1; continue
    got = {keyof(r, c["key"]): r for r in df.to_dict("records")}
    bad, n = [], 0
    for k, cols in c["exp"].items():
        r = got.get(k)
        for col, ev in cols.items():
            if ev is None or (isinstance(ev, float) and math.isnan(ev)): continue
            n += 1
            gv = None if r is None else r.get("[" + col + "]")
            if (gv is None or (isinstance(gv, float) and math.isnan(gv))) and ev == 0: gv = 0  # blank count = 0
            if gv is None or (isinstance(gv, float) and math.isnan(gv)) or abs(float(gv) - ev) > c["tol"] * max(1, 10 ** 0):
                bad.append((k, col, ev, gv))
    total_bad += len(bad)
    print(("PASS " if not bad else "FAIL ") + c["name"] + f"  ({n - len(bad)}/{n})")
    for b in bad[:6]:
        print("     ", b)
print("ALL CHECKS PASS" if total_bad == 0 else f"{total_bad} mismatches")
'''


def main():
    checks = build()
    OUT.write_text(CELL.replace("__CHECKS__", json.dumps(checks, ensure_ascii=False)))
    n = sum(len(v) for c in checks for v in c["exp"].values())
    print(f"{len(checks)} checks, {n} values -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
