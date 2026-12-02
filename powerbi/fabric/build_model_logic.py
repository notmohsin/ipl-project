# ==== Cell B: IPL Model builder. Run after cell A (build_model.py) in the same notebook. ====
# Creates/updates the Direct Lake semantic model "IPL Model" over the lakehouse tables:
# relationships (PLAN.md C4), all measures, sort-by columns, hidden keys; then checks.
import time, traceback
try:
    LAKEHOUSE = notebookutils.runtime.context.get("defaultLakehouseName") or "ipl_lakehousee"
except NameError:                       # not injected straight after %pip restarts the kernel
    LAKEHOUSE = "ipl_lakehousee"
import sempy.fabric as fabric
import sempy_labs as labs
from sempy_labs.tom import connect_semantic_model


def step(name, fn):
    try:
        r = fn()
        print("OK  ", name, "" if r is None else r)
        return r
    except Exception as e:
        print("FAIL", name, type(e).__name__, str(e)[:400])
        print(traceback.format_exc()[-1500:])
        raise


def ensure_model():
    try:
        with connect_semantic_model(dataset=MODEL, readonly=True) as tom:
            return "exists: %d tables" % len(list(tom.model.Tables))
    except Exception as e:
        print("  (no model yet:", type(e).__name__, str(e)[:120], ")")
        import inspect; print("  sig:", inspect.signature(labs.directlake.generate_direct_lake_semantic_model))
        labs.directlake.generate_direct_lake_semantic_model(dataset=MODEL, tables=TABLES, source=LAKEHOUSE, source_type="Lakehouse", refresh=False)
        time.sleep(15)
        return "created"


def build():
    with connect_semantic_model(dataset=MODEL, readonly=False) as tom:
        m = tom.model
        if "measures_home" in [t.Name for t in m.Tables]:
            m.Tables["measures_home"].Name = "_Measures"
        for r in list(m.Relationships):
            tom.remove_object(r)
        for ft, fc, tt, tc, active in RELS:
            tom.add_relationship(from_table=ft, from_column=fc, to_table=tt, to_column=tc,
                                 from_cardinality="Many", to_cardinality="One", is_active=active)
        have = {x.Name for x in m.Tables["_Measures"].Measures}
        for x in MEASURES:
            if x["name"] in have:
                ms = m.Tables["_Measures"].Measures[x["name"]]
                ms.Expression = x["expr"]
                ms.DisplayFolder = x["folder"]
                if x["fmt"]:
                    ms.FormatString = x["fmt"]
            else:
                tom.add_measure(table_name="_Measures", measure_name=x["name"], expression=x["expr"],
                                format_string=x["fmt"], display_folder=x["folder"])
        for t, c, s in SORT_BY:
            m.Tables[t].Columns[c].SortByColumn = m.Tables[t].Columns[s]
        for t in m.Tables:
            for c in t.Columns:
                if c.Name.startswith("RowNumber"):
                    continue
                if c.Name.endswith("_id") or c.Name in HIDDEN:
                    c.IsHidden = True
        import Microsoft.AnalysisServices.Tabular as TOM
        no_sum = getattr(TOM.AggregateFunction, "None")
        for t in m.Tables:
            if t.Name.startswith("dim_"):           # attributes (years, orders, IDs) are never summed
                for c in t.Columns:
                    if not c.Name.startswith("RowNumber"):
                        c.SummarizeBy = no_sum
        m.Tables["dim_date"].DataCategory = "Time"
        m.Tables["dim_date"].Columns["Date"].IsKey = True
    return "%d relationships, %d measures" % (len(RELS), len(MEASURES))


HEAD = """EVALUATE ROW("Matches",[Matches],"Seasons",[Seasons],"Run Rate",ROUND([Run Rate],2),
"Avg FI",ROUND([Avg First Innings Total],1),"Toss %",ROUND([Toss Winner Win %]*100,1),
"Chase %",ROUND([Chasing Win %]*100,1),"Hundreds",[Hundreds],"Highest",[Highest Score],
"Impact Subs",[Impact Subs],"Catches",[Catches])"""

step("model", ensure_model)
step("build", build)
step("refresh", lambda: fabric.refresh_dataset(MODEL))
time.sleep(75)
print(step("headline", lambda: fabric.evaluate_dax(MODEL, HEAD)).to_string())
print("expect: 1243 | 19 | 8.47 | 169.6 | 51.4 | 54.2 | 125 | 175 | 557 | 9720")
