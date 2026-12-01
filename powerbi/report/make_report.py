"""Generate the IPL report as a PBIR definition (Power BI enhanced report format).

    .venv/bin/python powerbi/report/make_report.py

Writes:
  powerbi/report/IPL Report.Report/definition/...   (PBIR folder; reusable in a Desktop .pbip)
  powerbi/fabric/push_report.py                     (notebook cell that uploads it to Fabric)

Every page follows private/PLAN.md Part D: a finding as the title, a one-line subtitle,
a left rail (page navigation + slicers), the visuals, and a "So what?" box.
Numbers quoted in titles come from docs/reference_numbers.md (checked in the notebook).
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "IPL Report.Report"
PUSH = ROOT / "powerbi" / "fabric" / "push_report.py"
THEME = ROOT / "powerbi" / "ipl_theme.json"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
W, H = 1280, 720
INK, GREY, GOLD, BLUE, CRIMSON = "#14130F", "#5F5A4E", "#A57A1C", "#2F6DB5", "#B23A48"
CARD_BG = "#FBF8F1"
M = "_Measures"


# ----------------------------------------------------------------------------- helpers
def uid(*parts) -> str:
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:20]


def lit(v):
    """A PBIR literal expression."""
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, int):
        s = f"{v}L"
    elif isinstance(v, float):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def col(table, column):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


def mea(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": M}}, "Property": name}}


def proj(field, display=None):
    k = "Column" if "Column" in field else "Measure"
    ent = field[k]["Expression"]["SourceRef"]["Entity"]
    prop = field[k]["Property"]
    p = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        p["displayName"] = display
    return p


def F(x):
    """'Table.column' -> column field; 'Measure name' -> measure field."""
    if isinstance(x, dict):
        return x
    if "." in x and x.split(".")[0] in TABLES:
        t, c = x.split(".", 1)
        return col(t, c)
    return mea(x)


TABLES = {"dim_season", "dim_phase", "dim_team", "dim_player", "dim_venue", "dim_match", "dim_date",
          "dim_batting_position", "dim_wicket_kind", "fact_deliveries", "fact_appearances",
          "fact_team_innings", "fact_batting_innings", "fact_bowling_innings", "fact_fielding",
          "fact_reviews"}


def title_objs(text, size=12):
    if not text:
        return {"title": [{"properties": {"show": lit(False)}}]}
    return {"title": [{"properties": {"show": lit(True), "text": lit(text), "fontSize": lit(float(size)),
                                      "fontFamily": lit("Georgia"), "fontColor": color_expr(INK)}}]}


def color_expr(hexc):
    return {"solid": {"color": lit(hexc)}}


# ----------------------------------------------------------------------------- filters
def cond_compare(field_src, kind, value):
    return {"Comparison": {"ComparisonKind": kind, "Left": field_src, "Right": {"Literal": {"Value": value}}}}


def src_field(field, alias):
    k = "Column" if "Column" in field else "Measure"
    return {k: {"Expression": {"SourceRef": {"Source": alias}}, "Property": field[k]["Property"]}}


def flt_compare(field, kind, value):
    """Advanced filter: field <kind> value. kind: 0 =, 1 >, 2 >=, 3 <, 4 <=. value like '2023L'."""
    k = "Column" if "Column" in field else "Measure"
    ent = field[k]["Expression"]["SourceRef"]["Entity"]
    return {"name": uid("f", ent, field[k]["Property"], kind, value), "field": field, "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": ent, "Type": 0}],
                       "Where": [{"Condition": cond_compare(src_field(field, "t"), kind, value)}]}}


def flt_in(field, values):
    ent = field["Column"]["Expression"]["SourceRef"]["Entity"]
    return {"name": uid("fin", ent, field["Column"]["Property"], *values), "field": field, "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": ent, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [src_field(field, "t")],
                                                       "Values": [[{"Literal": {"Value": "'" + v + "'"}}] for v in values]}}}]}}


def flt_topn(field, by_measure, n):
    ent = field["Column"]["Expression"]["SourceRef"]["Entity"]
    prop = field["Column"]["Property"]
    return {"name": uid("topn", ent, prop, by_measure, n), "field": field, "type": "TopN",
            "filter": {"Version": 2,
                       "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": {
                           "Version": 2,
                           "From": [{"Name": "d", "Entity": ent, "Type": 0}, {"Name": "m", "Entity": M, "Type": 0}],
                           "Select": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": prop},
                                       "Name": "field"}],
                           "OrderBy": [{"Direction": 2, "Expression": {"Measure": {
                               "Expression": {"SourceRef": {"Source": "m"}}, "Property": by_measure}}}],
                           "Top": n}}}, "Type": 2},
                                {"Name": "d", "Entity": ent, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [
                           {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": prop}}],
                           "Table": {"SourceRef": {"Source": "subquery"}}}}}]}}


# ----------------------------------------------------------------------------- visuals
class Page:
    def __init__(self, name, display, title, subtitle, so_what=None, franchise=False, hidden=False,
                 rail=True, size=(W, H)):
        self.name, self.display, self.visuals = name, display, []
        self.hidden, self.size, self.z = hidden, size, 0
        self.filters = []
        if rail:
            self.frame(title, subtitle, so_what, franchise)

    # -- generic container
    def add(self, vtype, x, y, w, h, query=None, objects=None, vco=None, filters=None, sort=None,
            title=None, alt=None, extra=None):
        self.z += 1
        v = {"visualType": vtype}
        if query:
            v["query"] = {"queryState": {role: {"projections": [proj(F(f)) if not isinstance(f, tuple)
                                                                 else proj(F(f[0]), f[1]) for f in fields]}
                                         for role, fields in query.items() if fields}}
            if sort:
                fld, direction = sort
                v["query"]["sortDefinition"] = {"sort": [{"field": F(fld), "direction": direction}],
                                                "isDefaultSort": False}
        if objects:
            v["objects"] = objects
        vco_all = dict(title_objs(title)) if title is not None else {}
        if vtype not in ("textbox", "pageNavigator", "actionButton"):
            vco_all["subTitle"] = [{"properties": {"show": lit(False)}}]
        if vco:
            vco_all.update(vco)
        if alt:
            vco_all["general"] = [{"properties": {"altText": lit(alt)}}]
        if vco_all:
            v["visualContainerObjects"] = vco_all
        if extra:
            v.update(extra)
        name = uid(self.name, vtype, x, y, self.z)
        cont = {"$schema": f"{SCHEMA}/visualContainer/2.15.0/schema.json", "name": name,
                "position": {"x": x, "y": y, "z": self.z * 1000, "width": w, "height": h, "tabOrder": self.z * 1000},
                "visual": v}
        if filters:
            cont["filterConfig"] = {"filters": filters}
        self.visuals.append(cont)
        return cont

    def text(self, x, y, w, h, runs, bg=None, border=None, align="left"):
        """runs: list of paragraphs; each paragraph a list of (text, style) or a str."""
        paras = []
        for p in runs:
            if isinstance(p, str):
                p = [(p, {})]
            tr = []
            for t, st in p:
                style = {"fontFamily": st.get("font", "Segoe UI"), "fontSize": f"{st.get('size', 11)}pt",
                         "color": st.get("color", INK)}
                if st.get("bold"):
                    style["fontWeight"] = "bold"
                if st.get("italic"):
                    style["fontStyle"] = "italic"
                tr.append({"value": t, "textStyle": style})
            paras.append({"textRuns": tr, "horizontalTextAlignment": align})
        vco = {"background": [{"properties": {"show": lit(bool(bg)), **({"color": color_expr(bg)} if bg else {})}}]}
        if border:
            vco["border"] = [{"properties": {"show": lit(True), "color": color_expr(border), "radius": lit(4.0)}}]
        return self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]},
                        vco={**vco, "title": [{"properties": {"show": lit(False)}}]})

    def card(self, x, y, w, h, measure, label=None, filters=None):
        objs = {"labels": [{"properties": {"fontSize": lit(26.0), "fontFamily": lit("Georgia"),
                                           "color": color_expr(INK)}}],
                "categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(10.0),
                                                   "color": color_expr(GREY)}}]}
        q = {"Values": [(measure, label) if label else measure]}
        return self.add("card", x, y, w, h, query=q, objects=objs, title=None, filters=filters,
                        vco={"title": [{"properties": {"show": lit(False)}}]})

    def chart(self, vtype, x, y, w, h, title, category=None, y_=None, series=None, y2=None, filters=None,
              sort=None, objects=None, alt=None, labels=False, vco=None):
        q = {"Category": [category] if category else None, "Y": y_ or None, "Series": [series] if series else None}
        if y2:
            q["Y2"] = y2
        objs = dict(objects or {})
        if labels:
            objs.setdefault("labels", [{"properties": {"show": lit(True), "fontSize": lit(9.0)}}])
        return self.add(vtype, x, y, w, h, query={k: v for k, v in q.items() if v}, objects=objs or None,
                        title=title, filters=filters, sort=sort, alt=alt or title, vco=vco)

    def scatter(self, x, y, w, h, title, details, x_, y_, size=None, series=None, filters=None, alt=None,
                lines=None):
        q = {"Category": [details], "X": [x_], "Y": [y_]}
        if size:
            q["Size"] = [size]
        if series:
            q["Series"] = [series]
        objs = {"categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(8.0)}}],
                "bubbles": [{"properties": {"bubbleSize": lit(-10.0) if size else lit(0.0)}}]}
        for ln in lines or []:
            objs.update(ln)
        return self.add("scatterChart", x, y, w, h, query=q, objects=objs, title=title, filters=filters,
                        alt=alt or title)

    def table(self, x, y, w, h, title, columns, filters=None, sort=None, databars=None):
        objs = {"columnHeaders": [{"properties": {"fontFamily": lit("Segoe UI Semibold"), "fontSize": lit(10.0)}}],
                "values": [{"properties": {"fontSize": lit(10.0)}}],
                "total": [{"properties": {"totals": lit(False)}}]}
        if databars:
            objs["values"].append({"properties": {"dataBars": {"positiveColor": color_expr(GOLD),
                                                              "negativeColor": color_expr(CRIMSON),
                                                              "axisColor": color_expr(GREY),
                                                              "reverseDirection": lit(False),
                                                              "hideText": lit(False)}},
                                   "selector": {"metadata": f"{M}.{databars}"}})
        return self.add("tableEx", x, y, w, h, query={"Values": columns}, objects=objs, title=title,
                        filters=filters, sort=sort, alt=title)

    def matrix(self, x, y, w, h, title, rows, columns, values, filters=None, gradient=None, alt=None):
        objs = {"columnHeaders": [{"properties": {"fontSize": lit(9.0)}}],
                "rowHeaders": [{"properties": {"fontSize": lit(9.0)}}],
                "values": [{"properties": {"fontSize": lit(9.0)}}],
                "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}]}
        if gradient:
            measure, lo, mid, hi = gradient
            rule = {"min": {"color": {"Literal": {"Value": f"'{lo}'"}}},
                    "max": {"color": {"Literal": {"Value": f"'{hi}'"}}},
                    "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}
            key = "linearGradient2"
            if mid:
                rule["mid"] = {"color": {"Literal": {"Value": f"'{mid}'"}}}
                key = "linearGradient3"
            objs["values"].append({"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
                "Input": mea(measure), "FillRule": {key: rule}}}}}}},
                "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"{M}.{measure}"}})
        q = {"Rows": rows, "Columns": columns or None, "Values": values}
        return self.add("pivotTable", x, y, w, h, query={k: v for k, v in q.items() if v}, objects=objs,
                        title=title, filters=filters, alt=alt or title)

    def slicer(self, x, y, w, h, field, mode, header):
        objs = {"data": [{"properties": {"mode": lit(mode)}}],
                "header": [{"properties": {"show": lit(True), "text": lit(header), "fontSize": lit(10.0),
                                           "fontFamily": lit("Segoe UI Semibold")}}]}
        if mode == "Dropdown":
            objs["selection"] = [{"properties": {"selectAllCheckboxEnabled": lit(True)}}]
        return self.add("slicer", x, y, w, h, query={"Values": [field]}, objects=objs,
                        vco={"title": [{"properties": {"show": lit(False)}}]},
                        extra={"syncGroup": {"groupName": field.split(".")[-1], "fieldChanges": True,
                                             "filterChanges": True}})

    # -- page frame
    def frame(self, title, subtitle, so_what, franchise):
        self.text(200, 6, 1068, 46, [[(title, {"font": "Georgia", "size": 20, "bold": True})]])
        self.text(200, 48, 1068, 28, [[(subtitle, {"size": 11, "color": GREY})]])
        # left rail: navigation, then slicers
        self.add("pageNavigator", 10, 10, 176, 300,
                 objects={"layout": [{"properties": {"orientation": lit(1.0)}}],
                          "pages": [{"properties": {"showHiddenPages": lit(False), "showTooltipPages": lit(False)}}],
                          "text": [{"properties": {"fontSize": lit(10.0), "fontFamily": lit("Segoe UI")}}],
                          "fill": [{"properties": {"fillColor": color_expr("#EFE7D2")}},
                                   {"properties": {"fillColor": color_expr(GOLD)},
                                    "selector": {"id": "selected"}}]},
                 vco={"title": [{"properties": {"show": lit(False)}}]})
        self.slicer(10, 322, 176, 96, "dim_season.season_year", "Between", "Season")
        if franchise:
            self.slicer(10, 426, 176, 72, "dim_team.Franchise", "Dropdown", "Franchise (batting side)")
        if so_what:
            self.text(10, 560, 176, 150, [[("So what?", {"font": "Georgia", "size": 12, "bold": True, "color": GOLD})],
                                          [(so_what, {"size": 10})]], bg="#EFE7D2")

    def back_button(self, x=10, y=10, w=120, h=40):
        return self.add("actionButton", x, y, w, h,
                        objects={"icon": [{"properties": {"shapeType": lit("back")}, "selector": {"id": "default"}}],
                                 "text": [{"properties": {"show": lit(True)}},
                                          {"properties": {"text": lit("← Back"), "fontColor": color_expr(INK)},
                                           "selector": {"id": "default"}}],
                                 "fill": [{"properties": {"show": lit(True)}},
                                          {"properties": {"fillColor": color_expr("#EFE7D2")}, "selector": {"id": "default"}}]},
                        vco={"visualLink": [{"properties": {"show": lit(True), "type": lit("Back")}}],
                             "title": [{"properties": {"show": lit(False)}}]})

    def bookmark_button(self, x, y, w, h, text, bookmark):
        return self.add("actionButton", x, y, w, h,
                        objects={"text": [{"properties": {"show": lit(True)}},
                                          {"properties": {"text": lit(text), "fontSize": lit(9.0),
                                                          "fontColor": color_expr(INK)}, "selector": {"id": "default"}}],
                                 "fill": [{"properties": {"show": lit(True)}},
                                          {"properties": {"fillColor": color_expr("#EFE7D2")}, "selector": {"id": "default"}}],
                                 "icon": [{"properties": {"show": lit(False)}}]},
                        vco={"visualLink": [{"properties": {"show": lit(True), "type": lit("Bookmark"),
                                                            "bookmark": lit(bookmark)}}],
                             "title": [{"properties": {"show": lit(False)}}]})

    def drillthrough(self, field):
        """Make this a drill-through target for `field` ('table.column')."""
        t, c = field.split(".")
        fname = uid("dt", self.name, field)
        self.binding = {"name": uid("pb", self.name), "type": "Drillthrough",
                        "parameters": [{"name": uid("pp", self.name), "boundFilter": fname,
                                        "fieldExpr": col(t, c)}]}
        self.filters.append({"name": fname, "field": col(t, c), "type": "Categorical",
                             "howCreated": "Drillthrough"})

    def to_json(self):
        page = {"$schema": f"{SCHEMA}/page/2.1.0/schema.json", "name": self.name, "displayName": self.display,
                "displayOption": "FitToPage", "height": self.size[1], "width": self.size[0]}
        if getattr(self, "binding", None):
            page["pageBinding"] = self.binding
        if self.hidden:
            page["visibility"] = "HiddenInViewMode"
        if self.filters:
            page["filterConfig"] = {"filters": self.filters}
        return page


def series_colors(field, mapping):
    """dataPoint colours per series value, e.g. eras: grey, grey, gold."""
    t, c = field.split(".")
    return [{"properties": {"fill": color_expr(colr)},
             "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": col(t, c),
                                                               "Right": {"Literal": {"Value": "'" + val + "'"}}}}}]}}
            for val, colr in mapping.items()]


def ref_line(axis, value, label, colour=CRIMSON):
    """Constant line from the Analytics pane. axis: 'y1' (column/line) or 'x'/'y' (scatter).
    value: a number, or a measure name (the line then follows the measure: fx constant line)."""
    v = lit(float(value)) if isinstance(value, (int, float)) else {"expr": mea(value)}
    return {f"{axis}AxisReferenceLine": [{"properties": {
        "show": lit(True), "value": v, "lineColor": color_expr(colour), "style": lit("dashed"),
        "transparency": lit(0.0), "displayName": lit(label), "dataLabelShow": lit(True),
        "dataLabelColor": color_expr(colour), "dataLabelText": lit("Name"),
        "dataLabelHorizontalPosition": lit("left"), "dataLabelVerticalPosition": lit("above")},
        "selector": {"id": "1"}}]}


ERA_COLOURS = {"2008–17": "#C9C2B0", "2018–22": "#8F8A7A", "2023–26 Impact Player": GOLD}
TT = "tt_season"


def tooltip_ref():
    return {"visualTooltip": [{"properties": {"type": lit("Canvas"), "section": lit(TT)}}]}


# ----------------------------------------------------------------------------- the report
def build() -> list[Page]:
    pages = []
    X0, Y0, CW = 200, 86, 1068          # content area origin and width
    era_fill = {"dataPoint": series_colors("dim_season.era_group", ERA_COLOURS)}
    gold_era = {"dataPoint": [{"properties": {"fill": {"solid": {"color": {"expr": mea("Era Colour")}}}},
                               "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]}
    cat_axis = {"categoryAxis": [{"properties": {"axisType": lit("Categorical")}}]}
    legend_top = {"legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]}
    yr23 = flt_compare(col("dim_season", "season_year"), 2, "2023L")
    yr18 = flt_compare(col("dim_season", "season_year"), 2, "2018L")

    # 1 Overview ------------------------------------------------------------------------
    p = Page("p1_overview", "1 Overview",
             "Fifteen seasons of creep, then a jump: run rate 8.5 → 9.9 since 2022",
             "Every ball of every IPL match, 2008–2026 (1,243 matches, 295,732 deliveries). Super overs excluded.",
             so_what="Scoring has changed faster since 2023 than in the previous 15 seasons combined. "
                     "Plans built on pre-2023 par scores are out of date.", franchise=True)
    for i, (m, lab) in enumerate([("Matches (balls)", "Matches"), ("Seasons", None), ("Total Runs", None),
                                  ("Sixes", None), ("Run Rate", "Run rate (runs per over)")]):
        p.card(X0 + i * 214, Y0 + 4, 204, 92, m, lab)
    p.chart("lineChart", X0, Y0 + 108, 700, 360, "Run rate by season: flat for 15 years, then a step up",
            category="dim_season.season_year", y_=["Run Rate"], labels=True,
            objects={"lineStyles": [{"properties": {"strokeWidth": lit(3.0)}}], **cat_axis},
            vco=tooltip_ref(), alt="Line chart of run rate by season, 2008 to 2026")
    p.text(X0 + 716, Y0 + 108, 352, 360, [
        [("The question", {"font": "Georgia", "size": 13, "bold": True})],
        "Is IPL scoring rising steadily, or did something change, and what should a franchise do about it?",
        "",
        [("The data", {"font": "Georgia", "size": 13, "bold": True})],
        "Cricsheet ball-by-ball records for all 1,243 IPL matches (2008–2026), flattened in Python and modelled "
        "as a star schema around one fact table of deliveries.",
        "",
        [("The answer, in one line", {"font": "Georgia", "size": 13, "bold": True})],
        "Since the 2023 Impact Player rule, first-innings totals sit about 20 runs above the old trend. "
        "The new runs come early in the innings, and death bowling is now the scarcest skill.",
        "",
        [("Use the page buttons on the left to follow the story →", {"size": 10, "italic": True, "color": GOLD})],
    ], bg=CARD_BG)
    p.chart("clusteredColumnChart", X0, Y0 + 480, CW, 152,
            "Share of first innings reaching 200: 15% (2018–22) → 52% (2026). Gold = Impact Player seasons",
            category="dim_season.season_year", y_=["200+ Innings %"], objects={**gold_era, **cat_axis},
            vco=tooltip_ref())
    pages.append(p)

    # 2 Scoring revolution --------------------------------------------------------------
    p = Page("p2_scoring", "2 Scoring revolution",
             "The new runs come in the powerplay, not at the death",
             "Run rate by phase of the innings. Powerplay = overs 1–6, middle = 7–15, death = 16–20.",
             so_what="Buy and pick top-order hitters for the powerplay. The death overs were already expensive; "
                     "the gain now is early.", franchise=True)
    p.chart("lineChart", X0, Y0 + 4, 640, 330,
            "Powerplay +1.5 runs an over since 2018–22; death only +0.8",
            category="dim_season.season_year", y_=["Run Rate"], series="dim_phase.Phase",
            objects={"lineStyles": [{"properties": {"strokeWidth": lit(3.0)}}], **cat_axis, **legend_top},
            vco=tooltip_ref())
    p.chart("clusteredColumnChart", X0 + 652, Y0 + 4, 416, 330,
            "Run rate by phase and era: every phase rose, the powerplay most",
            category="dim_phase.Phase", y_=["Run Rate"], series="dim_season.era_group", labels=True,
            objects={**legend_top, **era_fill})
    p.chart("clusteredColumnChart", X0, Y0 + 346, 520, 286,
            "Sixes per match: 14.4 (2022) → 19.3 (2026)",
            category="dim_season.season_year", y_=["Sixes per Match"], objects={**gold_era, **cat_axis},
            vco=tooltip_ref())
    p.chart("lineChart", X0 + 532, Y0 + 346, 536, 286,
            "Dot balls are falling and boundaries rising: fewer 'safe' deliveries",
            category="dim_season.season_year", y_=["Boundary %", "Dot Ball %"],
            objects={"lineStyles": [{"properties": {"strokeWidth": lit(2.5)}}], **cat_axis, **legend_top})
    pages.append(p)

    # 3 Impact Player era ---------------------------------------------------------------
    p = Page("p3_impact", "3 Impact Player era",
             "Totals now run ~20 runs above the pre-2023 trend",
             "Dashed line: a straight line fitted to 2008–2022 average first-innings totals (LINESTX), projected forward.",
             so_what="The extra batter lets the top order attack without collapse risk. Value top-order strike rate "
                     "over 'anchors'; depth is insurance, not the source of runs.")
    p.chart("lineChart", X0, Y0 + 4, 640, 330,
            "Average first-innings total vs the pre-2023 trend: the gap opens in 2023",
            category="dim_season.season_year", y_=["Avg First Innings Total", "Pre-2023 Trend Forecast"],
            objects={"lineStyles": [{"properties": {"strokeWidth": lit(3.0)}},
                                    {"properties": {"strokeWidth": lit(2.0), "lineStyle": lit("dashed")},
                                     "selector": {"metadata": f"{M}.Pre-2023 Trend Forecast"}}],
                     "dataPoint": [{"properties": {"fill": color_expr(GOLD)},
                                    "selector": {"metadata": f"{M}.Avg First Innings Total"}},
                                   {"properties": {"fill": color_expr("#8F8A7A")},
                                    "selector": {"metadata": f"{M}.Pre-2023 Trend Forecast"}}],
                     **cat_axis, **legend_top},
            filters=[flt_compare(col("dim_season", "season_year"), 2, "2008L")])
    p.card(X0 + 652, Y0 + 4, 200, 100, "Above Trend", "Runs above trend, 2026",
           filters=[flt_compare(col("dim_season", "season_year"), 0, "2026L")])
    p.card(X0 + 862, Y0 + 4, 206, 100, "Lower Order Runs %", "Lower-order run share 2023–26", filters=[yr23])
    p.chart("clusteredColumnChart", X0 + 652, Y0 + 114, 416, 220,
            "200+ first innings: 15% (2018–22) vs 42% (2023–26)",
            category="dim_season.era_group", y_=["200+ Innings %"], labels=True, filters=[yr18],
            objects={"dataPoint": series_colors("dim_season.era_group", ERA_COLOURS)})
    p.chart("clusteredBarChart", X0, Y0 + 346, 440, 286,
            "Openers now strike at 155, up from 135",
            category="dim_batting_position.position_group", y_=["Strike Rate"], series="dim_season.era_group",
            labels=True, objects={**legend_top, **era_fill})
    p.text(X0 + 452, Y0 + 346, 250, 286, [
        [("The complicating insight", {"font": "Georgia", "size": 12, "bold": True, "color": CRIMSON})],
        "Death overs moved least (+0.8 runs an over). Aggression moved earlier in the innings.",
        "",
        "Other changes also arrived in 2023–24 (flatter pitches, power-hitting squads, two bouncers an over), "
        "so this is a break in the trend, not proof of cause.",
    ], bg=CARD_BG)
    p.table(X0 + 714, Y0 + 346, 354, 286, "Impact substitutions by franchise, 2023–26 (557 in all)",
            [("dim_team.Franchise", "Franchise"), ("Impact Sub Appearances", "Subs")],
            sort=("Impact Sub Appearances", "Descending"), filters=[yr23])
    pages.append(p)

    # 4 Toss and chasing ----------------------------------------------------------------
    p = Page("p4_toss", "4 Toss & chasing",
             "The toss is a coin flip (51%), and the chasing edge has faded since 2023",
             "Toss winners win 51.4% of 1,234 decided matches (±2.8 points). Chasing won 54.2% overall, "
             "52.5% since 2023 (±5.8).",
             so_what="Re-test 'field first' by venue and season. It is a habit that has stopped paying clearly.")
    p.chart("lineChart", X0, Y0 + 4, 520, 300, "Captains choose to field first 77% of the time since 2016",
            category="dim_season.season_year", y_=["Field First %"],
            objects={"lineStyles": [{"properties": {"strokeWidth": lit(3.0)}}], **cat_axis})
    p.chart("clusteredColumnChart", X0 + 532, Y0 + 4, 536, 300,
            "Toss winners win about half the time, season after season",
            category="dim_season.season_year", y_=["Toss Winner Win %"],
            objects={**cat_axis, "dataPoint": [{"properties": {"fill": color_expr("#8F8A7A")}}],
                     **ref_line("y1", 0.5, "Coin flip (50%)")})
    p.chart("clusteredColumnChart", X0, Y0 + 316, 520, 316,
            "Chasing win %: an edge that has narrowed since 2023",
            category="dim_season.season_year", y_=["Chasing Win %"],
            objects={**gold_era, **cat_axis, **ref_line("y1", 0.5, "50%")})
    p.add("keyDriversVisual", X0 + 532, Y0 + 316, 536, 316,
          query={"Target": ["dim_match.chasing_won"],
                 "ExplainBy": ["dim_match.toss_decision", "dim_season.era_group", "dim_match.stage"]},
          objects={"keyDrivers": [{"properties": {"targetValue": lit(True)}}]},
          title="AI check (Key influencers): toss call, era and stage do not significantly change chase success",
          alt="Key influencers visual explaining whether the chasing team won")
    # "How to read this" help: a text box hidden by default, toggled by two bookmark buttons
    help_box = p.text(X0 + 532, Y0 + 4, 536, 300, [
        [("How to read this page", {"font": "Georgia", "size": 13, "bold": True})],
        "Each bar is one season. The dashed line is a coin flip (50%).",
        "Toss winner win %: if winning the toss helped, bars would sit clearly above the line. They do not: "
        "51.4% over 1,234 matches, within ±2.8 points of 50%.",
        "Chasing win %: the share of matches won by the side batting second. Gold = Impact Player seasons.",
        "Key influencers (bottom right) is Power BI's AI visual: it tests which factors raise the chance that "
        "the chasing side wins. Treat small groups with care.",
    ], bg="#FFFDF7", border=GOLD)
    help_box["isHidden"] = True
    help_name = help_box["name"]
    p.bookmarks = [("bm_help_on", "Help on", help_name, False), ("bm_help_off", "Help off", help_name, True)]
    p.bookmark_button(10, 426, 84, 36, "Help", "bm_help_on")
    p.bookmark_button(102, 426, 84, 36, "Hide help", "bm_help_off")
    pages.append(p)

    # 5 Venues --------------------------------------------------------------------------
    p = Page("p5_venues", "5 Venues",
             "Since 2023, par is 173 at Chepauk and 197 at Eden Gardens",
             "Bars: average first-innings total since 2023 (12+ matches). Scatter and heatmap: 20+ matches. "
             "Jaipur is the most chase-friendly ground (65.7%).",
             so_what="Set targets and team balance per ground: a 180 is above par in Chennai and below par in Kolkata.")
    m20 = flt_compare(mea("Matches"), 2, "20L")
    p.chart("clusteredBarChart", X0, Y0 + 4, 420, 628, "Par score by ground, 2023–26",
            category="dim_venue.Venue", y_=["Avg First Innings Total"], labels=True,
            sort=("Avg First Innings Total", "Descending"),
            filters=[yr23, flt_compare(mea("Matches"), 2, "12L")],
            objects={"dataPoint": [{"properties": {"fill": color_expr(GOLD)}}]})
    p.scatter(X0 + 432, Y0 + 4, 636, 300, "High-scoring vs chase-friendly grounds, all seasons (bubble = matches)",
              details="dim_venue.Venue", x_="Avg First Innings Total", y_="Chasing Win %", size="Matches",
              filters=[m20], lines=[ref_line("y", 0.5, "Chase wins half")])
    p.matrix(X0 + 432, Y0 + 316, 636, 316, "Par score by ground and season (darker = higher)",
             rows=["dim_venue.Venue"], columns=["dim_season.season_year"], values=["Avg First Innings Total"],
             filters=[m20, yr18], gradient=("Avg First Innings Total", "#F3E9CF", None, GOLD))
    pages.append(p)

    # 6 Teams ---------------------------------------------------------------------------
    p = Page("p6_teams", "6 Teams",
             "5 titles each for CSK and MI; none in 19 seasons for Delhi and Punjab",
             "Win % excludes no-results. Right-click a franchise → Drill through → Team detail. "
             "The scatter uses one team dimension in two roles.",
             so_what="Consistency wins titles: CSK and MI reached the playoffs in 12 and 11 seasons. "
                     "Gujarat Titans (61% since 2022) show a new franchise can buy its way in fast.",
             franchise=True)
    p.matrix(X0, Y0 + 4, 640, 400, "Win % by franchise and season (blue = winning, crimson = losing)",
             rows=["dim_team.Franchise"], columns=["dim_season.season_year"], values=["Win %"],
             gradient=("Win %", CRIMSON, "#EFEAE0", BLUE))
    p.chart("clusteredBarChart", X0 + 652, Y0 + 4, 416, 400, "IPL titles by franchise",
            category="dim_team.Franchise", y_=["Titles"], labels=True, sort=("Titles", "Descending"),
            filters=[flt_compare(mea("Titles"), 1, "0L")],
            objects={"dataPoint": [{"properties": {"fill": color_expr(GOLD)}}]})
    p.scatter(X0, Y0 + 416, 640, 216, "Run rate scored (x) vs conceded (y): bottom-right is best",
              details="dim_team.Franchise", x_="Run Rate", y_="Run Rate Conceded")
    p.table(X0 + 652, Y0 + 416, 416, 216, "Franchise record",
            ["dim_team.Franchise", ("Decided Matches Played", "Matches"), "Wins", "Win %", "Titles"],
            sort=("Win %", "Descending"))
    pages.append(p)

    # 7 Players -------------------------------------------------------------------------
    p = Page("p7_players", "7 Players",
             "Since 2023 the death over costs 10.7; Bumrah's costs 7.1",
             "Top 15 by runs and by wickets for the selected seasons. Right-click a player → Drill through → "
             "Player profile.",
             so_what="A bowler who saves ~3.5 runs an over at the death is worth ~7 runs a match: "
                     "the scarcest asset in the auction.")
    p.table(X0, Y0 + 4, 530, 300, "Top 15 run scorers",
            [("dim_player.player_name", "Player"), ("Batter Runs", "Runs"), "Balls Faced", "Strike Rate",
             "Batting Average", "Sixes"],
            filters=[flt_topn(col("dim_player", "player_name"), "Batter Runs", 15)],
            sort=("Batter Runs", "Descending"), databars="Strike Rate")
    p.table(X0 + 538, Y0 + 4, 530, 300, "Top 15 wicket takers",
            [("dim_player.player_name", "Player"), ("Bowler Wickets", "Wickets"), "Balls Bowled", "Economy",
             "Bowling Strike Rate"],
            filters=[flt_topn(col("dim_player", "player_name"), "Bowler Wickets", 15)],
            sort=("Bowler Wickets", "Descending"))
    death = [flt_in(col("dim_phase", "Phase"), ["Death"]), yr23, flt_compare(mea("Balls Bowled"), 2, "200L")]
    p.scatter(X0, Y0 + 316, 700, 316, "Death overs 2023–26 (200+ balls): economy (x) vs balls per wicket (y)",
              details="dim_player.player_name", x_="Economy", y_="Bowling Strike Rate", filters=death,
              lines=[ref_line("x", "League Economy", "League death economy (10.70)")])
    p.card(X0 + 712, Y0 + 316, 356, 100, "League Economy", "League death economy 2023–26",
           filters=[flt_in(col("dim_phase", "Phase"), ["Death"]), yr23])
    p.table(X0 + 712, Y0 + 428, 356, 204, "Cheapest death bowlers 2023–26 (200+ balls)",
            [("dim_player.player_name", "Bowler"), "Balls Bowled", "Economy"],
            filters=death, sort=("Economy", "Ascending"))
    pages.append(p)

    # 8 Data & model --------------------------------------------------------------------
    p = Page("p8_data", "8 Data & model",
             "Where the numbers come from, and what was left out",
             "Source: Cricsheet (cricsheet.org), ODC-By licence. 1,243 matches, 2008–2026, downloaded 25 Nov 2026.")
    for i, (m, lab) in enumerate([("No-Result Matches", "No result"), ("DLS Matches", "Rain rule (DLS)"),
                                  ("Reduced-Overs Matches", "Reduced overs"), ("Tied Matches", "Tied"),
                                  ("Super Over Matches", "Super over")]):
        p.card(X0 + i * 214, Y0 + 4, 204, 92, m, lab)
    p.text(X0, Y0 + 108, 520, 524, [
        [("The pipeline, in four steps", {"font": "Georgia", "size": 13, "bold": True})],
        "1. Cricsheet JSON: one nested file per match (match → innings → overs → deliveries → wickets).",
        "2. Python flattens it into tables, gives every player a registry ID and flags each ball "
        "(legal, four, six, dot, bowler wicket). 22 automated tests check it against real scorecards.",
        "3. Cleaning: franchise renames (19 names → 15 franchises), venue renames (41 → 36 grounds), "
        "season year from the first match date, phases, 'League' stage label.",
        "4. Star schema: fact_deliveries (one row per ball) with role-playing dimensions for team and player; "
        "inactive relationships switched on with USERELATIONSHIP.",
        "",
        [("What was excluded, and where", {"font": "Georgia", "size": 13, "bold": True})],
        "Nothing was deleted. Super overs are left out of rates; no-results out of win and toss figures; "
        "DLS and reduced-overs matches out of totals. Each is a flag filtered inside the measure.",
        "",
        [("Checked", {"font": "Georgia", "size": 13, "bold": True})],
        "Every measure was compared with independent pandas numbers: 543 values, all equal.",
    ], bg=CARD_BG)
    p.chart("clusteredColumnChart", X0 + 532, Y0 + 108, 536, 300,
            "Matches by calendar month: April–May, except 2020 (Sep–Nov, in the UAE)",
            category="dim_date.Month", y_=["Matches"], labels=True,
            objects={"dataPoint": [{"properties": {"fill": color_expr(BLUE)}}]})
    p.chart("clusteredBarChart", X0 + 532, Y0 + 420, 536, 212, "How batters were dismissed (all seasons)",
            category="dim_wicket_kind.wicket_kind", y_=["Dismissals"], labels=True,
            sort=("Dismissals", "Descending"))
    pages.append(p)

    # Team detail (drill-through, hidden) --------------------------------------------------
    p = Page("dt_team", "Team detail", "Team detail", "Drilled through from Teams. Batting = this team's innings; "
             "conceded = innings against it.", hidden=True)
    p.drillthrough("dim_team.Franchise")
    p.back_button(10, 520, 176, 36)
    p.card(X0, Y0 + 4, 340, 92, "Selected Franchise", "Franchise")
    p.card(X0 + 350, Y0 + 4, 170, 92, "Titles")
    p.card(X0 + 530, Y0 + 4, 170, 92, "Win %")
    p.card(X0 + 710, Y0 + 4, 175, 92, "Run Rate", "Run rate (batting)")
    p.card(X0 + 895, Y0 + 4, 173, 92, "Run Rate Conceded", "Run rate conceded")
    p.chart("lineChart", X0, Y0 + 108, 1068, 260, "Win % by season",
            category="dim_season.season_year", y_=["Win %"], labels=True,
            objects={"lineStyles": [{"properties": {"strokeWidth": lit(3.0)}}], **cat_axis})
    p.chart("clusteredColumnChart", X0, Y0 + 380, 1068, 252, "Run rate scored vs conceded, by phase",
            category="dim_phase.Phase", y_=["Run Rate", "Run Rate Conceded"], labels=True,
            objects=legend_top)
    pages.append(p)

    # Player profile (drill-through, hidden) -----------------------------------------------
    p = Page("dt_player", "Player profile", "Player profile", "Drilled through from Players. Batting uses the "
             "batter link; bowling switches to the bowler link with USERELATIONSHIP.", hidden=True)
    p.drillthrough("dim_player.player_name")
    p.back_button(10, 520, 176, 36)
    p.card(X0, Y0 + 4, 300, 92, "Selected Player", "Player")
    for i, (m, lab) in enumerate([("Batter Runs", "Runs"), ("Strike Rate", None), ("Batting Average", None),
                                  ("Bowler Wickets", "Wickets"), ("Economy", None)]):
        p.card(X0 + 310 + i * 152, Y0 + 4, 144, 92, m, lab)
    p.chart("clusteredColumnChart", X0, Y0 + 108, 1068, 250, "Runs by season",
            category="dim_season.season_year", y_=["Batter Runs"], labels=True,
            objects={**gold_era, **cat_axis})
    p.chart("clusteredColumnChart", X0, Y0 + 370, 530, 262, "Strike rate by phase",
            category="dim_phase.Phase", y_=["Strike Rate"], labels=True)
    p.chart("clusteredColumnChart", X0 + 538, Y0 + 370, 530, 262, "Economy by phase (as a bowler)",
            category="dim_phase.Phase", y_=["Economy"], labels=True,
            objects={"dataPoint": [{"properties": {"fill": color_expr(BLUE)}}]})
    pages.append(p)

    # Season tooltip (hidden, tooltip-sized) ------------------------------------------------
    p = Page(TT, "Season tooltip", "", "", rail=False, hidden=True, size=(320, 240))
    p.binding = {"name": uid("pb", TT), "type": "Tooltip"}
    p.card(8, 8, 148, 108, "Run Rate", "Run rate")
    p.card(164, 8, 148, 108, "Avg First Innings Total", "Avg 1st-innings total")
    p.card(8, 124, 148, 108, "200+ Innings %", "200+ first innings")
    p.card(164, 124, 148, 108, "Sixes per Match", "Sixes per match")
    pages.append(p)

    return pages


# ----------------------------------------------------------------------------- write
def write(pages: list[Page], out: Path = None) -> dict[str, str]:
    out = out or OUT
    files: dict[str, str] = {}
    theme = json.loads(THEME.read_text())
    files["definition/version.json"] = {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}
    files["definition/report.json"] = {
        "$schema": f"{SCHEMA}/report/3.4.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "Fluent2-CY26SU11",
                          "reportVersionAtImport": {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"},
                          "type": "SharedResources"},
            "customTheme": {"name": "ipl_theme.json",
                            "reportVersionAtImport": {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"},
                            "type": "RegisteredResources"}},
        "objects": {"section": [{"properties": {"verticalAlignment": lit("Top")}}]},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "Fluent2-CY26SU11", "path": "BaseThemes/Fluent2-CY26SU11.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "ipl_theme.json", "path": "ipl_theme.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}}
    files["StaticResources/RegisteredResources/ipl_theme.json"] = theme
    files["definition/pages/pages.json"] = {"$schema": f"{SCHEMA}/pagesMetadata/1.1.0/schema.json",
                                            "pageOrder": [p.name for p in pages], "activePageName": pages[0].name}
    bms = [(p, b) for p in pages for b in getattr(p, "bookmarks", [])]
    if bms:
        files["definition/bookmarks/bookmarks.json"] = {
            "$schema": f"{SCHEMA}/bookmarksMetadata/1.0.0/schema.json", "items": [{"name": b[0]} for _, b in bms]}
        for p, (name, display, target, hidden) in bms:
            vtype = next(v["visual"]["visualType"] for v in p.visuals if v["name"] == target)
            sv = {"visualType": vtype, "objects": {}}
            if hidden:
                sv["display"] = {"mode": "hidden"}
            files[f"definition/bookmarks/{name}.bookmark.json"] = {
                "$schema": f"{SCHEMA}/bookmark/2.2.0/schema.json", "displayName": display, "name": name,
                "options": {"targetVisualNames": [target], "suppressData": True},
                "explorationState": {"version": "1.3", "activeSection": p.name,
                                     "sections": {p.name: {"visualContainers": {target: {"singleVisual": sv}}}},
                                     "objects": {}}}
    for p in pages:
        files[f"definition/pages/{p.name}/page.json"] = p.to_json()
        for v in p.visuals:
            files[f"definition/pages/{p.name}/visuals/{v['name']}/visual.json"] = v
    texts = {k: json.dumps(v, indent=2, ensure_ascii=False) for k, v in files.items()}

    if out.exists():
        shutil.rmtree(out)
    for path, text in texts.items():
        f = out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return texts


PUSH_CELL = r'''# ==== Push the generated IPL report definition (generated by powerbi/report/make_report.py) ====
import base64, json, zlib
import sempy.fabric as fabric
WS = "b7709c16-4b54-4a2a-adb6-62a082925fca"
RID = "87521205-6dfc-42ee-a124-d515f8ad00a6"
NEW = json.loads(zlib.decompress(base64.b64decode("""__PARTS__""")).decode("utf-8"))
client = fabric.FabricRestClient()
cur = client.post(f"/v1/workspaces/{WS}/reports/{RID}/getDefinition?format=PBIR", lro_wait=True).json()["definition"]["parts"]
keep = [p for p in cur if p["path"] == "definition.pbir" or p["path"].startswith("StaticResources/SharedResources")]
parts = keep + [{"path": k, "payload": base64.b64encode(v.encode("utf-8")).decode(), "payloadType": "InlineBase64"}
                for k, v in NEW.items()]
r = client.post(f"/v1/workspaces/{WS}/reports/{RID}/updateDefinition", json={"definition": {"parts": parts}}, lro_wait=True)
print("status", r.status_code, "parts", len(parts), r.text[:500])
'''


def main():
    pages = build()
    files = write(pages)
    import zlib
    compact = {k: json.dumps(json.loads(v), separators=(",", ":"), ensure_ascii=False) for k, v in files.items()}
    blob = base64.b64encode(zlib.compress(json.dumps(compact).encode("utf-8"), 9)).decode()
    PUSH.write_text(PUSH_CELL.replace("__PARTS__", blob))
    nv = sum(len(p.visuals) for p in pages)
    print(f"{len(pages)} pages, {nv} visuals -> {OUT.relative_to(ROOT)}; push cell {len(blob):,} chars")


if __name__ == "__main__":
    main()
