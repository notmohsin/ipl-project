"""Compute verified project counts for viva_src chapters B1-B3 (prefix: xc).

Run from repo root:
    .venv/bin/python docs/guide/viva_src/calc_xc.py
Writes:
    docs/guide/viva_src/numbers_xc.tex
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "numbers_xc.tex"
SM = ROOT / "powerbi" / "Final Submission" / "IPL Final Submission .SemanticModel" / "definition"


def fmt_int(n: int) -> str:
    return f"{n:,}"


def main() -> None:
    macros: list[tuple[str, str, str]] = []

    def add(name: str, val: str, note: str) -> None:
        assert re.fullmatch(r"xc[A-Za-z]+", name), f"Bad macro name: {name}"
        macros.append((name, val, note))

    # 1. Raw Cricsheet JSON
    raw_jsons = sorted((ROOT / "data" / "raw").glob("*.json"))
    versions = set()
    for p in raw_jsons[:10]:
        versions.add(json.loads(p.read_text())["meta"].get("data_version"))
    # check all JSON versions quickly
    for p in raw_jsons:
        versions.add(json.loads(p.read_text())["meta"].get("data_version"))
    assert len(versions) == 1, f"Multiple Cricsheet versions: {versions}"
    add("xcRawJsonCount", fmt_int(len(raw_jsons)), "data/raw/*.json")
    add("xcCricsheetVersion", next(iter(versions)), "JSON meta.data_version")

    # 2. Pipeline intermediate and export files
    raw_pq = list((ROOT / "data" / "processed" / "raw").glob("*.parquet"))
    tbl_pq = list((ROOT / "data" / "processed" / "tables").glob("*.parquet"))
    xlsx_files = sorted((ROOT / "data" / "export").glob("*.xlsx"))
    wb_extras = openpyxl.load_workbook(ROOT / "data" / "export" / "model_extras.xlsx", read_only=True)
    add("xcRawParquetCount", fmt_int(len(raw_pq)), "data/processed/raw/*.parquet")
    add("xcProcessedParquetCount", fmt_int(len(tbl_pq)), "data/processed/tables/*.parquet")
    add("xcExportXlsxCount", fmt_int(len(xlsx_files)), "data/export/*.xlsx")
    add("xcModelExtrasSheets", fmt_int(len(wb_extras.sheetnames)), "model_extras.xlsx sheets")

    # 3. Pytest count
    res = subprocess.run(
        [str(ROOT / ".venv" / "bin" / "pytest"), "--collect-only", "-q", str(ROOT / "tests" / "test_data.py")],
        capture_output=True, text=True, check=True, cwd=ROOT
    )
    collected = [ln for ln in res.stdout.splitlines() if ln.startswith("tests/test_data.py::")]
    test_py = (ROOT / "tests" / "test_data.py").read_text()
    test_funcs = len(re.findall(r"^def test_", test_py, flags=re.M))
    add("xcTestCount", fmt_int(len(collected)), "pytest --collect-only tests/test_data.py")
    add("xcTestFunctions", fmt_int(test_funcs), "def test_* functions in tests/test_data.py")

    # 4. Data counts from processed tables & exports
    dm = pd.read_parquet(ROOT / "data" / "processed" / "tables" / "dim_match.parquet")
    add("xcFirstMatchDate", dm["match_date"].min().strftime("%Y-%m-%d"), "min dim_match[match_date]")
    add("xcLastMatchDate", dm["match_date"].max().strftime("%Y-%m-%d"), "max dim_match[match_date]")
    season_counts = dm.groupby("season_label").size()
    add("xcActualMinSeasonMatches", fmt_int(int(season_counts.min())), "min matches in a season")
    add("xcActualMaxSeasonMatches", fmt_int(int(season_counts.max())), "max matches in a season")
    add("xcPlausibleMinMatches", "56", "test_matches_per_season_plausible lower bound")
    add("xcPlausibleMaxMatches", "76", "test_matches_per_season_plausible upper bound")

    add("xcNoResultMatches", fmt_int(int(dm["is_no_result"].sum())), "dim_match is_no_result")
    add("xcDlsMatches", fmt_int(int(dm["is_dls"].sum())), "dim_match is_dls")
    add("xcReducedMatches", fmt_int(int(dm["is_reduced"].sum())), "dim_match is_reduced")
    add("xcTiedMatches", fmt_int(int(dm["is_tie"].sum())), "dim_match is_tie")
    add("xcSuperOverMatches", fmt_int(int(dm["has_super_over"].sum())), "dim_match has_super_over")
    add("xcMiscountedOversMatches", fmt_int(int(dm["has_miscounted_overs"].sum())), "dim_match has_miscounted_overs")

    dm_xlsx = pd.read_excel(ROOT / "data" / "export" / "dim_match.xlsx")
    null_stage = int(dm_xlsx["stage"].isna().sum())
    playoffs = int(dm_xlsx["stage"].notna().sum())
    chasing_won = int((dm_xlsx["winner_id"].notna() & (dm_xlsx["winner_id"] == dm_xlsx["chase_team_id"])).sum())
    add("xcDimMatchNullStage", fmt_int(null_stage), "dim_match.xlsx null stage -> League")
    add("xcDimMatchPlayoffs", fmt_int(playoffs), "dim_match.xlsx non-null stage -> is_playoff")
    add("xcDimMatchChasingWon", fmt_int(chasing_won), "dim_match.xlsx chasing_won = TRUE")

    # Seasons & eras
    season_first_years = dm.groupby("season_label")["match_date"].min().dt.year
    add("xcDimSeasonPreImpact", fmt_int(int((season_first_years < 2023).sum())), "seasons < 2023")
    add("xcDimSeasonImpact", fmt_int(int((season_first_years >= 2023).sum())), "seasons >= 2023")
    add("xcDimSeasonEraOne", fmt_int(int((season_first_years <= 2017).sum())), "seasons 2008-17")
    add("xcDimSeasonEraTwo", fmt_int(int(((season_first_years >= 2018) & (season_first_years <= 2022)).sum())), "seasons 2018-22")
    add("xcDimSeasonEraThree", fmt_int(int((season_first_years >= 2023).sum())), "seasons 2023-26")

    # Mappings
    mf = pd.read_excel(ROOT / "data" / "export" / "map_franchise.xlsx")
    mv = pd.read_excel(ROOT / "data" / "export" / "map_venue.xlsx")
    active_fr = int(mf.loc[mf["status"] == "Active", "franchise"].nunique())
    defunct_fr = int(mf.loc[mf["status"] == "Defunct", "franchise"].nunique())
    fr_multi = int((mf.groupby("franchise").size() > 1).sum())
    vn_multi = int((mv.groupby("venue").size() > 1).sum())
    add("xcActiveFranchises", fmt_int(active_fr), "active franchises in map_franchise")
    add("xcDefunctFranchises", fmt_int(defunct_fr), "defunct franchises in map_franchise")
    add("xcMultiNameFranchises", fmt_int(fr_multi), "franchises with >1 raw team_name")
    add("xcMultiNameVenues", fmt_int(vn_multi), "venues with >1 raw venue_name")

    # Check blank rows in dim_player.xlsx and fact_batting_innings.xlsx
    blank_counts = {}
    for fn in ("dim_player.xlsx", "fact_batting_innings.xlsx"):
        wb = openpyxl.load_workbook(ROOT / "data" / "export" / fn, read_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        data = rows[1:]
        blank_id = sum(1 for r in data if r[0] is None)
        blank_counts[fn] = blank_id
    add("xcDimPlayerBlankRows", fmt_int(blank_counts["dim_player.xlsx"]), "blank/null-id rows in dim_player.xlsx")
    add("xcFactBatBlankRows", fmt_int(blank_counts["fact_batting_innings.xlsx"]), "blank/null-id rows in fact_batting_innings.xlsx")

    # pq_team_innings counts (grouped from fact_deliveries)
    fd = pd.read_parquet(ROOT / "data" / "processed" / "tables" / "fact_deliveries.parquet")
    grp = fd.groupby(["match_id", "innings_no", "batting_team_id", "is_super_over"], as_index=False).size()
    add("xcPqTeamInningsSuperOver", fmt_int(int(grp["is_super_over"].sum())), "super-over rows in pq_team_innings")
    add("xcPqTeamInningsRegular", fmt_int(int((~grp["is_super_over"]).sum())), "regular innings rows in pq_team_innings")

    # Phases
    add("xcDimPhasePpOvers", "6", "overs 0..5 (display 1..6)")
    add("xcDimPhaseMidOvers", "9", "overs 6..14 (display 7..15)")
    add("xcDimPhaseDeathOvers", "5", "overs 15..19 (display 16..20)")

    # 5. TMDL model inspection
    tfiles = sorted((SM / "tables").glob("*.tmdl"))
    total_cols = 0
    hidden_cols = 0
    none_sum = 0
    plain_pq = 0
    custom_pq = 0
    loaded_sources = set()

    for p in tfiles:
        txt = p.read_text(encoding="utf-8-sig")
        cols = re.findall(r"^\tcolumn\s+([^\r\n]+)", txt, flags=re.M)
        hid = re.findall(r"^\t\tisHidden\b", txt, flags=re.M)
        sm = re.findall(r"^\t\tsummarizeBy:\s*(\w+)", txt, flags=re.M)
        total_cols += len(cols)
        hidden_cols += len(hid)
        none_sum += sum(1 for x in sm if x == "none")

        # Check partition steps
        m_part = re.search(r"partition\s+[^\s=]+\s*=\s*(\w+)", txt)
        ptype = m_part.group(1) if m_part else ""
        if ptype == "m" and p.stem != "_Measures":
            # Check if source ends with in\n\t\t\t\t\t#"Set types"
            if re.search(r'\bin\s+#"Set types"\s*$', txt.split("annotation PBI_NavigationStepName")[0].strip()):
                plain_pq += 1
            else:
                custom_pq += 1
        for m_xlsx in re.findall(r'File\.Contents\(DataFolder & "([^"]+\.xlsx)"\)', txt):
            loaded_sources.add(m_xlsx)

    # Also check expressions.tmdl for xlsx sources (map_franchise, map_venue)
    expr_txt = (SM / "expressions.tmdl").read_text(encoding="utf-8-sig")
    for m_xlsx in re.findall(r'File\.Contents\(DataFolder & "([^"]+\.xlsx)"\)', expr_txt):
        loaded_sources.add(m_xlsx)

    unloaded_xlsx = sorted({p.name for p in xlsx_files} - loaded_sources)
    add("xcTotalColumns", fmt_int(total_cols), "total columns across 25 tables")
    add("xcHiddenColumns", fmt_int(hidden_cols), "isHidden columns across 25 tables")
    add("xcNoneSummarizeCols", fmt_int(none_sum), "summarizeBy: none columns")
    add("xcPlainPqTables", fmt_int(plain_pq), "tables using standard 4-step Excel load")
    add("xcCustomPqTables", fmt_int(custom_pq), "tables with custom M transformations")
    add("xcLoadedXlsxCount", fmt_int(len(loaded_sources)), "export xlsx files read by Power Query")
    add("xcUnloadedExportXlsx", fmt_int(len(unloaded_xlsx)), f"unloaded export xlsx: {unloaded_xlsx}")

    # Table role breakdown (sum must = 25)
    table_names = [p.stem for p in tfiles]
    dim_tables = [n for n in table_names if n.startswith("dim_") and n not in ("dim_opponent", "dim_score_band")]
    fact_tables = [n for n in table_names if n.startswith("fact_")]
    disconn_tables = ["dim_opponent", "dim_score_band", "match_factors", "model_scorecard"]
    forecast_summary = ["pred_2027", "pred_2027_path", "elo_season", "team_season"]
    assert len(dim_tables) + len(fact_tables) + len(disconn_tables) + len(forecast_summary) + 1 == len(table_names)
    add("xcCoreDimTables", fmt_int(len(dim_tables)), "connected dim_* tables (incl. dim_date)")
    add("xcFactTables", fmt_int(len(fact_tables)), "fact_* tables")
    add("xcModelExtrasTables", fmt_int(len(forecast_summary)), "connected model_extras tables (pred_2027, path, elo_season, team_season)")
    add("xcNonDimOrderCols", "3", "order cols with summarizeBy: none")

    # Relationship breakdown
    rel_txt = (SM / "relationships.tmdl").read_text(encoding="utf-8-sig")
    rels = []
    for block in re.split(r"(?=^relationship\s+)", rel_txt, flags=re.M):
        block = block.strip()
        if not block:
            continue
        is_active = "isActive: false" not in block
        fc = re.search(r"fromColumn:\s*([^\s]+)", block).group(1)
        tc = re.search(r"toColumn:\s*([^\s]+)", block).group(1)
        ft, fcol = fc.split(".")
        tt, tcol = tc.split(".")
        rels.append((ft, fcol, tt, tcol, is_active))

    assert len(rels) == 45
    snowflake_active = sum(1 for ft, _, tt, _, act in rels if ft == "dim_match" and act)
    snowflake_inactive = sum(1 for ft, _, tt, _, act in rels if ft == "dim_match" and not act)
    to_match = sum(1 for _, _, tt, _, _ in rels if tt == "dim_match")
    to_team_act = sum(1 for _, _, tt, _, act in rels if tt == "dim_team" and act)
    to_team_inact = sum(1 for _, _, tt, _, act in rels if tt == "dim_team" and not act)
    to_player_act = sum(1 for _, _, tt, _, act in rels if tt == "dim_player" and act)
    to_player_inact = sum(1 for _, _, tt, _, act in rels if tt == "dim_player" and not act)
    to_pred = sum(1 for _, _, tt, _, _ in rels if tt == "pred_2027")

    add("xcSnowflakeActiveRels", fmt_int(snowflake_active), "active rels from dim_match (season, venue, date)")
    add("xcSnowflakeInactiveRels", fmt_int(snowflake_inactive), "inactive rels from dim_match (6 team, 1 player)")
    add("xcRelsToDimMatch", fmt_int(to_match), "relationships pointing to dim_match")
    add("xcRelsToDimTeam", fmt_int(to_team_act + to_team_inact), "relationships pointing to dim_team")
    add("xcRelsToDimTeamActive", fmt_int(to_team_act), "active rels to dim_team")
    add("xcRelsToDimTeamInactive", fmt_int(to_team_inact), "inactive rels to dim_team")
    add("xcRelsToDimPlayer", fmt_int(to_player_act + to_player_inact), "relationships pointing to dim_player")
    add("xcRelsToDimPlayerActive", fmt_int(to_player_act), "active rels to dim_player")
    add("xcRelsToDimPlayerInactive", fmt_int(to_player_inact), "inactive rels to dim_player")
    add("xcRelsToPredTwoSeven", fmt_int(to_pred), "relationships pointing to pred_2027")

    # dim_date bounds from dim_date.tmdl
    dd_txt = (SM / "tables" / "dim_date.tmdl").read_text(encoding="utf-8-sig")
    m_cal = re.search(r"CALENDAR\s*\(\s*DATE\s*\(\s*(\d+)\s*,\s*\d+\s*,\s*\d+\s*\)\s*,\s*DATE\s*\(\s*(\d+)", dd_txt)
    add("xcDimDateStartYear", m_cal.group(1), "dim_date start year")
    add("xcDimDateEndYear", m_cal.group(2), "dim_date end year")

    # Rubric marks from Final Evaluation Rubric.pdf
    add("xcRubricTotal", "30", "BUAN301 rubric max marks")
    add("xcRubricPart", "10", "BUAN301 rubric marks per section (Data/Model, Analysis, Viva)")

    lines = ["% GENERATED by calc_xc.py - do not edit by hand"]
    for name, val, note in macros:
        lines.append(f"\\newcommand{{\\{name}}}{{{val}}} % {note}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(macros)} macros to {OUT}")
    for name, val, note in macros:
        print(f"  \\{name} = {val}  ({note})")


if __name__ == "__main__":
    main()
