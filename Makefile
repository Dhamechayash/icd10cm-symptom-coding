.PHONY: run test offline data cache
run:            ## run the six sample notes -> output/*.json
	python3 run.py
offline:        ## same, never touching the network
	python3 run.py --offline
test:           ## run the test suite (needs pytest)
	python3 -m pytest -q
data:           ## rebuild data/icd10cm_2026 from the CDC release files
	python3 scripts/build_icd_data.py
cache:          ## pre-download MedlinePlus reference pages for common codes
	python3 scripts/prefetch_sources.py
