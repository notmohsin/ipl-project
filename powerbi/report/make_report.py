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

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "IPL Report.Report"
PUSH = ROOT / "powerbi" / "fabric" / "push_report.py"
THEME = ROOT / "powerbi" / "ipl_theme.json"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
W, H = 1280, 720
# Palette (checked for colour-blind separation; yellow marks always carry a label)
NAVY, SLATE, BLUE, SKY, MIST, STEEL = "#0B2545", "#4A5D78", "#2B5C8F", "#4C9BE8", "#A7BBD1", "#7FA6CC"
YELLOW, GOLD, CORAL, BG, WHITE, RAIL2 = "#F9CD05", "#E8A800", "#D1495B", "#E3EFFA", "#FFFFFF", "#163A63"
INK, GREY, CRIMSON = NAVY, SLATE, CORAL
CARD_BG = WHITE
HEAT = ("#FFFBEA", "#F7CB45", "#3F7CC0")     # sequential: cream -> CSK yellow -> blue (light to dark; text stays readable)
DIVERGE = (CORAL, "#F2F5F9", "#4F86C6")           # below / middle / above
FONT = "'Segoe UI', wf_segoe-ui_normal, helvetica, arial, sans-serif"
FONT_B = "'Segoe UI Bold', wf_segoe-ui_bold, helvetica, arial, sans-serif"
FONT_SB = "'Segoe UI Semibold', wf_segoe-ui_semibold, helvetica, arial, sans-serif"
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
          "fact_reviews", "pred_2027", "pred_2027_path", "dim_opponent", "elo_season", "model_scorecard",
          "dim_score_band"}


def title_objs(text, size=12):
    if not text:
        return {"title": [{"properties": {"show": lit(False)}}]}
    t = {"expr": mea(text[1:])} if text.startswith("=") else lit(text)     # "=Measure" -> dynamic title
    return {"title": [{"properties": {"show": lit(True), "text": t, "fontSize": lit(float(size)),
                                      "fontFamily": lit(FONT_SB), "fontColor": color_expr(INK)}}]}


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


def flt_true(field):
    """Categorical filter: a boolean column = TRUE."""
    ent = field["Column"]["Expression"]["SourceRef"]["Entity"]
    return {"name": uid("ftrue", ent, field["Column"]["Property"]), "field": field, "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": ent, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [src_field(field, "t")],
                                                       "Values": [[{"Literal": {"Value": "true"}}]]}}}]}}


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
                 rail=True, size=(W, H), season=True):
        self.name, self.display, self.visuals = name, display, []
        self.hidden, self.size, self.z = hidden, size, 0
        self.filters = []
        if rail:
            self.frame(title, subtitle, so_what, franchise, season)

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
                style = {"fontFamily": st.get("font", FONT), "fontSize": f"{st.get('size', 10)}pt",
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

    def card(self, x, y, w, h, measure, label=None, filters=None, size=24, colour=INK):
        objs = {"labels": [{"properties": {"fontSize": lit(float(size)), "fontFamily": lit(FONT_B),
                                           "color": color_expr(colour)}}],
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

    def matrix(self, x, y, w, h, title, rows, columns, values, filters=None, gradient=None, alt=None, font=9.0,
               sort=None):
        objs = {"columnHeaders": [{"properties": {"fontSize": lit(font)}}],
                "rowHeaders": [{"properties": {"fontSize": lit(font)}}],
                "values": [{"properties": {"fontSize": lit(font)}}],
                "grid": [{"properties": {"rowPadding": lit(1.0), "gridVertical": lit(True), "gridVerticalColor": color_expr(WHITE),
                                         "gridHorizontal": lit(True), "gridHorizontalColor": color_expr(WHITE)}}],
                "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}]}
        if gradient:
            measure, lo, mid, hi = gradient[:4]
            mid_value = gradient[4] if len(gradient) > 4 else None
            rule = {"min": {"color": {"Literal": {"Value": f"'{lo}'"}}},
                    "max": {"color": {"Literal": {"Value": f"'{hi}'"}}},
                    "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}
            key = "linearGradient2"
            if mid:
                rule["mid"] = {"color": {"Literal": {"Value": f"'{mid}'"}}}
                if mid_value is not None:
                    rule["mid"]["value"] = {"Literal": {"Value": f"{float(mid_value)}D"}}
                key = "linearGradient3"
            objs["values"].append({"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
                "Input": mea(measure), "FillRule": {key: rule}}}}}}},
                "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"{M}.{measure}"}})
        q = {"Rows": rows, "Columns": columns or None, "Values": values}
        return self.add("pivotTable", x, y, w, h, query={k: v for k, v in q.items() if v}, objects=objs,
                        title=title, filters=filters, alt=alt or title, sort=sort)

    def slicer(self, x, y, w, h, field, mode, header, single=False, default=None, sync=True):
        objs = {"data": [{"properties": {"mode": lit(mode)}}],
                "header": [{"properties": {"show": lit(True), "text": lit(header), "fontSize": lit(10.0),
                                           "fontFamily": lit(FONT_SB), "fontColor": color_expr(NAVY)}}]}
        if mode == "Dropdown":
            objs["selection"] = [{"properties": {"selectAllCheckboxEnabled": lit(not single),
                                                 "singleSelect": lit(single)}}]
        if default is not None:                      # a saved selection, e.g. CSK
            t, c = field.split(".")
            objs["general"] = [{"properties": {"filter": {"filter": {
                "Version": 2, "From": [{"Name": "s", "Entity": t, "Type": 0}],
                "Where": [{"Condition": {"In": {"Expressions": [src_field(col(t, c), "s")],
                                                "Values": [[{"Literal": {"Value": "'" + default + "'"}}]]}}}]}}}}]
        extra = {"syncGroup": {"groupName": field.split(".")[-1], "fieldChanges": True,
                               "filterChanges": True}} if sync else None
        return self.add("slicer", x, y, w, h, query={"Values": [field]}, objects=objs,
                        vco={"title": [{"properties": {"show": lit(False)}}]}, extra=extra)

    # -- the richer visual types
    def waterfall(self, x, y, w, h, title, category, breakdown, y_, filters=None):
        objs = {"sentimentColors": [{"properties": {"increaseFill": color_expr(GOLD), "decreaseFill": color_expr(CORAL),
                                                    "totalFill": color_expr(BLUE)}}],
                "labels": [{"properties": {"show": lit(True), "fontSize": lit(10.0)}}],
                "legend": [{"properties": {"show": lit(False)}}]}
        return self.add("waterfallChart", x, y, w, h, query={"Category": [category], "Breakdown": [breakdown],
                                                              "Y": [y_]},
                        objects=objs, title=title, filters=filters, alt=title)

    def treemap(self, x, y, w, h, title, group, values, filters=None, colours=None, members=(), base=None):
        objs = {"labels": [{"properties": {"show": lit(True), "fontSize": lit(10.0)}}],
                "categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(10.0)}}],
                "legend": [{"properties": {"show": lit(False)}}],
                "dataPoint": series_colors(group, {**{m: base or STEEL for m in members}, **(colours or {})})}
        return self.add("treemap", x, y, w, h, query={"Group": [group], "Values": [values]}, objects=objs,
                        title=title, filters=filters, alt=title)

    def funnel(self, x, y, w, h, title, category, y_, filters=None):
        objs = {"dataPoint": [{"properties": {"fill": color_expr(GOLD)}}],
                "labels": [{"properties": {"show": lit(True), "fontSize": lit(12.0), "color": color_expr(NAVY)}}],
                "percentBarLabel": [{"properties": {"show": lit(False)}}]}
        return self.add("funnel", x, y, w, h, query={"Category": [category], "Y": [y_]}, objects=objs,
                        title=title, filters=filters, alt="Funnel of a team's simulated path to the 2027 title")

    def gauge(self, x, y, w, h, title, measure):
        objs = {"axis": [{"properties": {"min": lit(0.0), "max": lit(1.0), "target": lit(0.5)}}],
                "dataPoint": [{"properties": {"fill": color_expr(GOLD), "target": color_expr(NAVY)}}],
                "calloutValue": [{"properties": {"fontSize": lit(28.0), "color": color_expr(NAVY)}}]}
        return self.add("gauge", x, y, w, h, query={"Y": [measure]}, objects=objs, title=title,
                        alt="Gauge: team A's Elo win chance against team B")

    def decomp(self, x, y, w, h, title, analyze, explain_by, filters=None):
        return self.add("decompositionTreeVisual", x, y, w, h,
                        query={"Analyze": [analyze], "ExplainBy": explain_by},
                        title=title, filters=filters, alt=title)

    def no_filter(self, source, targets):
        """Edit interactions: `source` does not filter `targets` (visual containers)."""
        self.interactions = getattr(self, "interactions", []) + [
            {"source": source["name"], "target": t["name"], "type": "NoFilter"} for t in targets]

    # -- page frame
    def frame(self, title, subtitle, so_what, franchise, season=True):
        # navy rail with the report name, page buttons, slicers and the "So what?" card
        self.text(0, 0, 192, 720, [[("IPL", {"font": FONT_B, "size": 22, "color": YELLOW})],
                                   [("2008–2026 · the scoring story", {"size": 9, "color": "#C9DCEF"})]],
                  bg=NAVY)
        self.add("pageNavigator", 10, 74, 172, 330,
                 objects={"layout": [{"properties": {"orientation": lit(1.0)}}],
                          "pages": [{"properties": {"showHiddenPages": lit(False), "showTooltipPages": lit(False)}}],
                          "text": [{"properties": {"fontSize": lit(10.0), "fontFamily": lit(FONT_SB),
                                                   "fontColor": color_expr(WHITE)}},
                                   {"properties": {"fontColor": color_expr(WHITE)}, "selector": {"id": "default"}},
                                   {"properties": {"fontColor": color_expr(NAVY)}, "selector": {"id": "selected"}}],
                          "fill": [{"properties": {"fillColor": color_expr(RAIL2)}},
                                   {"properties": {"fillColor": color_expr(RAIL2)}, "selector": {"id": "default"}},
                                   {"properties": {"fillColor": color_expr(YELLOW)}, "selector": {"id": "selected"}}],
                          "outline": [{"properties": {"show": lit(False)}}]},
                 vco={"title": [{"properties": {"show": lit(False)}}]})
        if season:
            self.slicer(10, 414, 172, 86, "dim_season.season_year", "Between", "Season")
        if franchise:
            self.slicer(10, 508, 172, 64, "dim_team.Franchise", "Dropdown", "Franchise (batting side)")
        if so_what:
            self.text(10, 582, 172, 130, [[("So what?", {"font": FONT_B, "size": 11, "color": NAVY})],
                                          [(so_what, {"size": 9, "color": NAVY})]], bg=YELLOW)
        # header: finding as title, yellow rule, one-line subtitle
        self.text(204, 4, 1066, 44, [[(title, {"font": FONT_B, "size": 19, "color": NAVY})]])
        self.text(212, 48, 64, 6, [[("", {})]], bg=YELLOW)
        self.text(204, 54, 1066, 30, [[(subtitle, {"size": 10, "color": SLATE})]])

    def back_button(self, x=10, y=10, w=120, h=40):
        return self.add("actionButton", x, y, w, h,
                        objects={"icon": [{"properties": {"shapeType": lit("back")}, "selector": {"id": "default"}}],
                                 "text": [{"properties": {"show": lit(True)}},
                                          {"properties": {"text": lit("← Back"), "fontColor": color_expr(INK)},
                                           "selector": {"id": "default"}}],
                                 "fill": [{"properties": {"show": lit(True)}},
                                          {"properties": {"fillColor": color_expr(YELLOW)}, "selector": {"id": "default"}}]},
                        vco={"visualLink": [{"properties": {"show": lit(True), "type": lit("Back")}}],
                             "title": [{"properties": {"show": lit(False)}}]})

    def bookmark_button(self, x, y, w, h, text, bookmark):
        return self.add("actionButton", x, y, w, h,
                        objects={"text": [{"properties": {"show": lit(True)}},
                                          {"properties": {"text": lit(text), "fontSize": lit(9.0),
                                                          "fontColor": color_expr(INK)}, "selector": {"id": "default"}}],
                                 "fill": [{"properties": {"show": lit(True)}},
                                          {"properties": {"fillColor": color_expr(YELLOW)}, "selector": {"id": "default"}}],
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
        if getattr(self, "interactions", None):
            page["visualInteractions"] = self.interactions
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


ERA_COLOURS = {"2008–17": MIST, "2018–22": BLUE, "2023–26 Impact Player": GOLD}
FRANCHISES = ["Chennai Super Kings", "Deccan Chargers", "Delhi Capitals", "Gujarat Lions", "Gujarat Titans",
              "Kochi Tuskers Kerala", "Kolkata Knight Riders", "Lucknow Super Giants", "Mumbai Indians",
              "Pune Warriors India", "Punjab Kings", "Rajasthan Royals", "Rising Pune Supergiant",
              "Royal Challengers Bengaluru", "Sunrisers Hyderabad"]
WICKET_KINDS = ["caught", "caught and bowled", "bowled", "lbw", "stumped", "hit wicket", "run out",
                "obstructing the field", "retired out", "retired hurt"]
TT = "tt_season"


def tooltip_ref():
    return {"visualTooltip": [{"properties": {"type": lit("Canvas"), "section": lit(TT)}}]}


# ----------------------------------------------------------------------------- the report
def measure_colours(mapping):
    """dataPoint fill per measure (a 100% stacked column with several measures)."""
    return [{"properties": {"fill": color_expr(c)}, "selector": {"metadata": f"{M}.{m}"}} for m, c in mapping.items()]


def build() -> list[Page]:
    pages = []
    X0, Y0, CW, BOTTOM = 204, 88, 1064, 712          # content area: x 204-1268, y 88-712
    era_fill = {"dataPoint": series_colors("dim_season.era_group", ERA_COLOURS)}
    gold_era = {"dataPoint": [{"properties": {"fill": {"solid": {"color": {"expr": mea("Era Colour")}}}},
                               "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]}
    cat_axis = {"categoryAxis": [{"properties": {"axisType": lit("Categorical")}}]}
    legend_top = {"legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]}
    yr23 = flt_compare(col("dim_season", "season_year"), 2, "2023L")
    yr18 = flt_compare(col("dim_season", "season_year"), 2, "2018L")
    active = flt_in(col("dim_team", "status"), ["Active"])
    heat = lambda m: (m, *HEAT)                       # noqa: E731
    head = {"font": FONT_B, "size": 12, "color": NAVY}

    # 1 Overview -------------------------------------------------------------------------
    p = Page("p1_overview", "1 Overview",
             "IPL scoring crept for 15 seasons, then jumped: run rate 8.5 → 9.9 since 2022",
             "Every ball of every IPL match, 2008–2026 (1,243 matches, 295,732 deliveries). Super overs excluded. "
             "Hover a season for its numbers.",
             so_what="Scoring has changed faster since 2023 than in the previous 15 seasons combined. "
                     "Plans built on pre-2023 par scores are out of date.", franchise=True)
    kpis = [("Matches (balls)", "Matches"), ("Seasons", None), ("Total Runs", "Runs"), ("Sixes", None),
            ("Run Rate", "Runs per over"), ("Avg First Innings Total", "Avg 1st-innings total")]
    for i, (m, lab) in enumerate(kpis):
        p.card(X0 + i * 179, Y0, 169, 80, m, lab)
    p.matrix(X0, Y0 + 92, 640, 532,
             "Runs per over, every season × every over. The colour climbs into the first overs: over 1 cost 6.1 in "
             "2023, 9.0 in 2026",
             rows=["dim_season.season_year"], columns=["dim_phase.Over"], values=[("Runs per Over", "Runs/over")],
             gradient=heat("Runs per Over"), font=7.0,
             alt="Heatmap of run rate by season (rows) and over number (columns)")
    p.chart("clusteredColumnChart", X0 + 652, Y0 + 92, 412, 256,
            "First innings reaching 200: 15% (2018–22) → 52% (2026). Yellow = Impact Player seasons",
            category="dim_season.season_year", y_=["200+ Innings %"], objects=gold_era,
            vco=tooltip_ref())
    p.chart("hundredPercentStackedColumnChart", X0 + 652, Y0 + 360, 412, 264,
            "Where the runs come from: sixes were 21% of runs in 2008, 31% in 2026",
            category="dim_season.season_year",
            y_=[("Runs Run", "Run (1s, 2s, 3s)"), ("Runs from Fours", "Fours"), ("Runs from Sixes", "Sixes"),
                ("Runs from Extras", "Extras")],
            objects={**cat_axis, **legend_top,
                     "dataPoint": measure_colours({"Runs Run": MIST, "Runs from Fours": BLUE,
                                                   "Runs from Sixes": GOLD, "Runs from Extras": "#D5DEE8"})})
    pages.append(p)

    # 2 Scoring depth --------------------------------------------------------------------
    p = Page("p2_scoring", "2 Scoring depth",
             "The whole distribution moved: one first innings in five now passes 220",
             "Comparable first innings only (no-result, rain-rule and reduced-overs matches out). "
             "Powerplay = overs 1–6, middle = 7–15, death = 16–20.",
             so_what="A 'good' total is a moving target. The extra runs come early: buy and pick top-order hitters "
                     "for the powerplay.", franchise=True)
    p.chart("clusteredColumnChart", X0, Y0, 526, 306,
            "First-innings totals by band: 220+ went from 3% of innings (2018–22) to 20% (2023–26)",
            category="dim_score_band.Score Band", y_=["First Innings in Band %"], series="dim_season.era_group",
            labels=True, objects={**legend_top, **era_fill},
            alt="Histogram of first-innings totals by score band, one bar per era")
    p.waterfall(X0 + 538, Y0, 526, 306,
                "Bridge: 168 (2018–22) → 190 (2023–26) runs a first innings. Powerplay +9.6, middle +8.9, death +3.6",
                category="dim_season.era_group", breakdown="dim_phase.Phase", y_="First Innings Runs per Match",
                filters=[yr18])
    p.chart("clusteredColumnChart", X0, Y0 + 318, 526, 306,
            "Per over, every phase rose; the powerplay most (+1.5), the death least (+0.8)",
            category="dim_phase.Phase", y_=["Run Rate"], series="dim_season.era_group", labels=True,
            objects={**legend_top, **era_fill})
    p.chart("clusteredColumnChart", X0 + 538, Y0 + 318, 526, 306,
            "Sixes per match: 14.4 (2022) → 19.3 (2026)",
            category="dim_season.season_year", y_=["Sixes per Match"], objects={**gold_era, **cat_axis},
            vco=tooltip_ref())
    pages.append(p)

    # 3 Impact Player era ----------------------------------------------------------------
    p = Page("p3_impact", "3 Impact Player era",
             "Totals now run ~20 runs above the pre-2023 trend",
             "Dashed line: a straight line fitted to 2008–2022 average first-innings totals (LINESTX), projected "
             "forward. The gap is the Impact Player era's extra scoring.",
             so_what="The extra batter lets the top order attack without collapse risk. Value top-order strike "
                     "rate over 'anchors'.")
    p.chart("lineChart", X0, Y0, 640, 306,
            "Average first-innings total vs the pre-2023 trend: the gap opens in 2023 and reaches +22.7 in 2026",
            category="dim_season.season_year", y_=["Avg First Innings Total", "Pre-2023 Trend Forecast"],
            objects={"lineStyles": [{"properties": {"strokeWidth": lit(3.0), "showMarker": lit(True)}},
                                    {"properties": {"strokeWidth": lit(2.0), "lineStyle": lit("dashed"),
                                                    "showMarker": lit(False)},
                                     "selector": {"metadata": f"{M}.Pre-2023 Trend Forecast"}}],
                     "dataPoint": [{"properties": {"fill": color_expr(GOLD)},
                                    "selector": {"metadata": f"{M}.Avg First Innings Total"}},
                                   {"properties": {"fill": color_expr(STEEL)},
                                    "selector": {"metadata": f"{M}.Pre-2023 Trend Forecast"}}],
                     **cat_axis, **legend_top},
            filters=[flt_compare(col("dim_season", "season_year"), 2, "2008L")], vco=tooltip_ref())
    p.card(X0 + 652, Y0, 200, 96, "Above Trend", "Runs above trend, 2026", colour=BLUE,
           filters=[flt_compare(col("dim_season", "season_year"), 0, "2026L")])
    p.card(X0 + 862, Y0, 202, 96, "200+ Innings %", "First innings at 200+, 2026", colour=BLUE,
           filters=[flt_compare(col("dim_season", "season_year"), 0, "2026L")])
    p.text(X0 + 652, Y0 + 108, 412, 198, [
        [("The complicating insight", {"font": FONT_B, "size": 12, "color": CORAL})],
        "Death overs moved least (+0.8 runs an over). Aggression moved earlier in the innings.",
        "Other changes also arrived in 2023–24 (flatter pitches, power-hitting squads, two bouncers an over), "
        "so this is a break in the trend, not proof of cause.",
    ], bg=WHITE)
    p.matrix(X0, Y0 + 318, 640, 306,
             "Strike rate by batting position and season: since 2023 the top three strike at 153–157",
             rows=["dim_batting_position.batting_position"], columns=["dim_season.season_year"],
             values=["Strike Rate"], filters=[yr18], gradient=heat("Strike Rate"),
             alt="Heatmap of strike rate by batting position (rows) and season (columns)")
    p.treemap(X0 + 652, Y0 + 318, 412, 306, "557 impact substitutions since 2023, by franchise",
              group="dim_team.Franchise", values="Impact Sub Appearances", filters=[yr23], members=FRANCHISES)
    pages.append(p)

    # 4 Toss and chasing -----------------------------------------------------------------
    p = Page("p4_toss", "4 Toss & chasing",
             "The toss is a coin flip, and 200 is no longer a safe total",
             "Toss winners win 51.4% of 1,234 decided matches (±2.8 points). Chasing won 54.2% overall, "
             "52.5% since 2023 (±5.8). Use the Help button for how to read the page.",
             so_what="'Field first' is a habit, not an edge. And raise the target: 200–219 is now chased down "
                     "2 times in 5.")
    p.chart("clusteredColumnChart", X0, Y0, 640, 306,
            "Chasing side's win % by first-innings total: chases of 200–219 won 16% (2018–22) and 40% (2023–26)",
            category="dim_score_band.Score Band", y_=["Chase Win % by Band"], series="dim_season.era_group",
            labels=True, filters=[yr18], objects={**legend_top, **era_fill, **ref_line("y1", 0.5, "50%")},
            alt="Chase success by first-innings score band, by era")
    toss = p.chart("clusteredColumnChart", X0 + 652, Y0, 412, 306,
                   "Toss winners win about half the time, season after season",
                   category="dim_season.season_year", y_=["Toss Winner Win %"],
                   objects={"dataPoint": [{"properties": {"fill": color_expr(STEEL)}}],
                            **ref_line("y1", 0.5, "Coin flip (50%)")})
    p.chart("hundredPercentStackedColumnChart", X0, Y0 + 318, 640, 306,
            "The captain's call after winning the toss: field first 77% of the time since 2016",
            category="dim_season.season_year", y_=["Matches"], series="dim_match.toss_decision",
            objects={**cat_axis, **legend_top,
                     "dataPoint": series_colors("dim_match.toss_decision", {"field": BLUE, "bat": GOLD})})
    p.add("keyDriversVisual", X0 + 652, Y0 + 318, 412, 306,
          query={"Target": ["dim_match.chasing_won"],
                 "ExplainBy": ["dim_match.toss_decision", "dim_season.era_group", "dim_match.stage"]},
          objects={"keyDrivers": [{"properties": {"targetValue": lit(True)}}]},
          title="AI check (Key influencers): toss call, era and stage do not significantly change chase success",
          alt="Key influencers visual explaining whether the chasing team won")
    help_box = p.text(X0 + 652, Y0, 412, 306, [
        [("How to read this page", {"font": FONT_B, "size": 12})],
        "Top left: for each first-innings total, how often the side batting second won. The jump in the "
        "yellow bars is the Impact Player era making big totals chaseable.",
        "Top right: if winning the toss helped, bars would sit clearly above the dashed 50% line. They do not.",
        "Bottom right: Power BI's AI visual tests which factors raise the chance that the chasing side wins.",
    ], bg=WHITE, border=GOLD)
    help_box["isHidden"] = True
    p.bookmarks = [("bm_help_on", "Help on", help_box["name"], False),
                   ("bm_help_off", "Help off", help_box["name"], True)]
    p.bookmark_button(10, 512, 82, 34, "Help", "bm_help_on")
    p.bookmark_button(100, 512, 82, 34, "Hide help", "bm_help_off")
    pages.append(p)

    # 5 Venues ---------------------------------------------------------------------------
    p = Page("p5_venues", "5 Venues",
             "Since 2023, par is 173 at Chepauk and 197 at Eden Gardens",
             "Bars: average first-innings total since 2023 (12+ matches). Scatter and heatmap: 20+ matches, all "
             "seasons in the slicer. Jaipur is the most chase-friendly ground (65.7%).",
             so_what="Set targets and team balance per ground: a 180 is above par in Chennai and below par "
                     "in Kolkata.")
    m20 = flt_compare(mea("Matches"), 2, "20L")
    p.chart("clusteredBarChart", X0, Y0, 380, 624, "Par score by ground, 2023–26",
            category="dim_venue.Venue", y_=["Avg First Innings Total"], labels=True,
            sort=("Avg First Innings Total", "Descending"),
            filters=[yr23, flt_compare(mea("Matches"), 2, "12L")],
            objects={"dataPoint": [{"properties": {"fill": color_expr(GOLD)}}]})
    p.scatter(X0 + 392, Y0, 672, 306,
              "Ground personality (bubble = matches): right = high-scoring, up = chase-friendly. "
              "Lines: league par and 50%",
              details="dim_venue.Venue", x_="Avg First Innings Total", y_="Chasing Win %", size="Matches",
              filters=[m20], lines=[ref_line("y", 0.5, "Chase wins half", SLATE),
                                    ref_line("x", "League Avg First Innings", "League par", SLATE)])
    p.matrix(X0 + 392, Y0 + 318, 672, 306,
             "Run rate by ground and phase: where each phase is cheapest and dearest (darker = more runs)",
             rows=["dim_venue.Venue"], columns=["dim_phase.Phase"], values=["Run Rate"],
             filters=[m20], gradient=heat("Run Rate"))
    pages.append(p)

    # 6 Teams ----------------------------------------------------------------------------
    p = Page("p6_teams", "6 Teams",
             "5 titles each for CSK and MI; the rest of the table reshuffles every season",
             "Win % excludes no-results. Right-click a franchise → Drill through → Team detail. "
             "The head-to-head grid uses a second copy of the franchise list (dim_opponent) with TREATAS.",
             so_what="Consistency wins titles: CSK and MI reached the playoffs in 12 and 11 seasons. "
                     "GT (61% since 2022) show it can be bought fast.",
             franchise=True)
    team_cols = {"Chennai Super Kings": GOLD, "Mumbai Indians": BLUE}
    others = {f: "#C5D3E3" for f in ["Delhi Capitals", "Gujarat Titans", "Kolkata Knight Riders",
                                     "Lucknow Super Giants", "Punjab Kings", "Rajasthan Royals",
                                     "Royal Challengers Bengaluru", "Sunrisers Hyderabad"]}
    p.chart("ribbonChart", X0, Y0, CW, 306,
            "Wins per season, ranked (the higher ribbon won more). CSK (yellow) and MI (blue) against the field",
            category="dim_season.season_year", y_=["Wins"], series="dim_team.Franchise", filters=[active],
            objects={**cat_axis, "legend": [{"properties": {"show": lit(False)}}],
                     "dataPoint": series_colors("dim_team.Franchise", {**others, **team_cols})},
            alt="Ribbon chart of wins per season for the ten current franchises")
    p.matrix(X0, Y0 + 318, 640, 306,
             "Head to head (8+ meetings): row team's win % against the column team. Blue = row team leads",
             rows=["dim_team.short_code"], columns=["dim_opponent.Opponent Short"], values=["H2H Win %"],
             filters=[active], gradient=("H2H Win %", *DIVERGE, 0.5),
             alt="Head-to-head win percentage grid between current franchises")
    p.treemap(X0 + 652, Y0 + 318, 412, 306, "19 titles: CSK 5, MI 5, KKR 3, RCB 2",
              group="dim_team.Franchise", values="Titles", filters=[flt_compare(mea("Titles"), 1, "0L")],
              members=FRANCHISES, base=MIST, colours=team_cols)
    pages.append(p)

    # 7 Players --------------------------------------------------------------------------
    p = Page("p7_players", "7 Players",
             "Since 2023 the death over costs 10.7; Bumrah's costs 7.1",
             "All panels: 2023–26 unless the slicer says otherwise. Right-click a player → Drill through → "
             "Player profile.",
             so_what="A bowler who saves ~3.5 runs an over at the death is worth ~7 runs a match: "
                     "the scarcest asset in the auction.")
    p.scatter(X0, Y0, 640, 306,
              "Batters since 2023 (500+ balls): top right = fast AND reliable. Lines = league strike rate and average",
              details="dim_player.player_name", x_="Strike Rate", y_="Batting Average", size="Batter Runs",
              filters=[yr23, flt_compare(mea("Balls Faced"), 2, "500L")],
              lines=[ref_line("x", "League Strike Rate", "League SR", SLATE),
                     ref_line("y", "League Batting Average", "League avg", SLATE)])
    death = [flt_in(col("dim_phase", "Phase"), ["Death"]), yr23, flt_compare(mea("Balls Bowled"), 2, "200L")]
    p.scatter(X0 + 652, Y0, 412, 306, "Death overs 2023–26 (200+ balls): economy vs balls per wicket",
              details="dim_player.player_name", x_="Economy", y_="Bowling Strike Rate", filters=death,
              lines=[ref_line("x", "League Economy", "League 10.70", CORAL)])
    p.matrix(X0, Y0 + 318, 526, 306,
             "Economy by phase, top 12 wicket-takers since 2023 (darker = more expensive)",
             rows=["dim_player.player_name"], columns=["dim_phase.Phase"], values=["Economy"],
             filters=[yr23, flt_topn(col("dim_player", "player_name"), "Bowler Wickets", 12)],
             gradient=heat("Economy"))
    p.decomp(X0 + 538, Y0 + 318, 526, 306,
             "Explore: where the 2023–26 runs came from (click + to split by phase, order, team, batter)",
             analyze="Batter Runs",
             explain_by=["dim_phase.Phase", "dim_batting_position.position_group", "dim_team.Franchise",
                         "dim_player.player_name"], filters=[yr23])
    pages.append(p)

    # 8 Data & model ---------------------------------------------------------------------
    p = Page("p8_data", "8 Data & model",
             "Where the numbers come from, and what was left out",
             "Source: Cricsheet (cricsheet.org), ODC-By licence. 1,243 matches, 2008–2026, downloaded 25 Nov 2026.")
    for i, (m, lab) in enumerate([("No-Result Matches", "No result"), ("DLS Matches", "Rain rule (DLS)"),
                                  ("Reduced-Overs Matches", "Reduced overs"), ("Tied Matches", "Tied"),
                                  ("Super Over Matches", "Super over")]):
        p.card(X0 + i * 215, Y0, 205, 84, m, lab)
    p.text(X0, Y0 + 96, 526, 528, [
        [("The pipeline, in four steps", head)],
        "1. Cricsheet JSON: one nested file per match (match → innings → overs → deliveries → wickets).",
        "2. Python flattens it into tables, gives every player a registry ID and flags each ball "
        "(legal, four, six, dot, bowler wicket). 22 automated tests check it against real scorecards.",
        "3. Power Query cleans: franchise renames (19 names → 15 franchises), venue renames (41 → 36 grounds), "
        "season year from the first match date, phases, the 'League' stage label.",
        "4. Star schema: fact_deliveries (one row per ball) with role-playing dimensions for team and player; "
        "inactive relationships switched on with USERELATIONSHIP. Two disconnected tables (score bands, "
        "opponents) are read inside measures.",
        "",
        [("What was excluded, and where", head)],
        "Nothing was deleted. Super overs are left out of rates; no-results out of win and toss figures; "
        "DLS and reduced-overs matches out of totals. Each is a flag filtered inside the measure.",
        "",
        [("Checked", head)],
        "Every measure was compared with independent pandas numbers in a notebook check.",
    ], bg=WHITE)
    p.chart("clusteredColumnChart", X0 + 538, Y0 + 96, 526, 300,
            "Matches by calendar month: April–May, except 2020 (Sep–Nov, in the UAE)",
            category="dim_date.Month", y_=["Matches"], labels=True,
            objects={"dataPoint": [{"properties": {"fill": color_expr(BLUE)}}]})
    p.treemap(X0 + 538, Y0 + 408, 526, 216, "How batters were dismissed (all seasons)",
              group="dim_wicket_kind.wicket_kind", values="Dismissals", members=WICKET_KINDS,
              colours={"caught": BLUE, "bowled": GOLD})
    pages.append(p)

    # 9 Power rankings -------------------------------------------------------------------
    summary = json.loads((ROOT / "data" / "export" / "model_extras_summary.json").read_text())
    test = summary["test_2022_2026"]
    p = Page("p9_power", "9 Power rankings",
             "No team stays on top, and since 2022 nothing beats a coin flip at picking winners",
             f"Elo ratings: every team starts at 1500 and gains or loses points after each match (K = {summary['k']}, "
             f"tuned on 2009–21). Tested on 2022–26 ({test['matches']} matches) it picked "
             f"{test['accuracy']:.1%} of winners.",
             so_what="Past results barely predict the next match. Judge decisions by process (matchups, venue, "
                     "phase plans), not last season's table.", season=False)
    p.matrix(X0, Y0, 640, 624,
             "Elo rating at each season's end (1500 = average; blue = stronger, coral = weaker)",
             rows=["pred_2027.Short"], columns=["elo_season.season_year"], values=["Elo Rating"],
             gradient=("Elo Rating", *DIVERGE, 1500), font=7.0,
             filters=[flt_true(col("elo_season", "Active 2027"))],
             alt="Heatmap of season-end Elo rating by franchise and season")
    p.chart("clusteredBarChart", X0 + 652, Y0, 412, 360,
            "2022–26: how often each simple rule picked the winner. Every one sits within noise of 50%",
            category="model_scorecard.Predictor", y_=["Picks Winner %"], labels=True,
            objects={"dataPoint": [{"properties": {"fill": color_expr(STEEL)}}],
                     **ref_line("y1", 0.5, "Coin flip")},
            sort=("model_scorecard.Predictor", "Ascending"))
    p.text(X0 + 652, Y0 + 372, 412, 252, [
        [("How the ratings work", head)],
        "After each match: new rating = old + K × (result − expected), where expected = "
        "1 / (1 + 10^((opponent − own) / 400)). Between seasons ratings drift back towards 1500.",
        f"Tuned on 2009–21, scored on 2022–26: log-loss {test['log_loss']:.3f} vs {np.log(2):.3f} for a coin flip. "
        "Squad strength from player ratings, last season's record and home ground did no better.",
        [("Why it matters", {"font": FONT_B, "size": 11, "color": CORAL})],
        "IPL auctions reshuffle squads and T20 margins are thin, so form does not carry over.",
    ], bg=WHITE)
    pages.append(p)

    # 10 Forecast 2027 -------------------------------------------------------------------
    fav = summary["favourite"]
    p = Page("p10_forecast", "10 Forecast 2027",
             f"IPL 2027: RCB are narrow favourites ({fav['Title %']:.1%}), but the title is anyone's",
             "20,000 simulated seasons on the 2026 fixtures from end-of-2026 Elo ratings. "
             "Results only: no squads, auctions or injuries.",
             so_what="The favourite wins only about one simulated season in six. Distrust any confident IPL "
                     "prediction, this one included.", season=False)
    champ = p.card(X0, Y0, 340, 84, "Predicted Champion", "Most likely champion", size=17)
    odds = p.card(X0, Y0 + 92, 165, 84, "Champion Title Odds", "Favourite's title odds")
    p.card(X0 + 175, Y0 + 92, 165, 84, "Playoff Odds", "Selected team: playoffs", colour=BLUE)
    p.funnel(X0, Y0 + 188, 340, 436, "=Path Title", category="pred_2027_path.Stage", y_="Stage Probability")
    bars = p.chart("clusteredBarChart", X0 + 352, Y0, 400, 380,
                   "Title odds, 2027 (yellow = favourite)", category="pred_2027.Franchise",
                   y_=["Title Odds"], labels=True, sort=("Title Odds", "Descending"),
                   objects={"dataPoint": [{"properties": {"fill": {"solid": {"color": {"expr": mea("Forecast Colour")}}}},
                                           "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}],
                            **ref_line("y1", 0.1, "10% each", SLATE)})
    grid = p.matrix(X0 + 352, Y0 + 392, 400, 232, "Odds by stage, all ten teams",
                    rows=["pred_2027.Short"], columns=["pred_2027_path.Stage"], values=["Stage Probability"],
                    gradient=heat("Stage Probability"), font=8.0)
    a = p.slicer(X0 + 764, Y0, 300, 64, "pred_2027.Franchise", "Dropdown", "Match predictor: team A",
                 single=True, default="Chennai Super Kings", sync=False)
    b = p.slicer(X0 + 764, Y0 + 72, 300, 64, "dim_opponent.Opponent", "Dropdown", "Team B",
                 single=True, default="Mumbai Indians", sync=False)
    g = p.gauge(X0 + 764, Y0 + 144, 300, 236, "=Matchup Label", "Team A Win Probability")
    p.text(X0 + 764, Y0 + 392, 300, 232, [
        [("How to use it", head)],
        "Pick team A and team B: the gauge shows A's chance from the two Elo ratings. The funnel on the left "
        "follows team A.",
        [("Honest caveat", {"font": FONT_B, "size": 11, "color": CORAL})],
        "The ratings are close together, so every match-up lands between 43% and 57%. That is the finding: "
        "in the IPL, the gap between teams is small next to luck.",
    ], bg=WHITE)
    p.no_filter(a, [bars, grid, champ, odds])
    p.no_filter(b, [bars, grid, champ, odds])
    pages.append(p)

    # Team detail (drill-through, hidden) ---------------------------------------------------
    p = Page("dt_team", "Team detail", "Team detail", "Drilled through from Teams. Batting = this team's innings; "
             "conceded = innings against it.", hidden=True)
    p.drillthrough("dim_team.Franchise")
    p.back_button(10, 520, 172, 36)
    p.card(X0, Y0, 340, 84, "Selected Franchise", "Franchise", size=17)
    p.card(X0 + 350, Y0, 170, 84, "Titles")
    p.card(X0 + 530, Y0, 170, 84, "Win %")
    p.card(X0 + 710, Y0, 172, 84, "Run Rate", "Run rate (batting)")
    p.card(X0 + 892, Y0, 172, 84, "Run Rate Conceded", "Run rate conceded")
    p.chart("clusteredColumnChart", X0, Y0 + 96, CW, 260, "Win % by season (yellow = Impact Player seasons)",
            category="dim_season.season_year", y_=["Win %"], labels=True, objects={**gold_era, **cat_axis})
    p.chart("clusteredColumnChart", X0, Y0 + 368, CW, 256, "Run rate scored vs conceded, by phase",
            category="dim_phase.Phase", y_=["Run Rate", "Run Rate Conceded"], labels=True,
            objects={**legend_top, "dataPoint": measure_colours({"Run Rate": BLUE, "Run Rate Conceded": CORAL})})
    pages.append(p)

    # Player profile (drill-through, hidden) ------------------------------------------------
    p = Page("dt_player", "Player profile", "Player profile", "Drilled through from Players. Batting uses the "
             "batter link; bowling switches to the bowler link with USERELATIONSHIP.", hidden=True)
    p.drillthrough("dim_player.player_name")
    p.back_button(10, 520, 172, 36)
    p.card(X0, Y0, 300, 84, "Selected Player", "Player", size=17)
    for i, (m, lab) in enumerate([("Batter Runs", "Runs"), ("Strike Rate", None), ("Batting Average", None),
                                  ("Bowler Wickets", "Wickets"), ("Economy", None)]):
        p.card(X0 + 310 + i * 151, Y0, 143, 84, m, lab)
    p.chart("clusteredColumnChart", X0, Y0 + 96, CW, 260, "Runs by season (yellow = Impact Player seasons)",
            category="dim_season.season_year", y_=["Batter Runs"], labels=True,
            objects={**gold_era, **cat_axis})
    p.chart("clusteredColumnChart", X0, Y0 + 368, 526, 256, "Strike rate by phase",
            category="dim_phase.Phase", y_=["Strike Rate"], labels=True,
            objects={"dataPoint": [{"properties": {"fill": color_expr(BLUE)}}]})
    p.chart("clusteredColumnChart", X0 + 538, Y0 + 368, 526, 256, "Economy by phase (as a bowler)",
            category="dim_phase.Phase", y_=["Economy"], labels=True,
            objects={"dataPoint": [{"properties": {"fill": color_expr(CORAL)}}]})
    pages.append(p)

    # Season tooltip (hidden, tooltip-sized) ------------------------------------------------
    p = Page(TT, "Season tooltip", "", "", rail=False, hidden=True, size=(320, 240))
    p.binding = {"name": uid("pb", TT), "type": "Tooltip"}
    p.card(8, 8, 148, 108, "Run Rate", "Run rate", size=20)
    p.card(164, 8, 148, 108, "Avg First Innings Total", "Avg 1st-innings total", size=20)
    p.card(8, 124, 148, 108, "200+ Innings %", "200+ first innings", size=20, colour=GOLD)
    p.card(164, 124, 148, 108, "Sixes per Match", "Sixes per match", size=20)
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
# Creates "__NAME__" (bound to the same model as the verified "IPL Report") or updates it in place.
import base64, json, zlib
import sempy.fabric as fabric
WS = "b7709c16-4b54-4a2a-adb6-62a082925fca"
SOURCE = "87521205-6dfc-42ee-a124-d515f8ad00a6"          # the verified report: only its model binding is reused
NAME = "__NAME__"
NEW = json.loads(zlib.decompress(base64.b64decode("""__PARTS__""")).decode("utf-8"))
client = fabric.FabricRestClient()
src = client.post(f"/v1/workspaces/{WS}/reports/{SOURCE}/getDefinition?format=PBIR", lro_wait=True).json()["definition"]["parts"]
keep = [p for p in src if p["path"] == "definition.pbir" or p["path"].startswith("StaticResources/SharedResources")]
parts = keep + [{"path": k, "payload": base64.b64encode(v.encode("utf-8")).decode(), "payloadType": "InlineBase64"}
                for k, v in NEW.items()]
found = [r for r in client.get(f"/v1/workspaces/{WS}/reports").json()["value"] if r["displayName"] == NAME]
if found:
    rid = found[0]["id"]
    r = client.post(f"/v1/workspaces/{WS}/reports/{rid}/updateDefinition", json={"definition": {"parts": parts}}, lro_wait=True)
else:
    r = client.post(f"/v1/workspaces/{WS}/reports", json={"displayName": NAME, "definition": {"parts": parts}}, lro_wait=True)
    rid = [x for x in client.get(f"/v1/workspaces/{WS}/reports").json()["value"] if x["displayName"] == NAME][0]["id"]
print("status", r.status_code, "parts", len(parts), r.text[:300])
print(f"https://app.powerbi.com/groups/{WS}/reports/{rid}")
'''



def main():
    pages = build()
    files = write(pages)
    import zlib
    compact = {k: json.dumps(json.loads(v), separators=(",", ":"), ensure_ascii=False) for k, v in files.items()}
    blob = base64.b64encode(zlib.compress(json.dumps(compact).encode("utf-8"), 9)).decode()
    PUSH.write_text(PUSH_CELL.replace("__PARTS__", blob).replace("__NAME__", "IPL Report v2"))
    nv = sum(len(p.visuals) for p in pages)
    print(f"{len(pages)} pages, {nv} visuals -> {OUT.relative_to(ROOT)}; push cell {len(blob):,} chars")


if __name__ == "__main__":
    main()
