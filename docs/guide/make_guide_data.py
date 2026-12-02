"""Write the data files that the LaTeX guide's figures read (docs/guide/data/*.dat).

    .venv/bin/python docs/guide/make_guide_data.py      # then: make guide

Every number is computed here from the same tables the report uses, so the figures in the guide
match the report pages.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PQ = ROOT / "data" / "export" / "web" / "parquet"
OUT = Path(__file__).resolve().parent / "data"


def main():
    OUT.mkdir(exist_ok=True)
    m = pd.read_parquet(PQ / "dim_match.parquet").merge(
        pd.read_parquet(PQ / "dim_season.parquet")[["season_label", "season_year", "era_group"]], on="season_label")
    d = pd.read_parquet(PQ / "fact_deliveries.parquet")
    d = d[~d.is_super_over].merge(m[["match_id", "season_year"]], on="match_id")
    ph = pd.read_parquet(PQ / "dim_phase.parquet")[["over_no", "Phase"]]

    # run rate by season + avg first-innings total + pre-2023 trend
    g = d.groupby("season_year")
    rr = (g.runs_total.sum() / g.is_legal.sum() * 6)
    fi = d[d.innings_no == 1].groupby("match_id").runs_total.sum().rename("fi")
    m = m.join(fi, on="match_id")
    v = m[~m.is_no_result & ~m.is_dls & ~m.is_reduced & m.fi.notna()].copy()
    afi = v.groupby("season_year").fi.mean()
    pre = afi[afi.index <= 2022]
    slope, icpt = np.polyfit(pre.index.values, pre.values, 1)
    s = pd.DataFrame({"year": rr.index, "rr": rr.round(3).values, "afi": afi.round(2).values,
                      "trend": (slope * rr.index.values + icpt).round(2)})
    s.to_csv(OUT / "season.dat", sep=" ", index=False)

    # season x over heatmap (matrix plot: x = over 1-20, y = season, c = run rate)
    h = d.groupby(["season_year", "over_no"]).agg(r=("runs_total", "sum"), b=("is_legal", "sum")).reset_index()
    h["rr"] = (h.r / h.b * 6).round(2)
    h["over"] = h.over_no + 1
    with open(OUT / "heat.dat", "w") as f:
        f.write("over year rr\n")
        for yr, gg in h.groupby("season_year"):
            for _, r in gg.sort_values("over").iterrows():
                f.write(f"{int(r.over)} {int(yr)} {r.rr}\n")
            f.write("\n")

    # score bands by era (share) and chase win % by band
    labels = ["<140", "140-159", "160-179", "180-199", "200-219", "220+"]
    v["band"] = pd.cut(v.fi, [0, 140, 160, 180, 200, 220, 999], labels=labels, right=False)
    v["cw"] = v.winner_id == v.chase_team_id
    share = pd.crosstab(v.band, v.era_group, normalize="columns") * 100
    chase = v.groupby(["band", "era_group"], observed=True).cw.mean().unstack() * 100
    eras = ["2008–17", "2018–22", "2023–26 Impact Player"]
    pd.DataFrame({"band": labels, "e1": share[eras[0]].round(1).values, "e2": share[eras[1]].round(1).values,
                  "e3": share[eras[2]].round(1).values}).to_csv(OUT / "bands.dat", sep=" ", index=False)
    pd.DataFrame({"band": labels, "e2": chase[eras[1]].round(1).values,
                  "e3": chase[eras[2]].round(1).values}).to_csv(OUT / "chase.dat", sep=" ", index=False)

    # waterfall: first-innings runs per match by era and phase
    dd = d[(d.innings_no == 1) & d.match_id.isin(v.match_id)].merge(ph, on="over_no")
    pp = dd.groupby(["match_id", "Phase"]).runs_total.sum().unstack(fill_value=0).join(v.set_index("match_id").era_group)
    br = pp.groupby("era_group").mean()

    # forecast + scorecard
    pred = pd.read_parquet(PQ / "pred_2027.parquet")
    pred[["Short", "Title %", "Final %", "Playoffs %", "Rating 2027"]].assign(
        **{"Title %": lambda x: (x["Title %"] * 100).round(1), "Final %": lambda x: (x["Final %"] * 100).round(1),
           "Playoffs %": lambda x: (x["Playoffs %"] * 100).round(1)}).rename(
        columns={"Short": "team", "Title %": "title", "Final %": "final", "Playoffs %": "playoffs",
                 "Rating 2027": "rating"}).to_csv(OUT / "pred.dat", sep=" ", index=False)
    card = pd.read_parquet(PQ / "model_scorecard.parquet")
    with open(OUT / "scorecard.dat", "w") as f:
        f.write("i pct lo hi n name\n")
        for i, r in card.iterrows():
            f.write(f"{i} {r['Picks Winner %'] * 100:.1f} {r['CI Low'] * 100:.1f} {r['CI High'] * 100:.1f} "
                    f"{int(r.Matches)} {{{r.Predictor}}}\n")

    numbers = {
        "trend_slope": round(slope, 3), "trend_2026": round(slope * 2026 + icpt, 1),
        "afi_2026": round(afi[2026], 1), "rr_2008": round(rr[2008], 2), "rr_2022": round(rr[2022], 2),
        "rr_2026": round(rr[2026], 2),
        "bridge": {e: {p: round(br.loc[e, p], 1) for p in ("Powerplay", "Middle", "Death")} for e in br.index},
        "bridge_total": {e: round(br.loc[e].sum(), 1) for e in br.index},
    }
    (OUT / "numbers.json").write_text(json.dumps(numbers, indent=2, ensure_ascii=False))
    print(json.dumps(numbers, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
