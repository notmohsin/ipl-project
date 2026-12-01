"""One-workbook export for building the model on app.powerbi.com (no Power Query there).

The Desktop build does the semantic cleaning in Power Query (see private/PLAN.md, C2).
The Power BI website cannot run Power Query on an uploaded workbook, so this script
applies the SAME rules in pandas and writes every table, already cleaned, as an Excel
table in one workbook:  data/export/web/ipl_web_model.xlsx

Rules applied here (identical to PLAN.md C2/C3):
  dim_team    + Franchise, short_code, status        (map_franchise.csv)
  dim_venue   + Venue, City, Country                 (map_venue.csv)
  dim_season  season_year = year of first match; edition; era; era_group; era_order
  dim_match   stage blank -> "League"; chasing_won; is_playoff
  dim_phase   over 0-5 Powerplay, 6-14 Middle, 15-19 Death
  dim_date    calendar 2008-01-01 .. 2026-12-31
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "data" / "processed" / "tables"
MAPPINGS = ROOT / "data" / "mappings"
OUT = ROOT / "data" / "export" / "web" / "ipl_web_model.xlsx"

# Facts worth having on the website: deliveries carry almost every measure; the rest
# serve the optional measures (fifties, best figures, Impact Player subs, DRS, catches).
FACTS = ["fact_deliveries", "fact_team_innings", "fact_batting_innings",
         "fact_bowling_innings", "fact_appearances", "fact_fielding", "fact_reviews"]


def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(TABLES / f"{name}.parquet")


def build() -> dict[str, pd.DataFrame]:
    t: dict[str, pd.DataFrame] = {}

    franchise = pd.read_csv(MAPPINGS / "map_franchise.csv")
    team = load("dim_team").merge(franchise[["team_name", "franchise", "short_code", "status"]],
                                  on="team_name", how="left")
    t["dim_team"] = team.rename(columns={"franchise": "Franchise"})

    venue_map = pd.read_csv(MAPPINGS / "map_venue.csv")
    venue = load("dim_venue").merge(venue_map, on="venue_name", how="left")
    t["dim_venue"] = (venue.drop(columns="city_name")
                      .rename(columns={"venue": "Venue", "city": "City", "country": "Country"}))

    m = load("dim_match")
    m["stage"] = m["stage"].fillna("League")
    m["chasing_won"] = m["winner_id"].notna() & (m["winner_id"] == m["chase_team_id"])
    m["is_playoff"] = m["stage"] != "League"
    t["dim_match"] = m

    s = (m.groupby("season_label", as_index=False)["match_date"].min()
         .rename(columns={"match_date": "first_match_date"}))
    s["season_year"] = pd.to_datetime(s["first_match_date"]).dt.year
    s = s.sort_values("season_year").reset_index(drop=True)
    s["edition"] = s.index + 1
    s["era"] = s["season_year"].map(lambda y: "Impact Player era" if y >= 2023 else "Pre-Impact Player")
    s["era_group"] = s["season_year"].map(
        lambda y: "2023–26 Impact Player" if y >= 2023 else "2018–22" if y >= 2018 else "2008–17")
    s["era_order"] = s["season_year"].map(lambda y: 3 if y >= 2023 else 2 if y >= 2018 else 1)
    t["dim_season"] = s

    t["dim_player"] = load("dim_player")

    p = pd.DataFrame({"over_no": range(20)})
    p["Phase"] = p["over_no"].map(lambda o: "Powerplay" if o <= 5 else "Middle" if o <= 14 else "Death")
    p["phase_order"] = p["over_no"].map(lambda o: 1 if o <= 5 else 2 if o <= 14 else 3)
    p["Over"] = p["over_no"] + 1
    t["dim_phase"] = p

    d = pd.DataFrame({"Date": pd.date_range("2008-01-01", "2026-12-31", freq="D")})
    d["Year"] = d["Date"].dt.year
    d["Month No"] = d["Date"].dt.month
    d["Month"] = d["Date"].dt.strftime("%b")
    d["Weekday No"] = d["Date"].dt.day_of_week + 1         # Monday = 1, as WEEKDAY(..., 2)
    d["Weekday"] = d["Date"].dt.strftime("%a")
    t["dim_date"] = d

    t["dim_wicket_kind"] = pd.read_csv(MAPPINGS / "dim_wicket_kind.csv")
    t["dim_batting_position"] = pd.read_csv(MAPPINGS / "dim_batting_position.csv")

    for f in FACTS:
        t[f] = load(f)

    # Home table for the measures (measures.dax writes to '_Measures'). Hide its one column.
    t["_Measures"] = pd.DataFrame({"measure_home": [1]})
    return t


def check(t: dict[str, pd.DataFrame]) -> None:
    assert t["dim_team"]["Franchise"].notna().all(), "unmapped team"
    assert t["dim_team"]["Franchise"].nunique() == 15
    assert t["dim_venue"]["Venue"].notna().all(), "unmapped venue"
    assert t["dim_venue"]["Venue"].nunique() == 36
    assert len(t["dim_season"]) == 19 and t["dim_season"]["season_year"].is_unique
    assert set(t["dim_season"]["season_year"]) == set(range(2008, 2027))


def write(t: dict[str, pd.DataFrame]) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(OUT, engine="xlsxwriter",
                        datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd") as xw:
        for name, df in t.items():
            df = df.copy()
            for c in df.columns:                      # nullable ints -> float so blanks write as empty
                if str(df[c].dtype) in ("Int64", "Int32", "Int16", "Int8"):
                    df[c] = df[c].astype("float64")
                elif str(df[c].dtype) == "boolean":
                    df[c] = df[c].astype("object").where(df[c].notna(), None)
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            # An Excel *table* (not a plain range) is what the Power BI website imports by name.
            ws.add_table(0, 0, len(df), len(df.columns) - 1, {
                "name": name,
                "columns": [{"header": str(c)} for c in df.columns],
                "style": "Table Style Light 1",
            })
            ws.freeze_panes(1, 0)
            print(f"{name:24s} {len(df):>8,} rows  {len(df.columns):>3} cols")
    print(f"-> {OUT.relative_to(ROOT)}  ({OUT.stat().st_size / 1e6:.1f} MB)")


PARQUET = OUT.parent / "parquet"


def write_parquet(t: dict[str, pd.DataFrame]) -> None:
    """Same tables as parquet, for a Fabric Lakehouse (Delta tables).

    Delta rejects spaces in column names and Spark rejects nanosecond timestamps, so:
    spaces -> underscores, datetimes -> plain dates. `_Measures` is written as
    `measures_home` (rename it to _Measures in the semantic model).
    """
    PARQUET.mkdir(parents=True, exist_ok=True)
    for name, df in t.items():
        df = df.copy()
        df.columns = [str(c).replace(" ", "_") for c in df.columns]
        for c in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[c]):
                df[c] = df[c].dt.date
        out = "measures_home" if name == "_Measures" else name
        df.to_parquet(PARQUET / f"{out}.parquet", index=False)
    total = sum(p.stat().st_size for p in PARQUET.glob("*.parquet"))
    print(f"-> {PARQUET.relative_to(ROOT)}/  ({len(t)} files, {total / 1e6:.1f} MB)")


if __name__ == "__main__":
    import sys

    tables = build()
    check(tables)
    write_parquet(tables)
    if "--parquet-only" not in sys.argv:
        write(tables)
