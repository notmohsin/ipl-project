"""Chapter 6-7 of the Desktop build guide: the left rail and every visual, as numbered click-by-click steps.

Imported by make_desktop_guide.py. The source of truth is powerbi/report/make_report.py: every page and visual
is read from mr.build(), and every formatting property of every visual must be turned into a step here.
Properties are *taken* from a Props object as they are described; any property left over at the end raises
an error, so nothing in the report can be skipped silently.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
THEME = json.loads((ROOT / "powerbi" / "ipl_theme.json").read_text())
T_TITLE = THEME["visualStyles"]["*"]["*"]["title"][0]

# ----------------------------------------------------------------------------- UI words (one place to fix)
# Checked against Microsoft Learn and the research notes in the scratchpad (Dec 2026); see the guide's
# "Version drift" box for what to do when a label differs.
UI = {
    "build": r"\menu{Visualizations > Build visual}",
    "fmt": r"\menu{Format visual}",
    "props": r"\menu{Format visual > General > Properties}",
    "title": r"\menu{Format visual > General > Title}",
    "effects": r"\menu{Format visual > General > Effects}",
    "alt": r"\menu{Format visual > General > Alt text}",
    "tooltips": r"\menu{Format visual > General > Tooltips}",
}

FONT_NAMES = {"Segoe UI Bold": "Segoe UI Bold", "Segoe UI Semibold": "Segoe UI Semibold", "Segoe UI": "Segoe UI"}

ICON = {"card": "Card", "clusteredColumnChart": "Clustered column chart", "clusteredBarChart": "Clustered bar chart",
        "lineChart": "Line chart", "scatterChart": "Scatter chart", "pivotTable": "Matrix", "treemap": "Treemap",
        "waterfallChart": "Waterfall chart", "funnel": "Funnel", "gauge": "Gauge",
        "decompositionTreeVisual": "Decomposition tree",
        "hundredPercentStackedColumnChart": r"100\% stacked column chart", "slicer": "Slicer"}
VNAME = {**ICON, "textbox": "Text box", "actionButton": "Button", "pageNavigator": "Page navigator"}
SHORT = {"card": "Card", "textbox": "Text", "clusteredColumnChart": "Column", "clusteredBarChart": "Bar",
         "lineChart": "Line", "scatterChart": "Scatter", "pivotTable": "Matrix", "treemap": "Treemap",
         "waterfallChart": "Waterfall", "funnel": "Funnel", "gauge": "Gauge", "decompositionTreeVisual": "Decomp. tree",
         "hundredPercentStackedColumnChart": r"100\% column", "slicer": "Slicer", "actionButton": "Button",
         "pageNavigator": "Navigator"}


# ----------------------------------------------------------------------------- escaping (same rules as the generator)
UNI = {"–": "--", "—": "---", "→": r"$\rightarrow$", "×": r"$\times$", "≥": r"$\geq$", "≤": r"$\leq$",
       "−": r"$-$", "·": r"\textperiodcentered{}", "±": r"$\pm$", "…": r"\ldots{}", "’": "'", "‘": "`",
       "“": "``", "”": "''", "é": r"\'e", "≈": r"$\approx$", "↔": r"$\leftrightarrow$", "←": r"$\leftarrow$"}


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


def typed(s) -> str:
    """Text the reader types exactly: in quotes, typewriter."""
    return r"\typed{" + esc(s) + "}"


def hexc(h: str) -> str:
    return r"\texttt{" + esc(h.upper()) + "}"


# ----------------------------------------------------------------------------- literal helpers
def litval(v: str):
    if v in ("true", "false"):
        return v == "true"
    if v.endswith("L"):
        return int(v[:-1])
    if v.endswith("D"):
        x = float(v[:-1])
        return int(x) if x.is_integer() else x
    if v.startswith("'"):
        return v[1:-1].replace("''", "'")
    return v


def val(x):
    """A PBIR property value -> python value; colours -> '#RRGGBB'; measure exprs -> ('measure', name)."""
    if isinstance(x, dict) and "solid" in x:
        x = x["solid"]["color"]
    if isinstance(x, dict) and "expr" in x:
        x = x["expr"]
    if isinstance(x, dict) and "Literal" in x:
        return litval(x["Literal"]["Value"])
    if isinstance(x, dict) and "Measure" in x:
        return ("measure", x["Measure"]["Property"])
    return x


def font_name(f: str) -> str:
    name = f.split(",")[0].strip().strip("'")
    return FONT_NAMES.get(name, name)


def num(x) -> str:
    return f"{x:g}" if isinstance(x, float) else str(x)


# ----------------------------------------------------------------------------- property bookkeeping
def sel_key(sel) -> str:
    if not sel:
        return "-"
    if "id" in sel:
        return "id=" + sel["id"]
    if "data" in sel:
        d = sel["data"][0]
        if "scopeId" in d:
            return "val=" + str(litval(d["scopeId"]["Comparison"]["Right"]["Literal"]["Value"]))
        if "dataViewWildcard" in d:
            return "all" + ("=" + sel["metadata"].split(".", 1)[1] if "metadata" in sel else "")
    if "metadata" in sel:
        return "meta=" + sel["metadata"].split(".", 1)[1]
    raise ValueError(f"unknown selector {sel}")


class Props:
    """All formatting properties of one visual container. take()/peek(); leftovers() must end empty."""

    def __init__(self, v):
        self.v = v
        self.items = OrderedDict()
        vis = v["visual"]
        for grp in ("objects", "visualContainerObjects"):
            for obj, lst in vis.get(grp, {}).items():
                for it in lst:
                    sk = sel_key(it.get("selector"))
                    for pr, x in it.get("properties", {}).items():
                        self.items[(grp[0], obj, sk, pr)] = x
        self.used = set()

    def take(self, obj, prop, sel="-", grp="o", raw=False):
        k = (grp, obj, sel, prop)
        if k not in self.items:
            return None
        self.used.add(k)
        return self.items[k] if raw else val(self.items[k])

    def peek(self, obj, prop, sel="-", grp="o"):
        k = (grp, obj, sel, prop)
        return val(self.items[k]) if k in self.items else None

    def keys(self, obj, grp="o"):
        return [k for k in self.items if k[0] == grp and k[1] == obj]

    def sels(self, obj, grp="o"):
        return list(OrderedDict.fromkeys(k[2] for k in self.keys(obj, grp)))

    def take_theme(self, obj, prop, expected, sel="-", grp="o"):
        """A property that only repeats the theme's own default: consume it, but check the claim."""
        x = self.take(obj, prop, sel, grp)
        if x is None:
            return
        if isinstance(expected, str) and isinstance(x, str):
            ok = x.lower() == expected.lower() or font_name(x) == expected
        else:
            ok = x == expected
        if not ok:
            raise AssertionError(f"{self.v['name']}: {obj}.{prop} = {x!r} is not the theme default {expected!r}")

    def leftovers(self):
        return [k for k in self.items if k not in self.used]


# ----------------------------------------------------------------------------- fields and filters
def field_name(field) -> str:
    if "Column" in field:
        c = field["Column"]
        return esc(c["Expression"]["SourceRef"].get("Entity", "")) + "[" + esc(c["Property"]) + "]"
    return "[" + esc(field["Measure"]["Property"]) + "]"


def fcode(field) -> str:
    return r"\code{" + field_name(field) + "}"


def is_measure(field) -> bool:
    return "Measure" in field


WELLS = {
    "card": {"Values": "Values"},
    "slicer": {"Values": "Field"},
    "pivotTable": {"Rows": "Rows", "Columns": "Columns", "Values": "Values"},
    "clusteredColumnChart": {"Category": "X-axis", "Y": "Y-axis", "Series": "Legend"},
    "hundredPercentStackedColumnChart": {"Category": "X-axis", "Y": "Y-axis", "Series": "Legend"},
    "lineChart": {"Category": "X-axis", "Y": "Y-axis", "Series": "Legend"},
    "clusteredBarChart": {"Category": "Y-axis", "Y": "X-axis", "Series": "Legend"},
    "scatterChart": {"Category": "Values (some builds: Details)", "X": "X Axis", "Y": "Y Axis", "Size": "Size", "Series": "Legend"},
    "treemap": {"Group": "Category", "Values": "Values"},
    "waterfallChart": {"Category": "Category", "Breakdown": "Breakdown", "Y": "Y-axis"},
    "funnel": {"Category": "Category", "Y": "Values"},
    "gauge": {"Y": "Value"},
    "decompositionTreeVisual": {"Analyze": "Analyze", "ExplainBy": "Explain by"},
}


def field_steps(vt, query) -> list[str]:
    out = []
    order = list(WELLS[vt])
    for role in sorted(query, key=lambda r: order.index(r)):
        well = WELLS[vt][role]
        projs = query[role]["projections"]
        names = [fcode(p["field"]) for p in projs]
        if len(names) == 1:
            s = f"Drag {names[0]} from the Data pane into the \\textbf{{{well}}} well."
        else:
            s = (f"Drag these into the \\textbf{{{well}}} well, one under the other, in this order: "
                 + ", then ".join(names) + ".")
        out.append(s)
        for p in projs:
            if p.get("displayName"):
                out.append(f"Rename it for this visual: in the \\textbf{{{well}}} well, double-click "
                           f"{fcode(p['field'])} (or click its arrow $\\rightarrow$ \\emph{{Rename for this visual}}), "
                           f"type {typed(p['displayName'])} and press Enter.")
    return out


CMP = {0: "is", 1: "is greater than", 2: "is greater than or equal to", 3: "is less than",
       4: "is less than or equal to"}


def filter_steps(filters) -> list[str]:
    out = []
    for f in filters:
        fld = fcode(f["field"])
        lead = (f"Filters pane $\\rightarrow$ \\emph{{Filters on this visual}}: drag {fld} into \\emph{{Add data "
                f"fields here}}. On its filter card,")
        if f["type"] == "TopN":
            q = f["filter"]["From"][0]["Expression"]["Subquery"]["Query"]
            by = q["OrderBy"][0]["Expression"]["Measure"]["Property"]
            out.append(f"{lead} Filter type \\emph{{Top N}}; Show items \\emph{{Top}}, type \\texttt{{{q['Top']}}}; drag "
                       f"\\code{{[{esc(by)}]}} into \\emph{{By value}}; click \\emph{{Apply filter}}.")
            continue
        cond = f["filter"]["Where"][0]["Condition"]
        if "Comparison" in cond:
            c = cond["Comparison"]
            v = litval(c["Right"]["Literal"]["Value"])
            how = (r"Filter type \emph{Advanced filtering}" if not is_measure(f["field"]) else
                   r"(a measure filter: it opens on \emph{Show items when the value})")
            out.append(f"{lead} {how}; \\emph{{Show items when the value}} \\emph{{{CMP[c['ComparisonKind']]}}} "
                       f"\\texttt{{{esc(v)}}}; click \\emph{{Apply filter}}.")
        elif "In" in cond:
            vals = [litval(v[0]["Literal"]["Value"]) for v in cond["In"]["Values"]]
            vals = ["True" if v is True else v for v in vals]
            out.append(f"{lead} Filter type \\emph{{Basic filtering}}; tick only "
                       + ", ".join("\\textbf{" + esc(v) + "}" for v in vals) + ".")
        else:
            raise ValueError(f"filter {f}")
    return out


# ----------------------------------------------------------------------------- text boxes
def run_style(st) -> tuple:
    return (font_name(st.get("fontFamily", "Segoe UI")) + (" Bold" if st.get("fontWeight") == "bold" else ""),
            st.get("fontSize", "10pt").replace("pt", ""), st.get("color", "#0B2545").upper(),
            st.get("fontStyle") == "italic")


def style_words(s) -> str:
    font, size, colour, italic = s
    return f"{esc(font)} {size}, colour {hexc(colour)}" + (", \\emph{italic}" if italic else "")


def textbox_steps(paras) -> list[str]:
    """Type the text, then format each run: written so the reader can follow it in the floating toolbar."""
    styles = OrderedDict()
    lines = []
    for p in paras:
        runs = [r for r in p["textRuns"]]
        if not any(r["value"] for r in runs):
            lines.append(None)
            continue
        parts = []
        for r in runs:
            s = run_style(r["textStyle"])
            letter = styles.setdefault(s, chr(ord("A") + len(styles)))
            parts.append((letter, r["value"]))
        lines.append(parts)
    out = []
    if all(ln is None for ln in lines):
        return ["Leave it empty: it is only a coloured bar. (If Desktop removes the empty box when you click away, "
                "insert it again and type a single space in it.)"]
    leg = "; ".join(f"\\textbf{{{k}}} = {style_words(s)}" for s, k in styles.items())
    if len(styles) == 1:
        (s, _), = styles.items()
        out.append(f"Type the text below. Then select all of it (Ctrl+A inside the box) and, in the floating toolbar "
                   f"above the box, set {style_words(s)} (colours as in Section~\\ref{{sec:textcolour}}).")
    else:
        out.append("Type the text below, pressing Enter at the end of each line. Then format it in pieces: select "
                   "the words of each piece with the mouse and set its style in the floating toolbar above the box "
                   "(font, size, colour; colours as in Section~\\ref{sec:textcolour}). Styles: " + leg + ".")
    rows = []
    for ln in lines:
        if ln is None:
            rows.append(r"\item[] {\color{slate}\emph{(empty line: just press Enter)}}")
            continue
        if len(styles) == 1:
            rows.append(r"\item[] " + "".join(esc(t) for _, t in ln))
        else:
            rows.append(r"\item[] " + " ".join(f"{{\\sffamily\\scriptsize\\colorbox{{bgblue}}{{{k}}}}}\\,{esc(t)}"
                                               for k, t in ln if t))
    out.append(r"TEXT\begin{itemize}[leftmargin=1.2em,itemsep=1pt,topsep=2pt]" + "\n".join(rows) + r"\end{itemize}")
    align = {p.get("horizontalTextAlignment", "left") for p in paras}
    assert align == {"left"}, align
    return out


# ----------------------------------------------------------------------------- one visual
def gradient_step(pr: Props, measure_field) -> list[str]:
    out = []
    for sk in pr.sels("values"):
        bc = pr.take("values", "backColor", sk, raw=True)
        if bc is None:
            continue
        fr = bc["solid"]["color"]["expr"]["FillRule"]
        meas = fr["Input"]["Measure"]["Property"]
        rule = fr["FillRule"]
        r = rule.get("linearGradient3") or rule.get("linearGradient2")
        lo, hi = litval(r["min"]["color"]["Literal"]["Value"]), litval(r["max"]["color"]["Literal"]["Value"])
        nulls = litval(r.get("nullColoringStrategy", {}).get("strategy", {}).get("Literal", {}).get("Value", "'x'"))
        assert nulls == "noColor"
        s = (f"Heatmap colours. In the Build pane, click the arrow next to \\code{{[{esc(meas)}]}} in the "
             f"\\textbf{{Values}} well $\\rightarrow$ \\emph{{Conditional formatting}} $\\rightarrow$ \\emph{{Background "
             f"color}}. In the dialog: Format style \\emph{{Gradient}}; Apply to \\emph{{Values only}}; ``What field "
             f"should we base this on?'' \\code{{[{esc(meas)}]}}; Summarization \\emph{{Sum}} (the default); empty "
             f"values \\emph{{Don't format}}. Minimum: \\emph{{Lowest value}}, colour {hexc(lo)}. ")
        if "mid" in r:
            mid = litval(r["mid"]["color"]["Literal"]["Value"])
            if "value" in r["mid"]:
                at = f"\\emph{{Custom}}, type \\texttt{{{num(litval(r['mid']['value']['Literal']['Value']))}}}"
            else:
                at = "\\emph{Middle value}"
            s += f"Tick \\emph{{Add a middle color}}: Center {at}, colour {hexc(mid)}. "
        s += f"Maximum: \\emph{{Highest value}}, colour {hexc(hi)}. Click OK."
        out.append(s)
    return out


def ref_line_steps(pr: Props, vt) -> list[str]:
    out = []
    for obj in ("y1AxisReferenceLine", "xAxisReferenceLine", "yAxisReferenceLine"):
        for sk in pr.sels(obj):
            g = lambda p: pr.take(obj, p, sk)          # noqa: E731
            assert g("show") is True
            value = g("value")
            name = g("displayName")
            colour = g("lineColor")
            style = g("style")
            transp = g("transparency")
            lab_show, lab_col, lab_txt = g("dataLabelShow"), g("dataLabelColor"), g("dataLabelText")
            hpos, vpos = g("dataLabelHorizontalPosition"), g("dataLabelVerticalPosition")
            if obj == "y1AxisReferenceLine":
                card = "X-Axis Constant Line" if vt == "clusteredBarChart" else "Y-Axis Constant Line"
                note = " (on a bar chart the value axis is the horizontal X-axis)" if vt == "clusteredBarChart" else ""
            else:
                card = "X-Axis Constant Line" if obj.startswith("x") else "Y-Axis Constant Line"
                note = ""
            if isinstance(value, tuple):
                vtxt = (f"Value: click the \\emph{{fx}} button next to the Value box, choose Format style \\emph{{Field "
                        f"value}}, pick \\code{{[{esc(value[1])}]}} (in \\code{{\\_Measures}}), OK. No \\emph{{fx}} "
                        f"button? Use recipe~\\ref{{rec:measureline}}")
            else:
                vtxt = f"Value: type \\texttt{{{num(value)}}}"
            out.append(
                f"Reference line \\emph{{{esc(name)}}}. Open the \\textbf{{Analytics}} pane (the magnifying-glass icon at "
                f"the top of Visualizations) $\\rightarrow$ \\emph{{{card}}}{note} $\\rightarrow$ \\emph{{+ Add line}}. "
                f"Rename the new line (double-click its name, or the pencil icon) to {typed(name)}. {vtxt}. "
                f"\\emph{{Line}}: Color {hexc(colour)}, Transparency {num(transp)}\\%, Style \\emph{{{style.capitalize()}}}. "
                f"\\emph{{Data label}}: {'On' if lab_show else 'Off'}, Color {hexc(lab_col)}, Text (some builds: "
                f"Style) \\emph{{{lab_txt}}}, Horizontal position \\emph{{{hpos.capitalize()}}}, Vertical position "
                f"\\emph{{{'Above' if vpos == 'above' else 'Under'}}}.")
    return out


def colour_steps(pr: Props, v, vt) -> list[str]:
    """dataPoint fills: one colour, per measure, per category/legend value, or from a measure (fx)."""
    out = []
    card = {"clusteredBarChart": "Bars", "clusteredColumnChart": "Columns", "hundredPercentStackedColumnChart":
            "Columns", "lineChart": "Lines", "scatterChart": "Markers", "treemap": "Colors", "funnel": "Colors",
            "gauge": "Colors", "waterfallChart": "Columns"}.get(vt, "Colors")
    sels = pr.sels("dataPoint")
    q = v["visual"].get("query", {}).get("queryState", {})
    if vt == "gauge":
        fill, target = pr.take("dataPoint", "fill"), pr.take("dataPoint", "target")
        out.append(f"\\menu{{Format visual > Visual > Colors}}: Fill color {hexc(fill)}, Target color {hexc(target)}.")
        return out
    if "-" in sels:
        c = pr.take("dataPoint", "fill", "-")
        out.append(f"\\menu{{Format visual > Visual > {card}}} $\\rightarrow$ \\emph{{Color}}: {hexc(c)}.")
    for sk in sels:
        if sk.startswith("all"):
            m = pr.take("dataPoint", "fill", sk)
            assert isinstance(m, tuple)
            out.append(f"Colour from a measure: \\menu{{Format visual > Visual > {card}}} $\\rightarrow$ next to "
                       f"\\emph{{Color}} click the \\emph{{fx}} button $\\rightarrow$ Format style \\emph{{Field value}} "
                       f"$\\rightarrow$ ``What field should we base this on?'' \\code{{[{esc(m[1])}]}} $\\rightarrow$ OK. "
                       f"The measure returns a hex code, so the colour follows the data.")
    metas = [s for s in sels if s.startswith("meta=")]
    if metas:
        parts = [f"\\code{{[{esc(s[5:])}]}} {hexc(pr.take('dataPoint', 'fill', s))}" for s in metas]
        out.append(f"Series colours: \\menu{{Format visual > Visual > {card}}}. At the top of that card set \\emph{{Series}} "
                   f"(the ``Apply settings to'' box) to each measure in turn and set its \\emph{{Color}}: "
                   + "; ".join(parts) + ".")
    vals = [s for s in sels if s.startswith("val=")]
    if vals:
        mapping = OrderedDict((s[4:], pr.take("dataPoint", "fill", s)) for s in vals)
        series_field = (q.get("Series") or q.get("Group") or q.get("Category"))["projections"][0]["field"]
        by_legend = "Series" in q
        groups = OrderedDict()
        for k, c in mapping.items():
            groups.setdefault(c, []).append(k)
        if len(mapping) > 6:
            big = max(groups, key=lambda c: len(groups[c]))
            rest = [f"{', '.join(esc(k) for k in ks)} {hexc(c)}" for c, ks in groups.items() if c != big]
            s = (f"Colours per {fcode(series_field)} value: \\menu{{Format visual > Visual > {card}}}, turn \\emph{{Show "
                 f"all}} On so every value gets its own colour box. Set every box to {hexc(big)}")
            s += (", except: " + "; ".join(rest) + "." if rest else ".")
            s += " (Only the values on screen are listed; the others need no change.)"
        elif by_legend:
            s = (f"Colours per legend item ({fcode(series_field)}): \\menu{{Format visual > Visual > {card}}}. At the top "
                 f"of that card, set \\emph{{Apply settings to}} $\\rightarrow$ \\emph{{Series}} to each item in turn and "
                 f"set its \\emph{{Color}}: " + "; ".join(f"{esc(k)} {hexc(c)}" for k, c in mapping.items()) + ".")
        else:
            s = (f"Colours per {fcode(series_field)} value: \\menu{{Format visual > Visual > {card}}}, turn "
                 f"\\emph{{Show all}} On, then set each colour box: "
                 + "; ".join(f"{esc(k)} {hexc(c)}" for k, c in mapping.items()) + ".")
        out.append(s)
    return out


def chart_steps(pr: Props, v, vt) -> list[str]:
    out = []
    # data labels
    if pr.keys("labels") and vt not in ("card",):
        show = pr.take("labels", "show")
        size = pr.take("labels", "fontSize")
        colour = pr.take("labels", "color")
        if show:
            s = f"\\menu{{Format visual > Visual > Data labels}}: On"
            if size:
                s += f"; in its \\emph{{Value}} section (\\emph{{Values}} on some visuals) set the font size to {num(size)}"
            if colour:
                s += f" and the colour to {hexc(colour)}"
            out.append(s + ".")
        elif show is False:
            out.append(r"\menu{Format visual > Visual > Data labels}: Off.")
    if pr.keys("categoryLabels") and vt in ("treemap", "scatterChart"):
        show = pr.take("categoryLabels", "show")
        size = pr.take("categoryLabels", "fontSize")
        if show:
            out.append(f"\\menu{{Format visual > Visual > Category labels}}: On, text size {num(size)}.")
        else:
            out.append(r"\menu{Format visual > Visual > Category labels}: Off (166 dots would be unreadable).")
    if pr.keys("legend"):
        show = pr.take("legend", "show")
        pos = pr.take("legend", "position")
        if show is False:
            out.append(r"\menu{Format visual > Visual > Legend}: Off.")
        elif pos:
            out.append(f"\\menu{{Format visual > Visual > Legend}}: On; \\emph{{Options}} $\\rightarrow$ Position "
                       f"\\emph{{{pos}}}.")
    if pr.keys("categoryAxis"):
        t = pr.take("categoryAxis", "axisType")
        out.append(f"\\menu{{Format visual > Visual > X-axis}} $\\rightarrow$ Type: \\emph{{{t}}} (one label per "
                   f"season, no gaps, no scroll bar).")
    if pr.keys("valueAxis"):
        a, b = pr.take("valueAxis", "start"), pr.take("valueAxis", "end")
        out.append(f"\\menu{{Format visual > Visual > Y-axis > Range}}: Minimum \\texttt{{{num(a)}}}, Maximum "
                   f"\\texttt{{{num(b)}}} (the bars then start at 50\\%, so a 4-point change is visible).")
    if pr.keys("lineStyles"):
        for sk in pr.sels("lineStyles"):
            bits = []
            w = pr.take("lineStyles", "strokeWidth", sk)
            st = pr.take("lineStyles", "lineStyle", sk)
            mk = pr.take("lineStyles", "showMarker", sk)
            if sk == "-":
                out.append(f"\\menu{{Format visual > Visual > Lines}}: with \\emph{{Series}} set to \\emph{{All}}, "
                           f"Width \\texttt{{{num(w)}}}. \\menu{{Markers}}: On for all series.")
            else:
                name = sk[5:]
                if st:
                    bits.append(f"Line style \\emph{{{st.capitalize()}}}")
                if w is not None:
                    bits.append(f"Width \\texttt{{{num(w)}}}")
                s = (f"\\menu{{Format visual > Visual > Lines}}: set \\emph{{Series}} to \\code{{[{esc(name)}]}}, then "
                     + ", ".join(bits) + ".")
                if mk is False:
                    s += (f" Then \\menu{{Markers}}: set \\emph{{Series}} to \\code{{[{esc(name)}]}} and switch "
                          f"\\emph{{Show}} (or the markers toggle) Off for it only.")
                out.append(s)
    if pr.keys("sentimentColors"):
        i, d, t = (pr.take("sentimentColors", k) for k in ("increaseFill", "decreaseFill", "totalFill"))
        out.append(f"\\menu{{Format visual > Visual > Columns}} (\\emph{{Sentiment colors}}): Increase {hexc(i)}, "
                   f"Decrease {hexc(d)}, Total {hexc(t)}.")
    if pr.keys("percentBarLabel"):
        assert pr.take("percentBarLabel", "show") is False
        out.append(r"\menu{Format visual > Visual > Conversion rate label}: Off (the stage odds are already "
                   r"percentages).")
    if pr.keys("axis"):
        a, b, t = (pr.take("axis", k) for k in ("min", "max", "target"))
        out.append(f"\\menu{{Format visual > Visual > Gauge axis}}: Min \\texttt{{{num(a)}}}, Max \\texttt{{{num(b)}}}, "
                   f"Target \\texttt{{{num(t)}}} (50\\% = an even match).")
    if pr.keys("calloutValue"):
        size, colour = pr.take("calloutValue", "fontSize"), pr.take("calloutValue", "color")
        out.append(f"\\menu{{Format visual > Visual > Callout value}}: text size {num(size)}, colour {hexc(colour)}.")
    if pr.keys("bubbles"):
        b = pr.take("bubbles", "bubbleSize")
        if b:
            out.append(f"\\menu{{Format visual > Visual > Markers > Shape}}: Size \\texttt{{{num(b)}}} (smaller "
                       f"bubbles, so the labels stay readable; if the box will not go below 0, leave it at 0).")
    out += colour_steps(pr, v, vt) if pr.keys("dataPoint") else []
    out += ref_line_steps(pr, vt)
    return out


def matrix_steps(pr: Props, v) -> list[str]:
    out = []
    heat = any("backColor" in o.get("properties", {}) for o in v["visual"].get("objects", {}).get("values", []))
    rs, cs = pr.take("subTotals", "rowSubtotals"), pr.take("subTotals", "columnSubtotals")
    assert rs is False and cs is False
    out.append(r"\menu{Format visual > Visual > Row subtotals}: Off. Then \menu{Column subtotals}: Off. (Otherwise "
               r"a \emph{Total} row and column appear and squash the grid.)")
    h, hc = pr.take("grid", "gridHorizontal"), pr.take("grid", "gridHorizontalColor")
    vv, vc = pr.take("grid", "gridVertical"), pr.take("grid", "gridVerticalColor")
    pad = pr.take("grid", "rowPadding")
    out.append(f"\\menu{{Format visual > Visual > Grid}}: \\emph{{Horizontal gridlines}} {'On' if h else 'Off'}, colour "
               f"{hexc(hc)}; \\emph{{Vertical gridlines}} {'On' if vv else 'Off'}, colour {hexc(vc)}; under "
               f"\\emph{{Options}}, Row padding \\texttt{{{num(pad)}}}."
               + (" (White lines between coloured cells read as a heatmap.)" if heat else ""))
    sizes = [pr.take("values", "fontSize"), pr.take("columnHeaders", "fontSize"), pr.take("rowHeaders", "fontSize")]
    assert len(set(sizes)) == 1
    out.append(f"Font size {num(sizes[0])} in three cards: \\menu{{Format visual > Visual > Values}}, then "
               f"\\menu{{Column headers}}, then \\menu{{Row headers}} (in each, the size box is in its \\emph{{Text}} "
               f"or \\emph{{Font}} section).")
    out += gradient_step(pr, None)
    return out


def card_steps(pr: Props) -> list[str]:
    size, colour = pr.take("labels", "fontSize"), pr.take("labels", "color")
    pr.take_theme("labels", "fontFamily", THEME["textClasses"]["callout"]["fontFace"])
    units = pr.take("labels", "labelDisplayUnits")
    assert units == 1
    out = [f"\\menu{{Format visual > Visual > Callout values > Values}} (with \\emph{{Apply settings to}} on \\emph{{All}}): "
           f"Font \\emph{{Segoe UI Bold}}, size {num(size)}, colour {hexc(colour)}; \\emph{{Display units}} \\emph{{None}} "
           f"(so numbers show in full: 295,732, not 296K)."]
    show = pr.take("categoryLabels", "show")
    cs, cc = pr.take("categoryLabels", "fontSize"), pr.take("categoryLabels", "color")
    assert show is True
    out.append(f"\\menu{{Format visual > Visual > Callout values > Label}}: On, size {num(cs)}, colour {hexc(cc)}. The "
               f"label is the field's name in the well (the renamed one, if you renamed it): the caption under the "
               f"number.")
    out.append(r"\menu{Format visual > Visual > Cards > Border}: Off. (The theme already draws the outer border; with "
               r"both on you get a double frame.)")
    return out


def slicer_steps(pr: Props, v) -> list[str]:
    out = []
    mode = pr.take("data", "mode")
    out.append(f"\\menu{{Format visual > Visual > Slicer settings > Options}}: Style \\emph{{{mode}}}.")
    if pr.keys("selection"):
        single = pr.take("selection", "singleSelect")
        sa = pr.take("selection", "selectAllCheckboxEnabled")
        if single:
            out.append(r"\menu{Format visual > Visual > Slicer settings > Selection}: \emph{Single select} On.")
        else:
            out.append(r"\menu{Format visual > Visual > Slicer settings > Selection}: \emph{Single select} Off, "
                       r"\emph{Show ``Select all'' option} " + ("On." if sa else "Off."))
    assert pr.take("header", "show") is True
    text = pr.take("header", "text")
    size, colour = pr.take("header", "fontSize"), pr.take("header", "fontColor")
    fam = font_name(pr.take("header", "fontFamily"))
    out.append(f"\\menu{{Format visual > Visual > Slicer header}}: On; Title text {typed(text)}; font \\emph{{{esc(fam)}}}, "
               f"size {num(size)}, colour {hexc(colour)}.")
    if pr.keys("general"):
        flt = pr.take("general", "filter", raw=True)
        w = flt["filter"]["Where"][0]["Condition"]["In"]["Values"][0][0]
        out.append(f"Open the drop-down and pick \\textbf{{{esc(litval(w['Literal']['Value']))}}}, so the page opens with "
                   f"this selection when you save.")
    return out


def navigator_steps(pr: Props) -> list[str]:
    o = pr.take("layout", "orientation")
    assert o == 1
    hid, tip = pr.take("pages", "showHiddenPages"), pr.take("pages", "showTooltipPages")
    assert hid is False and tip is False
    size = pr.take("text", "fontSize")
    fam = font_name(pr.take("text", "fontFamily"))
    base_t = pr.take("text", "fontColor")
    def_t, sel_t = pr.take("text", "fontColor", "id=default"), pr.take("text", "fontColor", "id=selected")
    base_f = pr.take("fill", "fillColor")
    def_f, sel_f = pr.take("fill", "fillColor", "id=default"), pr.take("fill", "fillColor", "id=selected")
    assert base_t == def_t and base_f == def_f
    assert pr.take("outline", "show") is False
    return [
        r"\menu{Format navigator > Visual > Grid layout}: Orientation \emph{Vertical}.",
        r"\menu{Format navigator > Visual > Pages}: \emph{Show hidden pages} Off, \emph{Show tooltip pages} Off. "
        r"(The two drill-through pages and the tooltip page are hidden, so they stay out of the list.)",
        f"\\menu{{Format navigator > Visual > Style}}. At the top, \\emph{{Apply settings to}} $\\rightarrow$ State "
        f"\\emph{{Default}}. Then: \\emph{{Text}} On, font \\emph{{{esc(fam)}}}, size {num(size)}, colour {hexc(def_t)}; "
        f"\\emph{{Fill}} On, colour {hexc(def_f)}, transparency 0\\%; \\emph{{Border}} Off.",
        f"Still in \\menu{{Style}}: change \\emph{{Apply settings to}} $\\rightarrow$ State \\emph{{Selected}}. Then: "
        f"\\emph{{Text}} colour {hexc(sel_t)}; \\emph{{Fill}} colour {hexc(sel_f)}. (The current page's button turns "
        f"yellow.)",
    ]


def button_steps(pr: Props) -> list[str]:
    out = []
    link = pr.take("visualLink", "type", grp="v")
    assert pr.take("visualLink", "show", grp="v") is True
    bm = pr.take("visualLink", "bookmark", grp="v")
    pr.take("text", "show")
    txt = pr.take("text", "text", "id=default")
    size = pr.take("text", "fontSize", "id=default")
    colour = pr.take("text", "fontColor", "id=default")
    pr.take("fill", "show")
    fill = pr.take("fill", "fillColor", "id=default")
    shape = pr.take("icon", "shapeType", "id=default")
    icon_show = pr.take("icon", "show")
    out.append(r"\menu{Format button > Button > Style}: \emph{Apply settings to} $\rightarrow$ State \emph{Default}.")
    s = f"Still in Style: \\emph{{Text}} On, Text {typed(txt)}"
    if size:
        s += f", size {num(size)}"
    out.append(s + f", font colour {hexc(colour)}.")
    out.append(f"Still in Style: \\emph{{Fill}} On, Fill color {hexc(fill)}, transparency 0\\%.")
    if icon_show is False:
        out.append(r"Still in Style: \emph{Icon} Off (the text alone is the button).")
    elif shape == "back":
        out.append(r"Still in Style: \emph{Icon} On, Icon type \emph{Back} (the left arrow; already set on a Back "
                   r"button).")
    if link == "Bookmark":
        name = {"bm_help_on": "Help on", "bm_help_off": "Help off"}.get(bm, bm)
        out.append(f"\\menu{{Format button > Button > Action}}: On; Type \\emph{{Bookmark}}; Bookmark \\emph{{{esc(name)}}}. "
                   f"(Make the bookmarks first: see the bookmark steps for this page.)")
    else:
        out.append(f"\\menu{{Format button > Button > Action}}: On; Type \\emph{{{link}}} (already set on a Back button).")
    return out


def textbox_format_steps(pr: Props) -> list[str]:
    out = []
    bg = pr.take("background", "show", grp="v")
    col = pr.take("background", "color", grp="v")
    if bg:
        out.append(f"{gen('textbox', 'Effects > Background')}: On, colour {hexc(col)}, "
                   f"transparency 0\\%.")
    if pr.keys("border", "v"):
        assert pr.take("border", "show", grp="v") is True
        c, r = pr.take("border", "color", grp="v"), pr.take("border", "radius", grp="v")
        out.append(f"\\menu{{Format text box > General > Effects > Visual border}}: On, colour {hexc(c)}, "
                   f"Rounded corners {num(r)} px.")
    return out


PANE = {"textbox": "Format text box", "pageNavigator": "Format navigator", "actionButton": "Format button"}


def gen(vt, card) -> str:
    """Path to a card on the General tab, in the pane this visual type has."""
    return r"\menu{" + PANE.get(vt, "Format visual") + " > General > " + card + "}"


def common_vco(pr: Props, v, vt) -> tuple[list[str], list[str]]:
    """Title (first) and the general tail: tooltips, alt text, hidden."""
    head, tail = [], []
    pr.take_theme("subTitle", "show", False, grp="v")
    show = pr.take("title", "show", grp="v")
    text = pr.take("title", "text", grp="v")
    pr.take_theme("title", "fontFamily", T_TITLE["fontFamily"], grp="v")
    pr.take_theme("title", "fontSize", T_TITLE["fontSize"], grp="v")
    pr.take_theme("title", "fontColor", T_TITLE["fontColor"]["solid"]["color"], grp="v")
    if show is False:
        if vt == "textbox":
            pass        # text boxes have no Title card and ignore the theme's title setting
        else:
            head.append(f"{gen(vt, 'Title')}: switch \\emph{{Off}}. (The theme switches every visual's title on; this "
                        f"one has none.)")
    elif isinstance(text, tuple):
        head.append(f"{UI['title']}: On. Next to \\emph{{Text}}, click the \\emph{{fx}} button $\\rightarrow$ Format style "
                    f"\\emph{{Field value}} $\\rightarrow$ ``What field should we base this on?'' "
                    f"\\code{{[{esc(text[1])}]}} $\\rightarrow$ OK. The title now changes with the selection.")
    elif text is not None:
        head.append(f"{UI['title']}: On; select the text in the \\emph{{Text}} box and replace it with "
                    f"{typed(text)}. (Font, size 12 and colour come from the theme.)")
    if pr.keys("visualTooltip", "v"):
        t, sec = pr.take("visualTooltip", "type", grp="v"), pr.take("visualTooltip", "section", grp="v")
        assert t == "Canvas" and sec == "tt_season"
        tail.append(f"{UI['tooltips']}: On; \\emph{{Options}} $\\rightarrow$ Type \\emph{{Report page}}, Page "
                    f"\\emph{{Season tooltip}}. Test it: hover a season.")
    alt = pr.take("general", "altText", grp="v")
    if alt:
        tail.append(f"{gen(vt, 'Alt text')}: type {typed(alt)}. (Screen readers read this out.)")
    if v.get("isHidden"):
        tail.append(r"Hide it: \menu{View > Selection} opens the Selection pane; click the eye icon next to this "
                    r"text box so it is crossed out. The Help button will show it again.")
    return head, tail


def insert_step(v, vt) -> str:
    if vt == "textbox":
        return (r"Click an empty part of the canvas. Ribbon: \menu{Insert > Text box}. A box appears with a blinking "
                r"cursor.")
    if vt == "pageNavigator":
        return (r"Ribbon: \menu{Insert > Buttons > Navigator > Page navigator} (\emph{Buttons} is in the \emph{Elements} "
                r"group). One button per page appears.")
    if vt == "actionButton":
        p = v["visual"]["visualContainerObjects"]["visualLink"][0]["properties"]
        if val(p["type"]) == "Back":
            return r"Ribbon: \menu{Insert > Buttons > Back}. A small button with a left arrow appears."
        return r"Ribbon: \menu{Insert > Buttons > Blank}. An empty button appears."
    return (f"Click an empty part of the canvas, so nothing is selected. In {UI['build']} click the "
            f"\\textbf{{{ICON[vt]}}} icon (hover the icons to read their names).")


def sort_steps(v, vt) -> list[str]:
    sd = v["visual"].get("query", {}).get("sortDefinition")
    if not sd:
        return []
    s0 = sd["sort"][0]
    d = s0["direction"].lower()
    if vt == "pivotTable":
        qs = v["visual"]["query"]["queryState"]
        if "Columns" in qs:
            header = r"\code{Total}\ldots{} value"
        else:                                   # no column field: each value has its own header
            pj = next(p for p in qs["Values"]["projections"] if p["field"] == s0["field"])
            header = typed(pj.get("displayName") or pj["field"]["Measure"]["Property"])
        return [f"Sort: hover the matrix, click \\emph{{More options}} (\\ldots) at its top right $\\rightarrow$ \\emph{{Sort "
                f"by}} $\\rightarrow$ {fcode(s0['field'])}; open it again $\\rightarrow$ \\emph{{Sort by}} $\\rightarrow$ "
                f"\\emph{{Sort {d}}}. (Or click the {header} column header until it sorts {d}.)"]
    return [f"Sort: hover the chart, click \\emph{{More options}} (\\ldots) at its top right $\\rightarrow$ \\emph{{Sort "
            f"axis}} $\\rightarrow$ {fcode(s0['field'])}; open it again $\\rightarrow$ \\emph{{Sort axis}} $\\rightarrow$ "
            f"\\emph{{Sort {d}}}."]


def sync_step(sg, vis) -> str:
    assert sg["fieldChanges"] and sg["filterChanges"]
    fld = vis["query"]["queryState"]["Values"]["projections"][0]["field"]
    if fld["Column"]["Property"] == "season_year":
        return (r"Sync group: ribbon \menu{View > Sync slicers} opens the Sync slicers pane. With this slicer "
                r"selected, open \emph{Advanced options} at the bottom of that pane: Group name "
                + typed(sg["groupName"]) + r"; tick \emph{Sync field changes to other slicers} and \emph{Sync filter "
                r"changes to other slicers}. Every copy made by duplicating this page keeps the same group, so all "
                r"the Season slicers move together.")
    return r"Sync: nothing to do. It is on one page only."


def visual_steps(v) -> list[str]:
    """Every step for one visual, in the order you click. Raises if a property is left undescribed."""
    vis = v["visual"]
    vt = vis["visualType"]
    pr = Props(v)
    pos = v["position"]
    steps = [insert_step(v, vt)]
    q = vis.get("query", {}).get("queryState", {})
    if q:
        steps += field_steps(vt, q)
    size = (f"{gen(vt, 'Properties')}: "
            f"Size Height \\texttt{{{num(pos['height'])}}}, Width \\texttt{{{num(pos['width'])}}}; Position "
            f"Horizontal \\texttt{{{num(pos['x'])}}}, Vertical \\texttt{{{num(pos['y'])}}}.")
    if pos["height"] < 40:
        size += (f" If the Height box turns red and refuses {num(pos['height'])} (some builds will not take less than "
                 f"40 there), type 40, then drag the box's bottom edge up on the canvas until Height reads "
                 f"{num(pos['height'])}; type the position again afterwards.")
    steps.append(size)
    if vt == "textbox":
        steps += textbox_steps(pr.take("general", "paragraphs"))
    head, tail = common_vco(pr, v, vt)
    steps += head
    steps += filter_steps(v.get("filterConfig", {}).get("filters", []))
    if vt == "card":
        steps += card_steps(pr)
    elif vt == "pivotTable":
        steps += matrix_steps(pr, v)
    elif vt == "slicer":
        steps += slicer_steps(pr, v)
    elif vt == "pageNavigator":
        steps += navigator_steps(pr)
    elif vt == "actionButton":
        steps += button_steps(pr)
    elif vt == "textbox":
        steps += textbox_format_steps(pr)
    else:
        steps += chart_steps(pr, v, vt)
    steps += sort_steps(v, vt)
    if "syncGroup" in vis:
        steps.append(sync_step(vis["syncGroup"], vis))
    steps += tail
    extra_keys = (set(vis) - {"visualType", "query", "objects", "visualContainerObjects", "syncGroup"}) | \
        (set(v) - {"$schema", "name", "position", "visual", "filterConfig", "isHidden"}) | \
        (set(vis.get("query", {})) - {"queryState", "sortDefinition"})
    if extra_keys:
        raise AssertionError(f"{v['name']} ({vt}): keys not described in the guide: {extra_keys}")
    left = pr.leftovers()
    if left:
        raise AssertionError(f"{v['name']} ({vt}): properties not described in the guide: {left}")
    return steps


def steps_tex(steps) -> str:
    items = []
    for s in steps:
        if s.startswith("TEXT"):
            items.append(r"\item[] " + s[4:])
        else:
            items.append(r"\item " + s)
    return r"\begin{enumerate}[label=\arabic*.,leftmargin=1.9em,itemsep=1.5pt,topsep=3pt]" + "\n" + "\n".join(items) + \
        "\n" + r"\end{enumerate}"


# ============================================================================= pages
def frame_parts(p):
    """Name the rail visuals of a page: panel, nav, season, franchise, sowhat, title, rule, subtitle."""
    fr = p.visuals[:getattr(p, "frame_n", 0)]
    if not fr:
        return {}
    kinds = ["panel", "nav"]
    if p.meta.get("season"):
        kinds.append("season")
    if p.meta.get("franchise"):
        kinds.append("franchise")
    if p.meta.get("so_what"):
        kinds.append("sowhat")
    kinds += ["title", "rule", "subtitle"]
    assert len(kinds) == len(fr), (p.name, len(kinds), len(fr))
    return dict(zip(kinds, fr))


def _strip(v):
    """A visual's JSON without its name, z/tab order and text, to compare rails across pages."""
    d = json.loads(json.dumps(v))
    d.pop("name", None)
    d["position"].pop("z", None)
    d["position"].pop("tabOrder", None)
    g = d["visual"].get("objects", {}).get("general")
    if d["visual"]["visualType"] == "textbox" and g:
        for para in g[0]["properties"]["paragraphs"]:
            for r in para["textRuns"]:
                r["value"] = "TEXT"
    return d


def check_rails(pages):
    """Every page's rail must be a copy of page 1's, apart from its own texts: that is what 'duplicate' gives."""
    ref = frame_parts(pages[0])
    fr2 = frame_parts(pages[1])
    ref = {**ref, "franchise": fr2["franchise"]}
    for p in pages:
        for k, v in frame_parts(p).items():
            assert _strip(v) == _strip(ref[k]), f"rail element {k} on {p.name} differs from page 1"


def wireframe(p, content) -> str:
    s = 14.0 / 1280
    W, H = p.size
    L = [r"\begin{center}\begin{tikzpicture}[x=" + f"{s:.5f}" + "cm,y=-" + f"{s:.5f}" + "cm,font=\\sffamily\\scriptsize]"]
    L.append(f"\\fill[bgblue] (0,0) rectangle ({W},{H}); \\draw[mist] (0,0) rectangle ({W},{H});")
    fp = frame_parts(p)
    if fp:
        L.append(r"\fill[navy] (0,0) rectangle (192,720);")
        L.append(r"\node[anchor=north west,text=cskyellow,font=\sffamily\bfseries\small] at (8,6) {IPL};")
        L.append(r"\fill[navy!70] (10,74) rectangle (182,404); \node[text=white,align=center] at (96,240) {page\\navigator};")
        if "season" in fp:
            L.append(r"\draw[white,fill=white] (10,414) rectangle (182,500); \node at (96,457) {Season slicer};")
        if "franchise" in fp:
            L.append(r"\draw[white,fill=white] (10,508) rectangle (182,572); \node at (96,540) {Franchise slicer};")
        if "sowhat" in fp:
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


def vhead(i, v) -> str:
    vt = v["visual"]["visualType"]
    pos = v["position"]
    return (f"\\vstep{{{i}}}{{{VNAME[vt]}}}{{{num(pos['x'])}, {num(pos['y'])}, {num(pos['width'])}, "
            f"{num(pos['height'])}}}")


def rail_tex(pages) -> str:
    """Stage 4: build the rail once on page 1 (numbered R1..), then the Franchise slicer for page 2."""
    p1 = frame_parts(pages[0])
    fr2 = frame_parts(pages[1])
    out = []
    order = [("panel", "Navy panel"), ("nav", "Page navigator"), ("season", "Season slicer"),
             ("sowhat", "So what? card"), ("title", "Title"), ("rule", "Yellow rule"), ("subtitle", "Subtitle")]
    for k, (key, label) in enumerate(order, 1):
        v = p1[key]
        pos = v["position"]
        out.append(f"\\vstep{{R{k}}}{{{label}}}{{{num(pos['x'])}, {num(pos['y'])}, {num(pos['width'])}, "
                   f"{num(pos['height'])}}}")
        steps = visual_steps(v)
        if key in ("sowhat", "title", "subtitle"):
            steps.append(r"This is page~1's text. On every other page you will only replace the words (Chapter~"
                         r"\ref{ch:pages} gives them).")
        out.append(steps_tex(steps))
    rail = "\n".join(out)
    fv = fr2["franchise"]
    fp = fv["position"]
    franchise_tex = (f"\\vstep{{F}}{{Franchise slicer (page 2 only)}}{{{num(fp['x'])}, {num(fp['y'])}, "
                     f"{num(fp['width'])}, {num(fp['height'])}}}\n" + steps_tex(visual_steps(fv)))
    return rail, franchise_tex


def page_setup_tex(pages) -> str:
    """Stage 4 table: every page's tab name, hidden or not, slicer and So-what changes."""
    rows = []
    for n, p in enumerate(pages, 1):
        fp = frame_parts(p)
        kind = ("tooltip" if getattr(p, "binding", {}).get("type") == "Tooltip" else
                "drill-through" if getattr(p, "binding", {}).get("type") == "Drillthrough" else "")
        how = "new blank page" if not fp else ("page 1" if n == 1 else "duplicate of page 1")
        season = "yes" if "season" in fp else ("---" if not fp else r"\textbf{delete it}")
        so = "yes" if "sowhat" in fp else ("---" if not fp else r"\textbf{delete it}")
        extra = "add Franchise slicer" if "franchise" in fp else ""
        rows.append(f"{n} & \\code{{{esc(p.display)}}} & {how} & {'hidden, ' + kind if p.hidden else 'visible'} & "
                    f"{season} & {so} & {extra}\\\\")
    return (r"\begin{longtable}{@{}rp{3.4cm}p{2.4cm}p{2.4cm}p{1.4cm}p{1.4cm}p{2.1cm}@{}}" "\n"
            r"\toprule \textsf{\textbf{\#}} & \textsf{\textbf{Tab name (type exactly)}} & \textsf{\textbf{Made as}} & "
            r"\textsf{\textbf{Visibility}} & \textsf{\textbf{Season slicer}} & \textsf{\textbf{So what?}} & "
            r"\textsf{\textbf{Extra}}\\ \midrule\endhead" "\n" + "\n".join(rows) + "\n" r"\bottomrule\end{longtable}" "\n")


def season_pages(pages) -> list[str]:
    return [p.display for p in pages if "season" in frame_parts(p)]


def bookmark_tex(p, names) -> str:
    bms = p.bookmarks
    hid = names[bms[0][2]]
    on, off = bms[0][1], bms[1][1]
    return (r"\begin{keyidea}[Bookmarks for the Help button: do this now, before the two buttons]"
            r"\begin{enumerate}[label=\alph*.,leftmargin=1.6em,itemsep=1pt]"
            r"\item Ribbon \menu{View}: turn on the \menu{Selection} pane and the \menu{Bookmarks} pane."
            f"\\item Visual {hid} (the help box) is visible now. Click it in the Selection pane to select it."
            f"\\item Bookmarks pane $\\rightarrow$ \\emph{{Add}}. Double-click the new bookmark and rename it {typed(on)}."
            r"\item Click its \emph{More options} (\ldots): \textbf{untick} \emph{Data}, keep \emph{Display} and "
            r"\emph{Current page} ticked, and choose \emph{Selected visuals} (not All visuals). Then, with the box "
            r"still selected, open \emph{More options} again $\rightarrow$ \emph{Update}. Now the bookmark only "
            r"remembers whether this one box is shown."
            f"\\item In the Selection pane click the eye icon next to visual {hid}, so it is hidden. Keep it selected "
            f"(click its name once more)."
            f"\\item Bookmarks $\\rightarrow$ \\emph{{Add}}, rename it {typed(off)}, and set the same options (untick "
            r"\emph{Data}, \emph{Selected visuals}), then \emph{Update} with the box still selected."
            r"\item Leave the box hidden: that is how the page should open. Then build the two buttons below."
            r"\end{enumerate}\end{keyidea}")


def interactions_tex(p, names) -> str:
    pairs = OrderedDict()
    for it in p.interactions:
        assert it["type"] == "NoFilter"
        pairs.setdefault(names[it["source"]], []).append(names[it["target"]])
    items = []
    for s, t in pairs.items():
        items.append(f"\\item Click visual {s} to select it. Ribbon \\menu{{Format > Edit interactions}}. Small icons "
                     f"appear over every other visual. On visuals {', '.join(map(str, t))} click the \\emph{{None}} "
                     f"icon (a circle with a line through it). Leave the others as they are. Click "
                     f"\\menu{{Edit interactions}} again to finish.")
    return (r"\begin{keyidea}[Edit interactions: last step on this page]"
            r"\begin{enumerate}[label=\alph*.,leftmargin=1.6em,itemsep=1pt]" + "\n".join(items) +
            r"\end{enumerate}The two match-predictor slicers should move the gauge, the funnel and the selected-team "
            r"card, but never the forecast itself.\end{keyidea}")


def pages_tex(pages) -> str:
    check_rails(pages)
    p1 = frame_parts(pages[0])
    out = []
    for n, p in enumerate(pages, 1):
        fp = frame_parts(p)
        start = getattr(p, "frame_n", 0)
        content = list(enumerate(p.visuals[start:], 1))
        names = {v["name"]: i for i, v in content}
        out.append(r"\clearpage")
        out.append(r"\section{Page ``" + esc(p.display) + "''" + (" (hidden)" if p.hidden else "") + "}")
        out.append(r"\label{page:" + p.name + "}")
        info = []
        if fp:
            info.append(r"\item Click the page tab \code{" + esc(p.display) + "}" +
                        ("." if n == 1 else r" (made in Section~\ref{sec:pagesetup})."))
            if n > 1:
                info.append(r"\item \textbf{Title} text box (top): click into it, select all the text (Ctrl+A) and "
                            r"type: " + typed(p.meta["title"]) + ". The style stays as it was.")
                if p.meta["subtitle"]:
                    info.append(r"\item \textbf{Subtitle} text box: select all, type: " + typed(p.meta["subtitle"]) + ".")
                if "sowhat" in fp:
                    info.append(r"\item \textbf{So what?} card: keep the first line ``So what?''; select all of the "
                                r"second line and type: " + typed(p.meta["so_what"]) + ".")
                else:
                    info.append(r"\item \textbf{So what?} card: \textbf{this page has none}. Click it and press "
                                r"Delete.")
                if "season" not in fp:
                    info.append(r"\item \textbf{Season slicer}: \textbf{this page has none}. Click the Season slicer "
                                r"copied from page~1 and press Delete (delete it; do not just hide it).")
                if "franchise" in fp:
                    info.append(r"\item \textbf{Franchise slicer}: build it now, with steps F in "
                                r"Section~\ref{sec:franchise}.")
            else:
                info.append(r"\item The rail and header were built here in Section~\ref{sec:rail}. Nothing to change.")
        else:
            info.append(r"\item Click the page tab \code{" + esc(p.display) + r"} (made in Section~\ref{sec:pagesetup}, "
                        r"with no rail).")
        out.append(r"\paragraph{Header and rail}\begin{itemize}[itemsep=1pt]" + "\n".join(info) + r"\end{itemize}")
        out.append(wireframe(p, content))
        if not content:
            continue
        out.append(r"\paragraph{Visuals} Build them in number order. Each starts from an empty part of the canvas.")
        out.append(r"\begin{visualsteps}")
        bms = getattr(p, "bookmarks", [])
        for i, v in content:
            steps = visual_steps(v)
            if v["visual"]["visualType"] == "actionButton" and v["visual"]["visualContainerObjects"]["visualLink"][0][
                    "properties"]["type"]["expr"]["Literal"]["Value"] == "'Back'":
                steps[0] += (r" \textbf{On a drill-through page Power BI has already added one} (top left) when you "
                             r"set the drill-through field: select that one instead of inserting another.")
            if v.get("isHidden"):
                pos = v["position"]
                under = [j for j, w in content if j < i and w["position"]["x"] == pos["x"]
                         and w["position"]["y"] == pos["y"]]
                if under:
                    steps.insert(2, f"It lies exactly on top of visual {under[0]}. That is intended: it is an overlay "
                                    f"that the Help button shows and hides.")
            if v.get("isHidden") and bms:
                steps = [s for s in steps if not s.startswith("Hide it")]
                steps.append(r"Do \textbf{not} hide it yet: the bookmark box below does that.")
            out.append(vhead(i, v))
            out.append(steps_tex(steps))
            if v.get("isHidden") and bms:
                out.append(bookmark_tex(p, names))
        out.append(r"\end{visualsteps}")
        if getattr(p, "interactions", None):
            out.append(interactions_tex(p, names))
        out.append(r"\checkpoint{Ctrl+S. Compare the page with the sketch above and with the same page in the finished "
                   r"report (Route A), if you have it open.}")
    return "\n".join(out)


def hidden_setup_tex(pages) -> str:
    """Stage 4: make the drill-through and tooltip pages before any page points to them."""
    out = []
    for p in pages:
        b = getattr(p, "binding", None)
        if not b:
            continue
        if b["type"] == "Drillthrough":
            f = p.filters[0]["field"]
            out.append(r"\paragraph{" + esc(p.display) + "} " +
                       r"Click its tab, then an empty part of the canvas. In \menu{Visualizations > Build visual}, "
                       r"scroll down to \emph{Drill through}. Drag " + fcode(f) + r" from the Data pane into "
                       r"\emph{Add drill-through fields here}. \emph{Cross-report} Off, \emph{Keep all filters} On. "
                       r"Power BI adds a Back button at the top left: leave it, you place it later. Right-click the "
                       r"page tab $\rightarrow$ \emph{Hide page}.")
        else:
            assert p.size == (320, 240)
            out.append(r"\paragraph{" + esc(p.display) + "} " +
                       r"Click the \textbf{+} at the end of the page tabs (a new blank page). Rename the tab "
                       + typed(p.display) + r". Click an empty part of the canvas so the Format pane shows the page: "
                       r"\menu{Format page > Page information}: turn \emph{Allow use as tooltip} On (newer builds "
                       r"call it \emph{Tooltip}). \menu{Canvas settings}: Type \emph{Tooltip} (320 $\times$ 240). "
                       r"Ribbon \menu{View > Page view > Actual size}. Right-click its tab $\rightarrow$ "
                       r"\emph{Hide page}.")
    return "\n".join(out)
