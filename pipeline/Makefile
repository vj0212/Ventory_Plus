.PHONY: up down logs test dbt-local seeds producer-dry

PY := .venv/bin/python
DBT := .venv/bin/dbt

up:            ## start the full Docker stack
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f spark-streaming ml-engine producers

test:          ## pytest suite (streams, twin, LightGBM, Prophet, optimiser, anomalies, dbt, Iceberg)
	$(PY) -m pytest

dbt-local:     ## real dbt-core build on DuckDB using twin-generated Iceberg data
	$(PY) scripts/run_local_dbt.py --hours 24 --dbt $(DBT)

seeds:         ## regenerate dbt seeds from ventory/catalog.py
	$(PY) scripts/export_seeds.py

producer-dry:  ## print 5 ticks of Kafka payloads to stdout
	$(PY) -m producers.stream_emitter --dry-run --max-ticks 5
