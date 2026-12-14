CAPTURES ?= data/captures/2026-12-14
RUN ?= data/runs/compliance_2026-12-14.json

.PHONY: test score live dashboard tableau all

test:
	python -m pytest -q

score:        ## grade the saved captures (offline, reproducible)
	python -m hpt_la.run --captures $(CAPTURES)

live:         ## fetch every verified domain now (many sites block scripts)
	python -m hpt_la.run

dashboard:
	python tools/build_dashboard.py $(RUN)

tableau:      ## CSV extracts and a packaged Tableau workbook in tableau/
	python tools/export_tableau.py $(RUN)
	python tools/build_tableau.py

all: test score dashboard tableau
