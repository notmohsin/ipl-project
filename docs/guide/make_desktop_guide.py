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
for p in ("powerbi/desktop", "powerbi/fabric", "powerbi/report", "docs/guide"):
    sys.path.insert(0, str(ROOT / p))
import make_build_script as mb      # noqa: E402
import make_pbip as mp              # noqa: E402
import make_report as mr            # noqa: E402
import desktop_pages as dp          # noqa: E402  (chapters 6-7: rail, pages, every visual)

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


def build_order(T) -> list[str]:
    """The order queries are created in Chapter 3 (later ones refer to earlier ones by name)."""
    return MAPS + [n for n in T if "m" in T[n] and n not in ("dim_season", "dim_phase", "_Measures")] + \
        ["dim_season", "dim_phase", "pq_team_innings"]


def write_pq_files(T, E):
    """Plain-text copies of every query, numbered in build order: copy from these, never from the PDF."""
    d = ROOT / "powerbi" / "desktop" / "power_query"
    d.mkdir(exist_ok=True)
    for f in d.glob("*.pq"):
        f.unlink()
    order = build_order(T)
    for i, n in enumerate(order, 1):
        code = E[n]["m"] if n in E else T[n]["m"]
        (d / f"{i:02d}_{n}.pq").write_text(code + "\n", encoding="utf-8")
    dax = T["dim_date"]["dax"]
    (d / "dim_date.dax").write_text("dim_date =\n" + dax + "\n", encoding="utf-8")
    return order


def pq_tex(T, E) -> str:
    """Appendix: the M code of every query, as it appears in Advanced Editor."""
    out = []
    order = ["DataFolder"] + build_order(T) + ["_Measures"]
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


def hide_tex(T) -> str:
    """Model view: per table, the columns to hide and the number columns to set to Don't summarize (as make_pbip)."""
    rows = []
    for name, t in T.items():
        if name == "_Measures":
            continue
        hide = [c for c, _, _ in t["cols"] if c.endswith("_id") or c in mb.HIDDEN]
        summ = [c for c, typ, _ in t["cols"] if name.startswith("dim_") and typ in ("int64", "double")
                and not c.endswith("_id") and c not in mb.HIDDEN]
        if not hide and not summ:
            continue
        rows.append(f"{tt(name)} & " + (", ".join(tt(c) for c in hide) or "---") + " & " +
                    (", ".join(tt(c) for c in summ) or "---") + r"\\")
    return (r"\begin{longtable}{@{}p{3.3cm}p{7.2cm}p{4.6cm}@{}}" "\n"
            r"\toprule \textsf{\textbf{Table}} & \textsf{\textbf{Is hidden: On}} & "
            r"\textsf{\textbf{Summarize by: None}}\\ \midrule\endhead" "\n" + "\n".join(rows) +
            "\n" r"\bottomrule\end{longtable}" "\n")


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
    per_file = {f: len(re.findall(r"^\s*MEASURE ", (ROOT / "powerbi" / f).read_text(), re.M))
                for f in ("measures.dax", "measures_optional.dax", "measures_story.dax")}
    assert sum(per_file.values()) == len(measures), per_file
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
        "nmcore": per_file["measures.dax"], "nmopt": per_file["measures_optional.dax"],
        "nmstory": per_file["measures_story.dax"],
        "nseasonpages": len(dp.season_pages(pages)),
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
    (OUT / "pages.tex").write_text(dp.pages_tex(pages))
    rail, franchise = dp.rail_tex(pages)
    (OUT / "rail.tex").write_text(rail)
    (OUT / "rail_season.tex").unlink(missing_ok=True)
    (OUT / "rail_franchise.tex").write_text(franchise)
    (OUT / "pagesetup.tex").write_text(dp.page_setup_tex(pages))
    (OUT / "hiddensetup.tex").write_text(dp.hidden_setup_tex(pages))
    (OUT / "seasonpages.tex").write_text(", ".join(dp.typed(x) for x in dp.season_pages(pages)))
    (OUT / "theme.tex").write_text(r"\begin{lstlisting}[language=json]" "\n" +
                                   (ROOT / "powerbi" / "ipl_theme.json").read_text() + "\n" r"\end{lstlisting}" "\n")
    (OUT / "rows.tex").write_text(rows_tex(T))
    (OUT / "hide.tex").write_text(hide_tex(T))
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
