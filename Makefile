# IPL pipeline: Cricsheet JSON -> parquet -> star-schema tables -> .xlsx for Power BI
PY := .venv/bin/python

.PHONY: data ingest tables export test download explore web extras

data: ingest tables export test   ## full rebuild

download:   ## fetch the latest Cricsheet IPL archive into data/raw
	mkdir -p data/raw && cd data/raw && curl -LO https://cricsheet.org/downloads/ipl_json.zip \
	  && unzip -oq ipl_json.zip && rm ipl_json.zip

ingest:     ## JSON -> data/processed/raw/*.parquet (unnest only)
	$(PY) src/ingest.py

tables:     ## raw -> data/processed/tables/*.parquet (IDs, flags, summaries)
	$(PY) src/build_tables.py

export:     ## tables + mappings -> data/export/*.xlsx
	$(PY) src/export_xlsx.py

web:        ## one cleaned workbook for building on app.powerbi.com -> data/export/web/
	$(PY) src/export_web_workbook.py

extras:     ## Elo ratings, 2027 forecast, predictor scorecard, score bands -> data/export/model_extras.xlsx
	$(PY) src/model_extras.py

test:       ## validation checks
	$(PY) -m pytest -q

explore:    ## rebuild notebooks/02_explore.ipynb and docs/reference_numbers.md
	$(PY) src/make_explore_notebook.py

.PHONY: guide
guide:      ## LaTeX project guide -> docs/guide/ipl_guide.pdf
	$(PY) docs/guide/make_guide_data.py && cd docs/guide && latexmk -pdf -interaction=nonstopmode ipl_guide.tex

.PHONY: desktop-guide
desktop-guide:  ## Power BI Desktop build guide -> docs/guide/desktop_build.pdf
	$(PY) docs/guide/make_desktop_guide.py && cd docs/guide && latexmk -pdf -interaction=nonstopmode desktop_build.tex

.PHONY: viva-guide
viva-guide:     ## Power BI viva-preparation guide -> docs/guide/viva_guide.pdf
	$(PY) docs/guide/make_viva_guide.py && cd docs/guide && latexmk -pdf -interaction=nonstopmode viva_guide.tex
