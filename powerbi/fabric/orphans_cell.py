# ==== Orphan-key check: rows on the many side whose key has no match on the one side ====
# (these create the "(Blank)" member in slicers and axes)
import sempy.fabric as fabric
orph = []
for ft, fc, tt, tc, active in RELS:
    if not active:
        continue
    q = (f"EVALUATE ROW(\"n\", COUNTROWS(FILTER('{ft}', NOT ISBLANK('{ft}'[{fc}]) && "
         f"ISBLANK(RELATED('{tt}'[{tc}])))))")
    try:
        n = fabric.evaluate_dax("IPL Model", q).iloc[0, 0]
    except Exception as e:
        n = "ERR " + str(e)[:120]
    import pandas as pd
    if isinstance(n, str) or (not pd.isna(n) and n != 0):
        orph.append((ft, fc, tt, n))
print("orphans:", orph if orph else "none on any active relationship")
blank = fabric.evaluate_dax("IPL Model", 'EVALUATE FILTER(VALUES(dim_season[season_year]), ISBLANK(dim_season[season_year]))')
print("blank season member present:", len(blank) > 0)
