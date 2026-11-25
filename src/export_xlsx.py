"""Step 3 of the pipeline: model-ready tables -> one .xlsx per table for Power BI.

Writes every table from data/processed/tables/ plus the hand-written lookup files in
data/mappings/ to data/export/<table>.xlsx (one sheet, named after the table).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "data" / "processed" / "tables"
MAPPINGS = ROOT / "data" / "mappings"
EXPORT = ROOT / "data" / "export"


def write(df: pd.DataFrame, name: str) -> None:
    path = EXPORT / f"{name}.xlsx"
    with pd.ExcelWriter(path, engine="xlsxwriter",
                        datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd") as xw:
        df.to_excel(xw, sheet_name=name[:31], index=False)
        sheet = xw.sheets[name[:31]]
        sheet.freeze_panes(1, 0)
        sheet.autofilter(0, 0, len(df), len(df.columns) - 1)
    print(f"{name:22s} {len(df):>8,d} rows  {path.stat().st_size / 1e6:6.1f} MB")


def main() -> None:
    EXPORT.mkdir(parents=True, exist_ok=True)
    for path in sorted(TABLES.glob("*.parquet")):
        write(pd.read_parquet(path), path.stem)
    for path in sorted(MAPPINGS.glob("*.csv")):
        write(pd.read_csv(path), path.stem)


if __name__ == "__main__":
    main()
