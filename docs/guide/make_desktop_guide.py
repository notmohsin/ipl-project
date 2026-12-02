"""Write the generated parts of the Power BI Desktop build guide (docs/guide/desktop/*.tex).

    .venv/bin/python docs/guide/make_desktop_guide.py      # then: make desktop-guide

Everything here is read from the same Python objects that build the .pbip and the web report:
  powerbi/desktop/make_pbip.py      tables, Power Query (M) steps, dim_date DAX
  powerbi/fabric/make_build_script.py  relationships, sort-by, hidden columns, measures + formats
  powerbi/report/make_report.py     every page and visual: type, position, fields, filters, formatting
so the guide cannot drift from the model it describes.
"""

from __future__ import annotations

import json
import re
import textwrap
import sys
from collections import OrderedDict
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "desktop"
for p in ("powerbi/desktop", "powerbi/fabric", "powerbi/report"):
    sys.path.insert(0, str(ROOT / p))
import make_build_script as mb      # noqa: E402
import make_pbip as mp              # noqa: E402
import make_report as mr            # noqa: E402

EXPORT = ROOT / "data" / "export"
PQ = ROOT / "data" / "export" / "web" / "parquet"

# ----------------------------------------------------------------------------- escaping
UNI = {"–": "--", "—": "---", "→": r"$\rightarrow$", "×": r"$\times$", "≥": r"$\geq$", "≤": r"$\leq$",
       "−": r"$-$", "·": r"\textperiodcentered{}", "±": r"$\pm$", "…": r"\ldots{}", "’": "'", "‘": "`",
       "“": "``", "”": "''", "é": r"\'e", "≈": r"$\approx$", "↔": r"$\leftrightarrow$"}


def esc(s) -> str:
    s = str(s)
    out = []
    for ch in s:
        if ch in "\\":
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
    """Code for lstlisting: only characters that the listings literate table knows."""
    return s.replace("\t", "    ")


def tt(s) -> str:
    return r"\code{" + esc(s) + "}"


# ----------------------------------------------------------------------------- data starter kit
PLAIN = ["dim_player", "dim_wicket_kind", "dim_batting_position", "fact_deliveries", "fact_team_innings",
         "fact_batting_innings", "fact_bowling_innings", "fact_appearances", "fact_fielding", "fact_reviews"]
MERGED = ["dim_team", "dim_venue", "dim_match"]
MAPS = ["map_franchise", "map_venue"]
SKIPPED = ["fact_overs", "fact_partnerships", "fact_wickets", "fact_match_officials", "fact_replacements"]
GRAIN = {
    "dim_player": "one row per player (registry ID, name)",
    "dim_wicket_kind": "one row per way of getting out (caught, bowled, ...)",
    "dim_batting_position": "batting positions 1--11 and their group (top order, ...)",
    "fact_deliveries": "one row per ball: the heart of the model",
    "fact_team_innings": "one row per team innings (totals, overs, result)",
    "fact_batting_innings": "one row per batter per innings",
    "fact_bowling_innings": "one row per bowler per innings",
    "fact_appearances": "one row per player per match (incl. impact subs)",
    "fact_fielding": "one row per fielding dismissal",
    "fact_reviews": "one row per DRS review",
    "dim_team": "the 19 raw team names (merged into 15 franchises)",
    "dim_venue": "the 41 raw ground names (merged into 36 grounds)",
    "dim_match": "one row per match: date, teams, toss, result, stage, flags",
    "map_franchise": "lookup: raw team name $\\rightarrow$ franchise, short code, status",
    "map_venue": "lookup: raw ground name $\\rightarrow$ ground, city, country",
}
EXTRA_GRAIN = {
    "pred_2027": "ten 2027 franchises: Elo rating, simulated playoff/final/title odds",
    "pred_2027_path": "the same odds as rows (stage, probability): feeds the funnel",
    "dim_opponent": "the ten franchises again, as ``team B'' (disconnected)",
    "elo_season": "season-end Elo rating per franchise and season",
    "model_scorecard": "six simple predictors and how often each picked the winner, 2022--26",
    "dim_score_band": "first-innings bands <140 ... 220+ with min/max (disconnected)",
    "match_factors": "winner vs loser on 11 factors, by era",
    "team_season": "one row per franchise-season: run-rate gap, win \\%, champion",
}


def sheet_info(path: Path):
    wb = openpyxl.load_workbook(path, read_only=True)
    res = []
    for ws in wb.worksheets:
        res.append((ws.title, ws.max_row - 1, ws.max_column))
    return res


def kit_tex() -> str:
    rows = []
    total = 0
    for n in MAPS + PLAIN + MERGED:
        f = EXPORT / f"{n}.xlsx"
        (sh, r, c), = sheet_info(f)
        total += f.stat().st_size
        role = "lookup (load off)" if n in MAPS else ("cleaned in PQ" if n in MERGED else "load as is")
        rows.append(f"{tt(n + '.xlsx')} & {tt(sh)} & {r:,} & {c} & {role} & {GRAIN[n]}\\\\")
    f = EXPORT / "model_extras.xlsx"
    total += f.stat().st_size
    rows.append(r"\midrule")
    for sh, r, c in sheet_info(f):
        rows.append(f"{tt('model_extras.xlsx') if sh == 'pred_2027' else ''} & {tt(sh)} & {r:,} & {c} & load as is & "
                    f"{EXTRA_GRAIN[sh]}\\\\")
    body = "\n".join(rows)
    return (r"\begin{longtable}{@{}p{3.3cm}p{2.8cm}rrp{2.0cm}p{4.3cm}@{}}" "\n"
            r"\toprule \textsf{\textbf{File}} & \textsf{\textbf{Sheet}} & \textsf{\textbf{Rows}} & "
            r"\textsf{\textbf{Cols}} & \textsf{\textbf{Role}} & \textsf{\textbf{What a row is}}\\ \midrule\endhead" "\n"
            + body + "\n" r"\bottomrule\end{longtable}" "\n"), total


# ----------------------------------------------------------------------------- tables & columns
TYPE_NAME = {"int64": "Whole number", "double": "Decimal number", "string": "Text", "boolean": "True/False",
             "dateTime": "Date"}


def columns_tex(T) -> str:
    sort_by = {(t, c): s for t, c, s in mb.SORT_BY}
    out = []
    for name, t in T.items():
        out.append(r"\paragraph{" + esc(name) + "}")
        if "dax" in t:
            out.append(" DAX calculated table.")
        items = []
        for c, typ, _ in t["cols"]:
            flags = []
            if c.endswith("_id") or c in mb.HIDDEN:
                flags.append("hidden")
            if (name, c) in sort_by:
                flags.append("sort by " + esc(sort_by[(name, c)]))
            items.append(r"\code{" + esc(c) + "}~{\\color{slate}\\footnotesize(" + TYPE_NAME[typ] +
                         ("; " + "; ".join(flags) if flags else "") + ")}")
        out.append(" " + ", ".join(items) + ".\n")
    return "\n".join(out)


def write_pq_files(T, E):
    """Plain-text copies of every query, numbered in build order: copy from these, never from the PDF."""
    d = ROOT / "powerbi" / "desktop" / "power_query"
    d.mkdir(exist_ok=True)
    for f in d.glob("*.pq"):
        f.unlink()
    order = MAPS + ["pq_team_innings"] + [n for n in T if "m" in T[n]]
    order = MAPS + [n for n in T if "m" in T[n] and n not in ("dim_season", "dim_phase", "_Measures")] + \
        ["dim_season", "dim_phase", "pq_team_innings"]
    for i, n in enumerate(order, 1):
        code = E[n]["m"] if n in E else T[n]["m"]
        (d / f"{i:02d}_{n}.pq").write_text(code + "\n", encoding="utf-8")
    dax = T["dim_date"]["dax"]
    (d / "dim_date.dax").write_text("dim_date =\n" + dax + "\n", encoding="utf-8")
    return order


def pq_tex(T, E) -> str:
    """Appendix: the M code of every query, as it appears in Advanced Editor."""
    out = []
    order = ["DataFolder"] + MAPS + ["pq_team_innings"] + [n for n in T if "m" in T[n]]
    for n in order:
        if n == "DataFolder":
            code = f'"{mp.DEFAULT_FOLDER}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'
        elif n in E:
            code = E[n]["m"]
        else:
            code = T[n]["m"]
        out.append(r"\subsection*{" + esc(n) + "}")
        out.append(r"\begin{lstlisting}[language=PQ]" "\n" + code_ascii(code) + "\n" r"\end{lstlisting}")
    return "\n".join(out)


def rels_tex() -> str:
    rows = []
    for i, (ft, fc, tt_, tc, active) in enumerate(mb.RELATIONSHIPS, 1):
        a = r"\textcolor{blue}{\textbf{Active}}" if active else r"\textcolor{slate}{inactive}"
        rows.append(f"{i} & {tt(ft)}[{tt(fc)}] & {tt(tt_)}[{tt(tc)}] & {a}\\\\")
    return (r"\begin{longtable}{@{}rp{6.6cm}p{5.4cm}l@{}}" "\n"
            r"\toprule \textsf{\textbf{\#}} & \textsf{\textbf{From (many side)}} & \textsf{\textbf{To (one side)}} & "
            r"\textsf{\textbf{State}}\\ \midrule\endhead" "\n" + "\n".join(rows) + "\n" r"\bottomrule\end{longtable}" "\n")


def sortby_tex() -> str:
    rows = [f"{tt(t)} & {tt(c)} & {tt(s)}\\\\" for t, c, s in mb.SORT_BY]
    return (r"\begin{tabular}{@{}lll@{}}\toprule \textsf{\textbf{Table}} & \textsf{\textbf{Column}} & "
            r"\textsf{\textbf{Sort by column}}\\ \midrule" "\n" + "\n".join(rows) + "\n" r"\bottomrule\end{tabular}" "\n")


# ----------------------------------------------------------------------------- measures
FMT_NAME = {"#,0": "Whole number, thousands separator (\\code{\\#,0})", "0.00": "Decimal, 2 places (\\code{0.00})",
            "0.0": "Decimal, 1 place (\\code{0.0})", "0.0%": "Percentage, 1 place (\\code{0.0\\%})",
            "0": "Whole number (\\code{0})", None: "Text (no format)",
            "+0.00;-0.00;0.00": "Custom \\code{+0.00;-0.00;0.00}", "+0.0;-0.0;0.0": "Custom \\code{+0.0;-0.0;0.0}"}


def measure_notes() -> dict:
    """The comment block directly above each MEASURE line (parse() throws comments away)."""
    notes = {}
    for f in ("measures.dax", "measures_optional.dax", "measures_story.dax"):
        buf = []
        for line in (ROOT / "powerbi" / f).read_text().splitlines():
            s = line.strip()
            if s.startswith("EVALUATE"):
                break
            if s.startswith("// ---") or s.startswith("// ===") or s.startswith("// Folder:"):
                buf = []
                continue
            if s.startswith("//"):
                buf.append(s[2:].strip())
                continue
            m = re.match(r"MEASURE\s+'_Measures'\[(.+?)\]", s)
            if m:
                notes[m.group(1)] = " ".join(buf)
                buf = []
                continue
            if not s:
                buf = []
    return notes


def measures_tex(measures) -> tuple[str, str]:
    notes = measure_notes()
    by_folder = OrderedDict()
    for m in measures:
        by_folder.setdefault(m["folder"], []).append(m)
    out = []
    plain = []
    i = 0
    for folder, ms in by_folder.items():
        out.append(r"\section*{Folder: " + esc(folder) + f" ({len(ms)} measures)" + "}")
        out.append(r"\addcontentsline{toc}{section}{Folder: " + esc(folder) + "}")
        for m in ms:
            i += 1
            note = notes.get(m["name"], "")
            note = re.sub(r"\s*Format:.*?\.(\s|$)", " ", note).strip()
            out.append(r"\measurehead{" + str(i) + "}{" + esc(m["name"]) + "}{" + FMT_NAME[m["fmt"]] + "}")
            if note:
                out.append(r"{\small\color{slate}" + esc(note) + "}\\par")
            lines = m["expr"].splitlines()
            if len(lines) == 1:
                body = f"{m['name']} = {lines[0].strip()}"
            else:
                rest = textwrap.dedent("\n".join(lines[1:]))
                body = f"{m['name']} =\n    {lines[0].strip()}\n" + textwrap.indent(rest, "    ")
                if not lines[0].strip():
                    body = f"{m['name']} =\n" + textwrap.indent(textwrap.dedent("\n".join(lines)), "    ").strip("\n")
            out.append(r"\begin{lstlisting}" "\n" + code_ascii(body) + "\n" r"\end{lstlisting}")
            plain.append(f"// {i}. Folder: {folder}. Format: {m['fmt'] or 'text'}\n{body}\n")
    # summary: measures grouped by format (for bulk-setting formats in Model view)
    by_fmt = OrderedDict()
    for m in measures:
        by_fmt.setdefault(m["fmt"], []).append(m["name"])
    rows = []
    for fmt, names in by_fmt.items():
        rows.append(r"\item[] \textbf{" + FMT_NAME[fmt] + "}" + f" ({len(names)}): " +
                    ", ".join(esc(n) for n in names))
    fmt_tex = r"\begin{itemize}[leftmargin=0pt]" + "\n" + "\n".join(rows) + "\n" r"\end{itemize}" "\n"
    folder_rows = [f"{esc(f)} & {len(ms)} & " + ", ".join(esc(m['name']) for m in ms) + r"\\" for f, ms in by_folder.items()]
    folder_tex = (r"\begin{longtable}{@{}lrp{12cm}@{}}\toprule \textsf{\textbf{Folder}} & \textsf{\textbf{n}} & "
                  r"\textsf{\textbf{Measures, in the order to create them}}\\ \midrule\endhead" "\n" +
                  "\n".join(folder_rows) + "\n" r"\bottomrule\end{longtable}" "\n")
    (ROOT / "powerbi" / "desktop" / "measures_one_by_one.txt").write_text(
        "// Every measure, ready for Table tools > New measure: copy from the name down to the blank line.\n\n"
        + "\n".join(plain), encoding="utf-8")
    return "\n".join(out), fmt_tex + "\n" + folder_tex


# ----------------------------------------------------------------------------- report pages
VTYPE = {"card": "Card", "textbox": "Text box", "clusteredColumnChart": "Clustered column chart",
         "clusteredBarChart": "Clustered bar chart", "lineChart": "Line chart", "scatterChart": "Scatter chart",
         "pivotTable": "Matrix", "tableEx": "Table", "treemap": "Treemap", "waterfallChart": "Waterfall chart",
         "funnel": "Funnel", "gauge": "Gauge", "decompositionTreeVisual": "Decomposition tree",
         "hundredPercentStackedColumnChart": "100\\% stacked column chart", "slicer": "Slicer",
         "actionButton": "Button", "pageNavigator": "Page navigator"}
SHORT = {"card": "Card", "textbox": "Text", "clusteredColumnChart": "Column", "clusteredBarChart": "Bar",
         "lineChart": "Line", "scatterChart": "Scatter", "pivotTable": "Matrix", "tableEx": "Table",
         "treemap": "Treemap", "waterfallChart": "Waterfall", "funnel": "Funnel", "gauge": "Gauge",
         "decompositionTreeVisual": "Decomp. tree", "hundredPercentStackedColumnChart": "100\\% column",
         "slicer": "Slicer", "actionButton": "Button", "pageNavigator": "Navigator"}


def well_name(vtype, role):
    if vtype == "scatterChart":
        return {"Category": "Values", "X": "X Axis", "Y": "Y Axis", "Size": "Size", "Series": "Legend"}[role]
    if vtype == "clusteredBarChart":
        return {"Category": "Y-axis", "Y": "X-axis", "Series": "Legend"}[role]
    if vtype in ("clusteredColumnChart", "lineChart", "hundredPercentStackedColumnChart"):
        return {"Category": "X-axis", "Y": "Y-axis", "Series": "Legend", "Y2": "Secondary y-axis"}[role]
    if vtype == "pivotTable":
        return role
    if vtype == "treemap":
        return {"Group": "Category", "Values": "Values"}[role]
    if vtype == "waterfallChart":
        return {"Category": "Category", "Breakdown": "Breakdown", "Y": "Y-axis"}[role]
    if vtype == "funnel":
        return {"Category": "Category", "Y": "Values"}[role]
    if vtype == "gauge":
        return {"Y": "Value"}[role]
    if vtype == "decompositionTreeVisual":
        return {"Analyze": "Analyze", "ExplainBy": "Explain by"}[role]
    if vtype == "card":
        return "Data"
    if vtype == "slicer":
        return "Field"
    if vtype == "tableEx":
        return "Columns"
    return role


def fname(field) -> str:
    if "Column" in field:
        c = field["Column"]
        return r"\code{" + esc(c["Expression"]["SourceRef"].get("Entity", "")) + "[" + esc(c["Property"]) + "]}"
    return r"\code{[" + esc(field["Measure"]["Property"]) + "]}"


def litval(v: str) -> str:
    if v.endswith("L"):
        return v[:-1]
    if v.endswith("D"):
        x = float(v[:-1])
        return f"{x:g}"
    if v.startswith("'"):
        return v[1:-1]
    return v


def lit_of(e):
    """A PBIR literal/measure expression -> text."""
    if isinstance(e, dict) and "expr" in e:
        e = e["expr"]
    if "Literal" in e:
        return litval(e["Literal"]["Value"])
    if "Measure" in e:
        return "fx [" + e["Measure"]["Property"] + "]"
    return "?"


OPS = {0: "=", 1: ">", 2: r"$\geq$", 3: "<", 4: r"$\leq$"}


def filter_text(f) -> str:
    fld = fname(f["field"])
    if f["type"] == "TopN":
        q = f["filter"]["From"][0]["Expression"]["Subquery"]["Query"]
        by = q["OrderBy"][0]["Expression"]["Measure"]["Property"]
        return (f"drag {fld} in; Filter type \\emph{{Top N}}; Show items \\emph{{Top}} {q['Top']}; drag "
                f"\\code{{[{esc(by)}]}} into \\emph{{By value}}; Apply filter")
    cond = f["filter"]["Where"][0]["Condition"]
    if "Comparison" in cond:
        c = cond["Comparison"]
        words = {0: "is", 1: "is greater than", 2: "is greater than or equal to", 3: "is less than",
                 4: "is less than or equal to"}[c["ComparisonKind"]]
        return (f"drag {fld} in; Filter type \\emph{{Advanced filtering}}; Show items when the value "
                f"\\emph{{{words}}} \\textbf{{{esc(litval(c['Right']['Literal']['Value']))}}}; Apply filter")
    if "In" in cond:
        vals = [litval(v[0]["Literal"]["Value"]) for v in cond["In"]["Values"]]
        vals = ["True" if v == "true" else v for v in vals]
        return f"drag {fld} in; Filter type \\emph{{Basic filtering}}; tick only " + ", ".join(
            "\\textbf{" + esc(v) + "}" for v in vals)
    return fld


def text_of_textbox(v) -> list[str]:
    paras = v["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
    return ["".join(r["value"] for r in p["textRuns"]) for p in paras]


def describe_objects(v) -> list[str]:
    """Formatting worth reproducing, in Format-pane words."""
    vis = v["visual"]
    vt = vis["visualType"]
    obj = vis.get("objects", {})
    vco = vis.get("visualContainerObjects", {})
    out = []
    for item in obj.get("values", []):
        bc = item.get("properties", {}).get("backColor")
        if bc:
            fr = bc["solid"]["color"]["expr"]["FillRule"]
            meas = fr["Input"]["Measure"]["Property"]
            rule = fr["FillRule"]
            r = rule.get("linearGradient3") or rule.get("linearGradient2")
            lo, hi = litval(r["min"]["color"]["Literal"]["Value"]), litval(r["max"]["color"]["Literal"]["Value"])
            s = (f"Heatmap colours: in the Build pane right-click \\code{{[{esc(meas)}]}} in the Values well "
                 f"$\\rightarrow$ Conditional formatting $\\rightarrow$ Background color. Format style \\emph{{Gradient}}. "
                 f"Minimum: \\emph{{Lowest value}}, colour {esc(lo)}")
            if "mid" in r:
                mid = litval(r["mid"]["color"]["Literal"]["Value"])
                if "value" in r["mid"]:
                    at = f"\\emph{{Custom}}, value {litval(r['mid']['value']['Literal']['Value'])}"
                else:
                    at = "\\emph{Middle value}"
                s += f". Tick \\emph{{Add a middle color}}; Center: {at}, colour {esc(mid)}"
            out.append(s + f". Maximum: \\emph{{Highest value}}, colour {esc(hi)}. OK")
    for k, lst in obj.items():
        if k.endswith("AxisReferenceLine"):
            p = lst[0]["properties"]
            ax = k.replace("AxisReferenceLine", "")
            axis = {"x": "X-axis", "y": "Y-axis"}.get(ax) or ("X-axis (value axis)" if vt == "clusteredBarChart"
                                                              else "Y-axis")
            val = lit_of(p["value"])
            if val.startswith("fx ["):
                vtxt = (f"Value: click \\emph{{fx}} and pick \\code{{{esc(val[3:])}}} (no fx button? see recipe "
                        f"``Lines that follow a measure'' in Section 6.5)")
            else:
                vtxt = f"Value \\textbf{{{esc(val)}}}"
            out.append(f"Reference line: Analytics pane (magnifier icon at the top of Visualizations) $\\rightarrow$ "
                       f"\\emph{{{axis} constant line}} $\\rightarrow$ + Add. {vtxt}. Double-click its name, type "
                       f"``{esc(lit_of(p['displayName']))}''. Color {esc(lit_of(p['lineColor']['solid']['color']))}, "
                       f"Line style \\emph{{Dashed}}, Data label \\emph{{On}}")
    for item in obj.get("dataPoint", []):
        p = item.get("properties", {})
        sel = item.get("selector", {})
        fill = p.get("fill")
        if not fill:
            continue
        ce = fill["solid"]["color"]
        if "expr" in ce and "Measure" in ce["expr"]:
            card = {"clusteredBarChart": "Bars", "scatterChart": "Markers", "funnel": "Colors"}.get(vt, "Columns")
            out.append(f"Colour from a measure: Format visual $\\rightarrow$ Visual $\\rightarrow$ {card} $\\rightarrow$ "
                       f"Color: click \\emph{{fx}} $\\rightarrow$ Format style \\emph{{Field value}} $\\rightarrow$ What "
                       f"field should we base this on: \\code{{[{esc(ce['expr']['Measure']['Property'])}]}} $\\rightarrow$ OK")
            continue
        colr = lit_of(ce)
        if "data" in sel and "scopeId" in sel["data"][0]:
            cmp_ = sel["data"][0]["scopeId"]["Comparison"]
            val = litval(cmp_["Right"]["Literal"]["Value"])
            out.append(f"COLOURBY:{esc(val)} = {esc(colr)}")
        elif "metadata" in sel:
            out.append(f"Colour: Format visual $\\rightarrow$ Visual $\\rightarrow$ Columns/Lines $\\rightarrow$ Series "
                       f"\\code{{[{esc(sel['metadata'].split('.', 1)[1])}]}} $\\rightarrow$ Color {esc(colr)}")
        else:
            card = {"clusteredBarChart": "Bars", "funnel": "Colors"}.get(vt, "Columns")
            out.append(f"Colour: Format visual $\\rightarrow$ Visual $\\rightarrow$ {card} $\\rightarrow$ Color {esc(colr)}")
    # collapse per-series colours
    series = [s[len("COLOURBY:"):] for s in out if s.startswith("COLOURBY:")]
    out = [s for s in out if not s.startswith("COLOURBY:")]
    if series:
        if len(series) > 6:
            base = {}
            for s in series:
                k, c = s.rsplit(" = ", 1)
                base.setdefault(c, []).append(k)
            parts = []
            for c, ks in base.items():
                parts.append(f"{c} for " + (", ".join(ks) if len(ks) <= 3 else f"the other {len(ks)}"))
            out.append("Colours: Format visual $\\rightarrow$ Visual $\\rightarrow$ Colors, turn \\emph{Show all} on, then: "
                       + "; ".join(parts))
        else:
            card = "Bars" if vt == "clusteredBarChart" else "Columns"
            out.append(f"Colours: Format visual $\\rightarrow$ Visual $\\rightarrow$ {card} $\\rightarrow$ Color, turn "
                       f"\\emph{{Show all}} on, then: " + "; ".join(series))
    for item in obj.get("lineStyles", []):
        p = item["properties"]
        sel = item.get("selector", {}).get("metadata")
        bits = []
        if "lineStyle" in p:
            bits.append(lit_of(p["lineStyle"]))
        if "strokeWidth" in p:
            bits.append("width " + lit_of(p["strokeWidth"]))
        if "showMarker" in p:
            bits.append("markers " + ("on" if lit_of(p["showMarker"]) == "true" else "off"))
        who = f" for [{esc(sel.split('.', 1)[1])}]" if sel else ""
        out.append("Format visual $\\rightarrow$ Visual $\\rightarrow$ Lines" + (" (Series: " + who[5:] + ")" if who else "")
                   + ": " + ", ".join(bits) + (" (markers are under Visual $\\rightarrow$ Markers)" if "showMarker" in p else ""))
    for item in obj.get("valueAxis", []):
        p = item["properties"]
        if "start" in p:
            out.append(f"Format visual $\\rightarrow$ Visual $\\rightarrow$ Y-axis $\\rightarrow$ Range: Minimum "
                       f"{lit_of(p['start'])}, Maximum {lit_of(p['end'])}")
    for item in obj.get("categoryAxis", []):
        if "axisType" in item["properties"]:
            out.append("Format visual $\\rightarrow$ Visual $\\rightarrow$ X-axis $\\rightarrow$ Type: \\emph{Categorical} "
                       "(one bar per season, no scroll bar)")
    for item in obj.get("legend", []):
        p = item["properties"]
        if lit_of(p.get("show", {"expr": {"Literal": {"Value": "true"}}})) == "false":
            out.append("Format visual $\\rightarrow$ Visual $\\rightarrow$ Legend: Off")
        elif "position" in p:
            out.append("Format visual $\\rightarrow$ Visual $\\rightarrow$ Legend $\\rightarrow$ Options $\\rightarrow$ "
                       "Position: \\emph{Top}")
    for item in obj.get("labels", []):
        if vt in ("card", "textbox"):
            continue
        if lit_of(item["properties"].get("show", {"expr": {"Literal": {"Value": "false"}}})) == "true":
            out.append("Format visual $\\rightarrow$ Visual $\\rightarrow$ Data labels: On")
    for item in obj.get("sentimentColors", []):
        p = item["properties"]
        out.append("Format visual $\\rightarrow$ Visual $\\rightarrow$ " + esc(f"Sentiment colors: Increase {lit_of(p['increaseFill']['solid']['color'])}, decrease "
                       f"{lit_of(p['decreaseFill']['solid']['color'])}, Total {lit_of(p['totalFill']['solid']['color'])}"))
    if vt == "gauge":
        p = obj["axis"][0]["properties"]
        out.append(f"Format visual $\\rightarrow$ Visual $\\rightarrow$ Gauge axis: Min {lit_of(p['min'])}, Max {lit_of(p['max'])}, Target {lit_of(p['target'])}")
    if vt == "scatterChart":
        cl = obj.get("categoryLabels", [])
        if cl and lit_of(cl[-1]["properties"]["show"]) == "false" or any(
                "categoryLabels" in d and lit_of(d["categoryLabels"][0]["properties"]["show"]) == "false"
                for d in [obj]):
            pass
    if vt == "card":
        p = obj["labels"][0]["properties"]
        out.append(f"Format visual $\\rightarrow$ Visual $\\rightarrow$ Callout values $\\rightarrow$ Values: font size "
                   f"{lit_of(p['fontSize'])}, colour {esc(lit_of(p['color']['solid']['color']))}")
    if vt == "slicer":
        mode = lit_of(obj["data"][0]["properties"]["mode"])
        out.append(f"Format visual $\\rightarrow$ Visual $\\rightarrow$ Slicer settings $\\rightarrow$ Options $\\rightarrow$ "
                   f"Style: \\emph{{{mode}}}")
        out.append(f"Format visual $\\rightarrow$ Visual $\\rightarrow$ Slicer header $\\rightarrow$ Title text: "
                   f"``{esc(lit_of(obj['header'][0]['properties']['text']))}''")
        if "selection" in obj:
            single = lit_of(obj["selection"][0]["properties"]["singleSelect"]) == "true"
            out.append("Slicer settings $\\rightarrow$ Selection $\\rightarrow$ Single select: On" if single else
                       "Slicer settings $\\rightarrow$ Selection $\\rightarrow$ Show ``Select all'' option: On")
        if "general" in obj:
            w = obj["general"][0]["properties"]["filter"]["filter"]["Where"][0]["Condition"]["In"]["Values"][0][0]
            out.append(f"Click ``{esc(litval(w['Literal']['Value']))}'' in the slicer before you save, so the page opens with it")
        if "syncGroup" in vis:
            out.append("Sync: View $\\rightarrow$ Sync slicers, tick \\emph{Sync} and \\emph{Visible} for every page "
                       "that has this slicer")
        else:
            out.append("Not synced (leave every box in View $\\rightarrow$ Sync slicers unticked for it)")
    t = vco.get("title")
    if t and vt not in ("textbox",):
        p = t[0]["properties"]
        if lit_of(p.get("show", {"expr": {"Literal": {"Value": "true"}}})) != "false" and "text" in p:
            tx = p["text"]
            if "expr" in tx and "Measure" in tx["expr"]:
                out.insert(0, f"Dynamic title: Format visual $\\rightarrow$ General $\\rightarrow$ Title $\\rightarrow$ next "
                              f"to Text click \\emph{{fx}} $\\rightarrow$ Format style \\emph{{Field value}} $\\rightarrow$ "
                              f"\\code{{[{esc(tx['expr']['Measure']['Property'])}]}} $\\rightarrow$ OK")
    if "visualTooltip" in vco:
        out.append("Tooltip page: Format visual $\\rightarrow$ General $\\rightarrow$ Tooltips $\\rightarrow$ Page: "
                   "\\emph{Season tooltip} (if a Type box shows, pick \\emph{Report page} first)")
    if v.get("isHidden"):
        out.append("Hide it: View $\\rightarrow$ Selection, click the eye icon next to this text box. The Help "
                   "button shows it again")
    if vt == "actionButton":
        vl = vco["visualLink"][0]["properties"]
        typ = lit_of(vl["type"])
        if typ == "Bookmark":
            bm = {"bm_help_on": "Help on", "bm_help_off": "Help off"}.get(lit_of(vl["bookmark"]), lit_of(vl["bookmark"]))
            out.append(f"Format button $\\rightarrow$ Action: On $\\rightarrow$ Type \\emph{{Bookmark}} $\\rightarrow$ "
                       f"Bookmark ``{esc(bm)}'' (make the bookmarks first, see the box below this page's list)")
        else:
            out.append(f"Format button $\\rightarrow$ Action: On $\\rightarrow$ Type \\emph{{{typ}}}")
    return out


def visual_title(v) -> str | None:
    t = v["visual"].get("visualContainerObjects", {}).get("title")
    if not t:
        return None
    p = t[0]["properties"]
    if "text" not in p:
        return None
    tx = p["text"]
    if "expr" in tx and "Measure" in tx["expr"]:
        return "(dynamic, from [" + tx["expr"]["Measure"]["Property"] + "])"
    return litval(tx["expr"]["Literal"]["Value"])


def capture_pages():
    orig_frame = mr.Page.frame

    def frame(self, title, subtitle, so_what, franchise, season=True):
        self.meta = {"title": title, "subtitle": subtitle, "so_what": so_what, "franchise": franchise,
                     "season": season}
        orig_frame(self, title, subtitle, so_what, franchise, season)
        self.frame_n = len(self.visuals)

    mr.Page.frame = frame
    try:
        pages = mr.build()
    finally:
        mr.Page.frame = orig_frame
    return pages


def wireframe(p, content) -> str:
    """TikZ sketch of the page at 1280x720, content visuals numbered."""
    s = 14.0 / 1280      # cm per px
    W, H = p.size
    L = [r"\begin{center}\begin{tikzpicture}[x=" + f"{s:.5f}" + "cm,y=-" + f"{s:.5f}" + "cm,font=\\sffamily\\scriptsize]"]
    L.append(f"\\fill[bgblue] (0,0) rectangle ({W},{H}); \\draw[mist] (0,0) rectangle ({W},{H});")
    if getattr(p, "frame_n", 0):
        L.append(r"\fill[navy] (0,0) rectangle (192,720);")
        L.append(r"\node[anchor=north west,text=cskyellow,font=\sffamily\bfseries\small] at (8,6) {IPL};")
        L.append(r"\fill[navy!70] (10,74) rectangle (182,404); \node[text=white,align=center] at (96,240) {page\\navigator};")
        if p.meta.get("season"):
            L.append(r"\draw[white,fill=white] (10,414) rectangle (182,500); \node at (96,457) {Season slicer};")
        if p.meta.get("franchise"):
            L.append(r"\draw[white,fill=white] (10,508) rectangle (182,572); \node at (96,540) {Franchise slicer};")
        if p.meta.get("so_what"):
            L.append(r"\fill[cskyellow] (10,582) rectangle (182,712); \node[text=navy] at (96,647) {So what?};")
        L.append(r"\node[anchor=north west,text=navy,font=\sffamily\bfseries\footnotesize] at (204,8) {Title (the finding)};")
        L.append(r"\fill[cskyellow] (212,48) rectangle (276,54);")
        L.append(r"\node[anchor=north west,text=slate] at (204,56) {Subtitle};")
    for i, v in content:
        pos = v["position"]
        x, y, w, h = pos["x"], pos["y"], pos["width"], pos["height"]
        vt = v["visual"]["visualType"]
        fill = "white" if vt != "textbox" else "white!60!bgblue"
        dash = ",dashed" if v.get("isHidden") else ""
        L.append(f"\\draw[steel,fill={fill}{dash},rounded corners=1.5pt] ({x},{y}) rectangle ({x + w},{y + h});")
        lab = f"\\textbf{{{i}}}" + (f"\\,{SHORT.get(vt, vt)}" if w >= 120 and h >= 30 else "")
        L.append(f"\\node[text=navy] at ({x + w / 2},{y + h / 2}) {{{lab}}};")
    L.append(r"\end{tikzpicture}\end{center}")
    return "\n".join(L)


def pages_tex(pages) -> str:
    out = []
    for p in pages:
        meta = getattr(p, "meta", None)
        start = getattr(p, "frame_n", 0)
        content = list(enumerate(p.visuals[start:], 1))
        names = {v["name"]: i for i, v in content}
        hidden = " (hidden)" if p.hidden else ""
        out.append(r"\clearpage")
        out.append(r"\section{Page ``" + esc(p.display) + "''" + hidden + "}")
        out.append(r"\label{page:" + p.name + "}")
        info = [r"\item[] \textbf{Page name (tab):} " + tt(p.display)
                + f"\\quad \\textbf{{Canvas:}} {p.size[0]} $\\times$ {p.size[1]}"]
        if meta:
            info.append(r"\item[] \textbf{Title text box:} " + esc(meta["title"]))
            if meta["subtitle"]:
                info.append(r"\item[] \textbf{Subtitle text box:} " + esc(meta["subtitle"]))
            if meta["so_what"]:
                info.append(r"\item[] \textbf{So what? card:} " + esc(meta["so_what"]))
            rail = ["page navigator"]
            if meta.get("season"):
                rail.append("Season slicer")
            if meta.get("franchise"):
                rail.append("Franchise slicer")
            if meta["so_what"]:
                rail.append("So what? card")
            info.append(r"\item[] \textbf{Left rail:} " + ", ".join(rail) +
                        ("" if meta.get("season") else r" \emph{(delete the Season slicer on this page)}"))
        binding = getattr(p, "binding", None)
        if binding and binding["type"] == "Drillthrough":
            fexpr = p.filters[0]["field"]
            info.append(r"\item[] \textbf{Make it a drill-through page:} click empty canvas; in the Build pane of "
                        r"Visualizations scroll to \emph{Drill through} and drag " + fname(fexpr) + r" into \emph{Add "
                        r"drill-through fields here}; turn \emph{Keep all filters} On. Power BI adds a Back button "
                        r"by itself: move it to the position of visual 1 below, or delete it and add visual 1.")
            info.append(r"\item[] \textbf{Hide the page:} right-click its tab $\rightarrow$ \emph{Hide page}.")
        if binding and binding["type"] == "Tooltip":
            info.append(r"\item[] \textbf{Make it a tooltip page:} click empty canvas; Format pane $\rightarrow$ "
                        r"\emph{Canvas settings} $\rightarrow$ Type \emph{Tooltip} (320 $\times$ 240); \emph{Page "
                        r"information} $\rightarrow$ turn \emph{Tooltip} On (older Desktop: \emph{Allow use as "
                        r"tooltip}); \menu{View > Page view > Actual size} while you build it. No left rail on this page.")
            info.append(r"\item[] \textbf{Hide the page:} right-click its tab $\rightarrow$ \emph{Hide page}.")
        out.append(r"\begin{itemize}[leftmargin=0pt]" + "\n".join(info) + r"\end{itemize}")
        out.append(wireframe(p, content))
        if not content:
            continue
        out.append(r"\begin{visualsteps}")
        for i, v in content:
            vis = v["visual"]
            vt = vis["visualType"]
            pos = v["position"]
            head = (f"\\vstep{{{i}}}{{{VTYPE.get(vt, vt)}}}{{{pos['x']:g}, {pos['y']:g}, {pos['width']:g}, "
                    f"{pos['height']:g}}}")
            lines = [head]
            title = visual_title(v)
            if title and vt not in ("textbox",):
                if title.startswith("(dynamic"):
                    lines.append(r"\vrow{Title}{set by a measure, see the first Format step}")
                else:
                    lines.append(r"\vrow{Title}{Format visual $\rightarrow$ General $\rightarrow$ Title $\rightarrow$ Text: ``"
                                 + esc(title) + "''}")
            if vt == "textbox":
                paras = [t for t in text_of_textbox(v) if t.strip()]
                if paras:
                    lines.append(r"\vrow{Text}{" + r" \textbar{} ".join(esc(t) for t in paras) + "}")
            q = vis.get("query", {}).get("queryState", {})
            for role, rr in q.items():
                fields = []
                for pr in rr["projections"]:
                    s = fname(pr["field"])
                    if pr.get("displayName"):
                        s += f" (then double-click it in the well and type ``{esc(pr['displayName'])}'')"
                    fields.append(s)
                lines.append(r"\vrow{" + well_name(vt, role) + "}{" + "; ".join(fields) + "}")
            sd = vis.get("query", {}).get("sortDefinition")
            if sd:
                s0 = sd["sort"][0]
                lines.append(r"\vrow{Sort}{Click \emph{More options} (\ldots) at the visual's top right $\rightarrow$ "
                             r"Sort axis $\rightarrow$ " + fname(s0["field"]) + r"; then again $\rightarrow$ Sort axis "
                             r"$\rightarrow$ \emph{Sort " + s0["direction"].lower() + "}}")
            fl = v.get("filterConfig", {}).get("filters", [])
            if fl:
                for k, f_ in enumerate(fl):
                    lines.append(r"\vrow{" + ("Visual filters" if k == 0 else "") + "}{$\\triangleright$ Filters pane "
                                 r"$\rightarrow$ \emph{Filters on this visual}: " + filter_text(f_) + "}")
            fmt = describe_objects(v)
            if fmt:
                for k, f_ in enumerate(fmt):
                    lines.append(r"\vrow{" + ("Format" if k == 0 else "") + "}{$\\triangleright$ " + f_ + "}")
            out.append("\n".join(lines))
        out.append(r"\end{visualsteps}")
        inter = getattr(p, "interactions", [])
        if inter:
            pairs = OrderedDict()
            for it in inter:
                pairs.setdefault(names[it["source"]], []).append(names[it["target"]])
            txt = "; ".join(f"visual {s} $\\rightarrow$ None on visuals " + ", ".join(map(str, t)) for s, t in pairs.items())
            out.append(r"\begin{keyidea}[Edit interactions]Select the visual, Format $\rightarrow$ Edit interactions, "
                       r"then click the \emph{None} icon on each target: " + txt + r".\end{keyidea}")
        bms = getattr(p, "bookmarks", [])
        if bms:
            hid = names[bms[0][2]]
            out.append(r"\begin{keyidea}[Bookmarks]Make two bookmarks (View $\rightarrow$ Bookmarks $\rightarrow$ Add) "
                       f"with visual {hid} selected and only \\emph{{Selected visuals}} + \\emph{{Display}} ticked: "
                       f"``{esc(bms[0][1])}'' with visual {hid} shown, ``{esc(bms[1][1])}'' with it hidden "
                       r"(eye icon in the Selection pane). Point the two buttons at them.\end{keyidea}")
    return "\n".join(out)


def rows_tex(T) -> str:
    """Checkpoint after Close & Apply: rows per table (Table view shows the count bottom-left)."""
    xl = {}
    for n in MAPS + PLAIN + MERGED:
        (_, r, _), = sheet_info(EXPORT / f"{n}.xlsx")
        xl[n] = r
    for sh, r, _ in sheet_info(EXPORT / "model_extras.xlsx"):
        xl[sh] = r
    m = pd.read_parquet(PQ / "dim_match.parquet")
    special = {"dim_season": (m.season_label.nunique(), "Group By on dim\\_match"),
               "dim_phase": (20, "typed in"),
               "dim_date": ((pd.Timestamp("2026-12-31") - pd.Timestamp("2008-01-01")).days + 1, "DAX, 2008--2026"),
               "_Measures": (1, "one dummy row"),
               "dim_team": (xl["dim_team"], "15 franchises"),
               "dim_venue": (xl["dim_venue"], "36 grounds")}
    rows = []
    for n in T:
        r, note = special.get(n, (xl.get(n), ""))
        rows.append(f"{tt(n)} & {r:,} & {note}\\\\")
    half = (len(rows) + 1) // 2
    a, b = rows[:half], rows[half:] + [" & & \\\\"] * (half - len(rows[half:]))
    body = "\n".join(x.rstrip("\\") + " & " + y for x, y in zip(a, b))
    return ("\\begin{tabular}{@{}lrl@{\\hspace{1.2em}}lrl@{}}\\toprule \\textsf{\\textbf{Table}} & \\textsf{\\textbf{Rows}} & & "
            "\\textsf{\\textbf{Table}} & \\textsf{\\textbf{Rows}} & \\\\ \\midrule\n" + body + "\n\\bottomrule\\end{tabular}\n")


# ----------------------------------------------------------------------------- numbers
def numbers(T, E, measures, pages, kit_bytes):
    d = pd.read_parquet(PQ / "fact_deliveries.parquet")
    pti = d.groupby(["match_id", "innings_no", "batting_team_id", "is_super_over"]).ngroups
    vis = [p for p in pages if not p.hidden]
    folders = list(OrderedDict.fromkeys(m["folder"] for m in measures))
    nvis = sum(len(p.visuals) - getattr(p, "frame_n", 0) for p in pages)
    return {
        "ntables": len(T), "nloaded": len([t for t in T if "m" in T[t]]), "nrels": len(mb.RELATIONSHIPS),
        "nactive": sum(1 for r in mb.RELATIONSHIPS if r[4]), "ninactive": sum(1 for r in mb.RELATIONSHIPS if not r[4]),
        "nmeasures": len(measures), "nfolders": len(folders), "folderlist": ", ".join(folders),
        "npages": len(pages), "nvisible": len(vis), "nhidden": len(pages) - len(vis), "nvisuals": nvis,
        "nsortby": len(mb.SORT_BY), "kitmb": f"{kit_bytes / 1e6:.0f}", "ptirows": f"{pti:,}",
        "nextras": len(mb.EXTRA_TABLES), "nqueries": len(E),
    }


def main():
    OUT.mkdir(exist_ok=True)
    T, E = mp.build_tables()
    measures = mb.all_measures()
    pages = capture_pages()

    kit, kit_bytes = kit_tex()
    (OUT / "kit.tex").write_text(kit)
    (OUT / "columns.tex").write_text(columns_tex(T))
    (OUT / "pq.tex").write_text(pq_tex(T, E))
    order = write_pq_files(T, E)
    (OUT / "pqorder.tex").write_text(", ".join(f"\\code{{{i:02d}\\_{esc(n)}.pq}}" for i, n in enumerate(order, 1)))
    (OUT / "rels.tex").write_text(rels_tex())
    (OUT / "sortby.tex").write_text(sortby_tex())
    mtex, msummary = measures_tex(measures)
    (OUT / "measures.tex").write_text(mtex)
    (OUT / "measure_summary.tex").write_text(msummary)
    (OUT / "pages.tex").write_text(pages_tex(pages))
    (OUT / "theme.tex").write_text(r"\begin{lstlisting}[language=json]" "\n" +
                                   (ROOT / "powerbi" / "ipl_theme.json").read_text() + "\n" r"\end{lstlisting}" "\n")
    (OUT / "rows.tex").write_text(rows_tex(T))
    hidden = sorted(mb.HIDDEN - {"measure_home"})
    (OUT / "hidden.tex").write_text(", ".join(tt(h) for h in hidden))
    n = numbers(T, E, measures, pages, kit_bytes)
    (OUT / "numbers.tex").write_text("\n".join(f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in n.items()) + "\n")

    # TMDL view shortcut: the _Measures table with every measure, format and folder
    tm = (ROOT / "powerbi" / "desktop" / "IPL Model.SemanticModel" / "definition" / "tables" / "_Measures.tmdl")
    script = "createOrReplace\n\n" + "\n".join(("\t" + ln) if ln.strip() else "" for ln in tm.read_text().splitlines())
    (ROOT / "powerbi" / "desktop" / "measures_tmdl_view_script.tmdl").write_text(script + "\n")

    # non-ASCII left in code listings breaks pdflatex: report what the literate table must cover
    bad = set()
    for f in OUT.glob("*.tex"):
        for blk in re.findall(r"\\begin\{lstlisting\}.*?\\end\{lstlisting\}", f.read_text(), re.S):
            bad |= {ch for ch in blk if ord(ch) > 127}
    print(json.dumps(n, indent=1))
    print("non-ASCII in listings:", "".join(sorted(bad)) or "none")


if __name__ == "__main__":
    main()
