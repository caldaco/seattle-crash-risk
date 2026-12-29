PYTHON ?= python3.12
PY := .venv/bin/python

.PHONY: all data db spatial backtest hin figures web notebook readme test lint screenshot clean

all: readme notebook web figures

.venv/ok: requirements.txt
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -q -r requirements.txt
	touch $@

data: .venv/ok            ## Download city data (cached in data/raw)
	$(PY) -m src.download

db: data                  ## Run the spatial SQL
	$(PY) -m src.build_db

spatial: db               ## Moran's I and Gi* hot spots
	$(PY) -m src.spatial

backtest: db              ## Rolling-origin backtest
	$(PY) -m src.backtest

hin: backtest             ## City High Injury Network comparison
	$(PY) -m src.hin

figures: spatial backtest
	$(PY) -m src.maps spatial
	$(PY) -m src.maps model

web: spatial backtest     ## Files for the web map
	$(PY) -m src.export_web

readme: spatial hin       ## Fill README numbers from results/
	$(PY) -m src.report

notebook: spatial hin figures
	$(PY) -m nbconvert --to notebook --execute --inplace notebooks/walkthrough.ipynb

test: .venv/ok
	$(PY) -m pytest -q

lint: .venv/ok
	$(PY) -m ruff check .

screenshot:               ## Optional: needs requirements-dev.txt and Chrome
	$(PY) -m src.screenshot

clean:                    ## Remove built files but keep the raw download
	rm -rf data/processed
