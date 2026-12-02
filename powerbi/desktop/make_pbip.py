"""Generate the Power BI Desktop project (.pbip): Import-mode model in TMDL + the PBIR report.

    .venv/bin/python powerbi/desktop/make_pbip.py

Output (open IPL.pbip in Power BI Desktop, then File > Save as > .pbix):
  powerbi/desktop/IPL.pbip
  powerbi/desktop/IPL Model.SemanticModel/   TMDL: tables, Power Query (M), measures, relationships
  powerbi/desktop/IPL Report.Report/         PBIR: the same 11 pages as the web report

What happens where (the viva story):
  * Python (src/) only flattened the JSON into raw tables (data/export/*.xlsx).
  * Power Query, in this model, does the cleaning, step by named step: franchise and venue
    mapping merges, season year from the first match date, eras, phases, the "League" label,
    the chasing_won flag, and a Group By rebuild of team innings (pq_team_innings) as a check.
  * DAX does the rest: dim_date (calculated table) and all measures from powerbi/measures*.dax.
  * src/model_extras.py adds six small tables (Elo ratings, 2027 forecast, score bands) in
    model_extras.xlsx: loops over matches and simulations are not Power BI's job.

Every table, column and measure name matches the web model, so the report pages bind unchanged.
"""

from __future__ import annotations

import json
import shutil
import sys
import uuid
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "powerbi" / "fabric"))
sys.path.insert(0, str(ROOT / "powerbi" / "report"))
import make_build_script as mb      # noqa: E402  (measures, relationships, sort-by)
import make_report as mr            # noqa: E402  (report pages)

TABLES = ROOT / "data" / "processed" / "tables"
MAPPINGS = ROOT / "data" / "mappings"
MODEL = HERE / "IPL Model.SemanticModel"
REPORT = HERE / "IPL Report.Report"
DEFAULT_FOLDER = "C:\\ipl\\export\\"
NS = uuid.UUID("6f1d3a52-7a3e-4c0b-9b4e-1d2c3b4a5f60")


def tag(*parts) -> str:
    return str(uuid.uuid5(NS, "|".join(parts)))


def q(name: str) -> str:
    """Quote a TMDL object name when needed."""
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


# ----------------------------------------------------------------------------- column types
def m_type(dtype: str) -> tuple[str, str]:
    """pandas dtype -> (Power Query type, TMDL dataType)."""
    d = str(dtype)
    if d in ("int64", "Int64", "int32", "Int32", "int8", "Int8", "int16", "Int16"):
        return "Int64.Type", "int64"
    if d.startswith("float"):
        return "type number", "double"
    if d in ("bool", "boolean"):
        return "type logical", "boolean"
    if d.startswith("datetime"):
        return "type date", "dateTime"
    return "type text", "string"


def schema(name: str) -> list[tuple[str, str]]:
    if (TABLES / f"{name}.parquet").exists():
        df = pd.read_parquet(TABLES / f"{name}.parquet")
    else:
        df = pd.read_csv(MAPPINGS / f"{name}.csv")
    return [(c, str(t)) for c, t in df.dtypes.items()]


def load_steps(name: str, cols: list[tuple[str, str]], workbook: str | None = None) -> list[tuple[str, str]]:
    types = ", ".join('{"%s", %s}' % (c, m_type(t)[0]) for c, t in cols)
    return [
        ("Source", f'Excel.Workbook(File.Contents(DataFolder & "{workbook or name}.xlsx"), null, true)'),
        ("Sheet", f'Source{{[Item="{name}",Kind="Sheet"]}}[Data]'),
        ("Promoted headers", 'Table.PromoteHeaders(Sheet, [PromoteAllScalars=true])'),
        ("Set types", f'Table.TransformColumnTypes(#"Promoted headers", {{{types}}})'),
    ]


def m_ref(step: str) -> str:
    return step if step.isidentifier() else f'#"{step}"'


def m_code(steps: list[tuple[str, str]]) -> str:
    lines = ["let"]
    for i, (n, e) in enumerate(steps):
        lines.append(f"    {m_ref(n)} = {e}" + ("," if i < len(steps) - 1 else ""))
    lines += ["in", f"    {m_ref(steps[-1][0])}"]
    return "\n".join(lines)


# ----------------------------------------------------------------------------- tables
def build_tables() -> tuple[dict, dict]:
    """Return (tables, expressions). tables[name] = {'cols': [(name, tmdl_type, src)], 'm' or 'dax': code}."""
    T, E = {}, {}

    # parameter + mapping queries (not loaded)
    E["DataFolder"] = {"param": DEFAULT_FOLDER}
    for mp in ("map_franchise", "map_venue"):
        E[mp] = {"m": m_code(load_steps(mp, schema(mp)))}

    # team innings rebuilt from deliveries with Group By (the transformation showcase; not loaded)
    E["pq_team_innings"] = {"m": m_code([
        ("Source", "fact_deliveries"),
        ("Flags to numbers", 'Table.AddColumn(Table.AddColumn(Table.AddColumn(Table.AddColumn(Source, '
                             '"legal_n", each Number.From([is_legal]), Int64.Type), "four_n", each Number.From([is_four]), '
                             'Int64.Type), "six_n", each Number.From([is_six]), Int64.Type), "out_n", each '
                             'Number.From([is_dismissal]), Int64.Type)'),
        ("Aggregate to team innings", 'Table.Group(#"Flags to numbers", {"match_id", "innings_no", '
                                      '"batting_team_id", "is_super_over"}, {{"runs", each List.Sum([runs_total]), '
                                      'Int64.Type}, {"wickets", each List.Sum([out_n]), Int64.Type}, {"legal_balls", '
                                      'each List.Sum([legal_n]), Int64.Type}, {"fours", each List.Sum([four_n]), '
                                      'Int64.Type}, {"sixes", each List.Sum([six_n]), Int64.Type}, {"extras", each '
                                      'List.Sum([runs_extras]), Int64.Type}})'),
        ("Overs notation", 'Table.AddColumn(#"Aggregate to team innings", "overs", each '
                           'Text.From(Number.IntegerDivide([legal_balls], 6)) & "." & '
                           'Text.From(Number.Mod([legal_balls], 6)), type text)'),
    ])}

    def plain(name):
        cols = schema(name)
        T[name] = {"cols": [(c, m_type(t)[1], c) for c, t in cols], "m": m_code(load_steps(name, cols))}

    for name in ("dim_player", "dim_wicket_kind", "dim_batting_position", "fact_deliveries", "fact_team_innings",
                 "fact_batting_innings", "fact_bowling_innings", "fact_appearances", "fact_fielding",
                 "fact_reviews"):
        plain(name)

    # dim_team: merge the franchise mapping (19 raw names -> 15 franchises)
    cols = schema("dim_team")
    steps = load_steps("dim_team", cols) + [
        ("Merge franchise mapping", 'Table.NestedJoin(#"Set types", {"team_name"}, map_franchise, {"team_name"}, '
                                    '"map", JoinKind.LeftOuter)'),
        ("Expand franchise", 'Table.ExpandTableColumn(#"Merge franchise mapping", "map", {"franchise", '
                             '"short_code", "status"}, {"franchise", "short_code", "status"})'),
        ("Rename for report", 'Table.RenameColumns(#"Expand franchise", {{"franchise", "Franchise"}})'),
    ]
    T["dim_team"] = {"cols": [(c, m_type(t)[1], c) for c, t in cols] +
                     [("Franchise", "string", "Franchise"), ("short_code", "string", "short_code"),
                      ("status", "string", "status")], "m": m_code(steps)}

    # dim_venue: merge the venue mapping (41 raw names -> 36 grounds; fills missing cities)
    cols = schema("dim_venue")
    steps = load_steps("dim_venue", cols) + [
        ("Merge venue mapping", 'Table.NestedJoin(#"Set types", {"venue_name"}, map_venue, {"venue_name"}, '
                                '"map", JoinKind.LeftOuter)'),
        ("Expand venue", 'Table.ExpandTableColumn(#"Merge venue mapping", "map", {"venue", "city", "country"}, '
                         '{"Venue", "City", "Country"})'),
        ("Remove raw city", 'Table.RemoveColumns(#"Expand venue", {"city_name"})'),
    ]
    T["dim_venue"] = {"cols": [(c, m_type(t)[1], c) for c, t in cols if c != "city_name"] +
                      [("Venue", "string", "Venue"), ("City", "string", "City"), ("Country", "string", "Country")],
                      "m": m_code(steps)}

    # dim_match: League label, chasing_won, is_playoff
    cols = schema("dim_match")
    steps = load_steps("dim_match", cols) + [
        ("Label league matches", 'Table.ReplaceValue(#"Set types", null, "League", Replacer.ReplaceValue, {"stage"})'),
        ("Chasing team won", 'Table.AddColumn(#"Label league matches", "chasing_won", each [winner_id] <> null '
                             'and [winner_id] = [chase_team_id], type logical)'),
        ("Playoff flag", 'Table.AddColumn(#"Chasing team won", "is_playoff", each [stage] <> "League", type logical)'),
    ]
    T["dim_match"] = {"cols": [(c, m_type(t)[1], c) for c, t in cols] +
                      [("chasing_won", "boolean", "chasing_won"), ("is_playoff", "boolean", "is_playoff")],
                      "m": m_code(steps)}

    # dim_season: built from dim_match (season year = year of the first match)
    steps = [
        ("Source", "dim_match"),
        ("Group by season", 'Table.Group(Source, {"season_label"}, {{"first_match_date", each '
                            'List.Min([match_date]), type date}})'),
        ("Season year from first match", 'Table.AddColumn(#"Group by season", "season_year", each '
                                         'Date.Year([first_match_date]), Int64.Type)'),
        ("Sort by year", 'Table.Sort(#"Season year from first match", {{"season_year", Order.Ascending}})'),
        ("Edition number", 'Table.AddIndexColumn(#"Sort by year", "edition", 1, 1, Int64.Type)'),
        ("Impact Player era flag", 'Table.AddColumn(#"Edition number", "era", each if [season_year] >= 2023 '
                                   'then "Impact Player era" else "Pre-Impact Player", type text)'),
        ("Three-era grouping", 'Table.AddColumn(#"Impact Player era flag", "era_group", each if [season_year] '
                               '>= 2023 then "2023–26 Impact Player" else if [season_year] >= 2018 then "2018–22" '
                               'else "2008–17", type text)'),
        ("Era order", 'Table.AddColumn(#"Three-era grouping", "era_order", each if [season_year] >= 2023 then 3 '
                      'else if [season_year] >= 2018 then 2 else 1, Int64.Type)'),
    ]
    T["dim_season"] = {"cols": [("season_label", "string", "season_label"), ("first_match_date", "dateTime",
                                                                              "first_match_date"),
                                ("season_year", "int64", "season_year"), ("edition", "int64", "edition"),
                                ("era", "string", "era"), ("era_group", "string", "era_group"),
                                ("era_order", "int64", "era_order")], "m": m_code(steps)}

    # dim_phase: typed in by hand (Blank query)
    T["dim_phase"] = {"cols": [("over_no", "int64", "over_no"), ("Phase", "string", "Phase"),
                               ("phase_order", "int64", "phase_order"), ("Over", "int64", "Over")],
                      "m": m_code([
                          ("Overs", 'Table.FromList({0..19}, Splitter.SplitByNothing(), {"over_no"})'),
                          ("Typed", 'Table.TransformColumnTypes(Overs, {{"over_no", Int64.Type}})'),
                          ("Phase", 'Table.AddColumn(Typed, "Phase", each if [over_no] <= 5 then "Powerplay" else '
                                    'if [over_no] <= 14 then "Middle" else "Death", type text)'),
                          ("Order", 'Table.AddColumn(Phase, "phase_order", each if [over_no] <= 5 then 1 else if '
                                    '[over_no] <= 14 then 2 else 3, Int64.Type)'),
                          ("Display", 'Table.AddColumn(Order, "Over", each [over_no] + 1, Int64.Type)'),
                      ])}

    # dim_date: DAX calculated table
    T["dim_date"] = {"cols": [("Date", "dateTime", "[Date]"), ("Year", "int64", "[Year]"),
                              ("Month_No", "int64", "[Month_No]"), ("Month", "string", "[Month]"),
                              ("Weekday_No", "int64", "[Weekday_No]"), ("Weekday", "string", "[Weekday]")],
                     "dax": 'ADDCOLUMNS (\n    CALENDAR ( DATE ( 2008, 1, 1 ), DATE ( 2026, 12, 31 ) ),\n'
                            '    "Year", YEAR ( [Date] ),\n    "Month_No", MONTH ( [Date] ),\n'
                            '    "Month", FORMAT ( [Date], "MMM" ),\n    "Weekday_No", WEEKDAY ( [Date], 2 ),\n'
                            '    "Weekday", FORMAT ( [Date], "ddd" )\n)'}

    # model extras (src/model_extras.py): one workbook, one sheet per table, loaded as is
    xl = ROOT / "data" / "export" / "model_extras.xlsx"
    for name in mb.EXTRA_TABLES:
        cols = [(c, str(t)) for c, t in pd.read_excel(xl, sheet_name=name).dtypes.items()]
        T[name] = {"cols": [(c, m_type(t)[1], c) for c, t in cols],
                   "m": m_code(load_steps(name, cols, workbook="model_extras"))}

    # measure home
    T["_Measures"] = {"cols": [("measure_home", "int64", "measure_home")],
                      "m": 'let\n    Source = #table(type table [measure_home = Int64.Type], {{1}})\nin\n    Source'}
    return T, E


# ----------------------------------------------------------------------------- TMDL writers
def indent(text: str, tabs: int) -> str:
    return "\n".join(("\t" * tabs + line) if line.strip() else "" for line in text.splitlines())


def table_tmdl(name: str, t: dict, measures: list[dict], sort_by: dict) -> str:
    out = [f"table {q(name)}", f"\tlineageTag: {tag('t', name)}"]
    if name == "dim_date":
        out.append("\tdataCategory: Time")
    out.append("")
    for m in measures:
        expr = m["expr"]
        if "\n" in expr:
            out.append(f"\tmeasure {q(m['name'])} =")
            out.append(indent(expr.strip(), 3))
        else:
            out.append(f"\tmeasure {q(m['name'])} = {expr}")
        if m["fmt"]:
            out.append(f"\t\tformatString: {m['fmt']}")
        out.append(f"\t\tdisplayFolder: {m['folder']}")
        out.append(f"\t\tlineageTag: {tag('m', m['name'])}")
        out.append("")
    calc = "dax" in t
    for c, typ, src in t["cols"]:
        hidden = c.endswith("_id") or c in mb.HIDDEN
        summ = "none" if (name.startswith("dim_") or c.endswith("_id") or typ not in ("int64", "double")
                          or name == "_Measures") else "sum"
        out.append(f"\tcolumn {q(c)}")
        out.append(f"\t\tdataType: {typ}")
        if calc:
            out.append("\t\tisNameInferred")
        if hidden:
            out.append("\t\tisHidden")
        if name == "dim_date" and c == "Date":
            out.append("\t\tisKey")
        if typ == "dateTime":
            out.append("\t\tformatString: yyyy-mm-dd")
        out.append(f"\t\tlineageTag: {tag('c', name, c)}")
        out.append(f"\t\tsummarizeBy: {summ}")
        out.append(f"\t\tsourceColumn: {src}")
        if c in sort_by:
            out.append(f"\t\tsortByColumn: {q(sort_by[c])}")
        out.append("")
        out.append("\t\tannotation SummarizationSetBy = Automatic")
        out.append("")
    if calc:
        out += [f"\tpartition {q(name)} = calculated", "\t\tmode: import", "\t\tsource =", indent(t["dax"], 4), ""]
    else:
        out += [f"\tpartition {q(name)} = m", "\t\tmode: import", "\t\tsource =", indent(t["m"], 4), ""]
    out.append("\tannotation PBI_ResultType = Table")
    out.append("")
    return "\n".join(out)


def expressions_tmdl(E: dict) -> str:
    out = []
    for name, e in E.items():
        if "param" in e:
            out.append(f'expression {name} = "{e["param"]}" meta [IsParameterQuery=true, Type="Text", '
                       f'IsParameterQueryRequired=true]')
            out.append(f"\tlineageTag: {tag('e', name)}")
            out.append("")
            out.append("\tannotation PBI_ResultType = Text")
        else:
            out.append(f"expression {name} =")
            out.append(indent(e["m"], 2))
            out.append(f"\tlineageTag: {tag('e', name)}")
            out.append("")
            out.append("\tannotation PBI_ResultType = Table")
        out.append("")
    return "\n".join(out)


def relationships_tmdl() -> str:
    out = []
    for ft, fc, tt, tc, active in mb.RELATIONSHIPS:
        out.append(f"relationship {tag('r', ft, fc, tt, tc)}")
        if not active:
            out.append("\tisActive: false")
        out.append(f"\tfromColumn: {q(ft)}.{q(fc)}")
        out.append(f"\ttoColumn: {q(tt)}.{q(tc)}")
        out.append("")
    return "\n".join(out)


def write_model():
    T, E = build_tables()
    measures = mb.all_measures()
    if MODEL.exists():
        shutil.rmtree(MODEL)
    d = MODEL / "definition"
    (d / "tables").mkdir(parents=True)
    (MODEL / "definition.pbism").write_text(json.dumps({"version": "4.0", "settings": {}}, indent=2))
    (MODEL / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": "IPL Model"},
        "config": {"version": "2.0", "logicalId": tag("logical", "model")}}, indent=2))
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1567\n\n")
    order = ["DataFolder", "map_franchise", "map_venue", "pq_team_innings"] + list(T)
    (d / "model.tmdl").write_text(
        "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
        f"annotation PBI_QueryOrder = {json.dumps(order)}\n\n"
        "annotation __PBI_TimeIntelligenceEnabled = 0\n\n"
        + "".join(f"ref table {q(n)}\n" for n in T) + "\n")
    (d / "expressions.tmdl").write_text(expressions_tmdl(E))
    (d / "relationships.tmdl").write_text(relationships_tmdl())
    sort_by_all = {}
    for t, c, s in mb.SORT_BY:
        sort_by_all.setdefault(t, {})[c] = s
    for name, t in T.items():
        ms = measures if name == "_Measures" else []
        (d / "tables" / f"{name}.tmdl").write_text(table_tmdl(name, t, ms, sort_by_all.get(name, {})))
    return T, measures


def write_report():
    pages = mr.build()
    mr.write(pages, out=REPORT)
    (REPORT / "definition.pbir").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../IPL Model.SemanticModel"}}}, indent=2))
    (REPORT / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": "IPL Report"},
        "config": {"version": "2.0", "logicalId": tag("logical", "report")}}, indent=2))
    base = REPORT / "StaticResources" / "SharedResources" / "BaseThemes"
    base.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "powerbi" / "report" / "shared" / "Fluent2-CY26SU11.json", base / "Fluent2-CY26SU11.json")
    return pages


def main():
    T, measures = write_model()
    pages = write_report()
    (HERE / "IPL.pbip").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": "IPL Report.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2))
    print(f"model: {len(T)} tables, {len(measures)} measures, {len(mb.RELATIONSHIPS)} relationships")
    print(f"report: {len(pages)} pages -> {HERE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()


# ----------------------------------------------------------------------------- Fabric syntax check
CHECK_CELL = r'''# ==== TMDL syntax check: create the Desktop model in Fabric as "zz Desktop TMDL check" ====
# (It will not refresh there: its sources are local Excel files. Creation alone validates the TMDL and DAX.)
import base64, json, zlib
import sempy.fabric as fabric
WS = "b7709c16-4b54-4a2a-adb6-62a082925fca"
FILES = json.loads(zlib.decompress(base64.b64decode("""__PARTS__""")).decode("utf-8"))
parts = [{"path": k, "payload": base64.b64encode(v.encode("utf-8")).decode(), "payloadType": "InlineBase64"}
         for k, v in FILES.items()]
client = fabric.FabricRestClient()
existing = [m for m in client.get(f"/v1/workspaces/{WS}/semanticModels").json()["value"]
            if m["displayName"] == "zz Desktop TMDL check"]
if existing:
    r = client.post(f"/v1/workspaces/{WS}/semanticModels/{existing[0]['id']}/updateDefinition",
                    json={"definition": {"parts": parts}}, lro_wait=True)
else:
    r = client.post(f"/v1/workspaces/{WS}/semanticModels",
                    json={"displayName": "zz Desktop TMDL check", "definition": {"parts": parts}}, lro_wait=True)
print("status", r.status_code, r.text[:1500])
'''


def write_check_cell():
    import base64
    import zlib
    files = {}
    for f in MODEL.rglob("*"):
        if f.is_file() and f.name != ".platform":
            files[str(f.relative_to(MODEL))] = f.read_text()
    blob = base64.b64encode(zlib.compress(json.dumps(files).encode("utf-8"), 9)).decode()
    out = ROOT / "powerbi" / "fabric" / "tmdl_check.py"
    out.write_text(CHECK_CELL.replace("__PARTS__", blob))
    print(f"tmdl check cell: {len(files)} files, {len(blob):,} chars")


if __name__ == "__main__" and "--check" in sys.argv:
    write_check_cell()
