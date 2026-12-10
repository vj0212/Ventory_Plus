# Ventory Yield Engine - SPEC

## What it is
- `pipeline/`: optional Docker data platform (Kafka, Spark Structured Streaming, Iceberg REST on MinIO, Trino, dbt-core, LightGBM + Prophet ML service, Streamlit). Needs ~8 GB RAM for Docker; the live app does not require it.
- Live app: FastAPI engine (`backend/lib/engine.py`) runs an in-process twin of that pipeline using the shared `pipeline/ventory` package. It is added to sys.path from engine.py.

## Engine loop (1 real second = 1 micro-batch)
- Sim minutes per tick = 2 × speed (speeds 1, 2, 5, 10, 20; default 5). The live dashboard starts at 10:30 on today's date in APP_TZ. The standalone seed-42 replay starts at 10:30 on 2 March 2026, so shifts can be compared across machines and dates.
- Each tick runs Faker POS orders (Poisson demand × menu multipliers) → optimised kitchen, plus the same order count → baseline kitchen (no optimiser). Then come IoT readings (one per scale), the POS⋈IoT merge rows, anomaly detection and the optimiser.
- Hour close: hourly usage appended to history, dbt models run (DuckDB, 48h window), LightGBM 36h forecast. A retrain happens every 6 sim hours.
- Lakehouse: pyiceberg SqlCatalog at `backend/.lakehouse` (gitignored), flushed every 45 real seconds.
- Mongo collections: `anomalies` and `model_runs`, both tagged with `run_id`. Reset makes a new run_id; there are no hard deletes.

## API (all under /api)
- GET /snapshot, GET /forecast/{ingredient_id} (404 when unknown), GET /impact, GET /model, GET /platform, GET /anomalies/history
- GET /platform: in-process catalog, lineage, 18 data-quality checks per dbt run, pipeline run history, SLOs and model card.
- POST /sim/control {action: pause|resume|speed|reset, speed}. A speed outside the allowed list returns 400.
- POST /sim/inject {kind: shrinkage|demand_spike|sensor_offline|cold_chain, ingredient_id?}
- POST /model/retrain (409 if already training)
- POST /lakehouse/query {sql}. Only a single read-only SELECT/WITH is allowed; anything else returns 400. Tables: bronze_pos_order_lines, bronze_iot_scale_readings, silver_merged_inventory_events.
- GET /alerts, POST /alerts/drill, POST /alerts/test (delivery test), POST /alerts/recipient (runtime manager email; empty clears to env)
- GET /plan, POST /plan/apply, POST /plan/revert, POST /whatif, GET /report/shift, POST /report/shift/email, GET /stores

## Frontend routes
/ (Command Center), /inventory (Spoilage Matrix + forecast chart), /menu (digital menu), /pipeline (topology, Kafka, Iceberg, dbt, model, SQL console), /impact, /stores (fleet), /planner (what-if).

## Auth
The local command center assumes a trusted operator and binds to loopback by default.

## Tests
- `cd pipeline && .venv/bin/python -m pytest`: 31 tests (twin, streams, LightGBM, Prophet, optimiser, anomalies, dbt, Iceberg, stores, planner, data quality).
- `cd backend && .venv/bin/python -m pytest`: 29 hermetic API tests (TestClient + mongomock-motor + stubbed email; no live server).
- `cd pipeline && .venv/bin/python scripts/run_local_dbt.py --hours 24 --dbt .venv/bin/dbt`: real dbt build (6 models + 3 seeds + 13 data tests, `PASS=22`).
- Local dashboard: run the setup and start launchers in [SETUP.md](../SETUP.md). FastAPI serves the built UI and API together on port 8001. Vite on 3000 is optional for frontend development.
- The Playwright suite in `tests/e2e/` opens the built dashboard, switches stores and inspects a menu decision. See [verification records](../test_reports/README.md) for reproduction commands.
- Compact mode trains LightGBM one store at a time during startup and skips Prophet. The forecast benchmark scores the recursive 36-hour horizon against a weekly baseline across six store/origin combinations.

## v2: Multi-store, manager alerts, shift report, what-if planner
- **Stores**: 3 engines run in parallel in `backend/lib/hub.py` (profiles in `pipeline/ventory/stores.py`): `downtown` (lunch-heavy), `airport` (flat), `suburb` (dinner + weekends). Every live endpoint takes `?store=<id>` (default `downtown`; unknown id → 404). The header store switcher (`store-switcher`) sets the store everywhere. `/stores` page = `GET /api/stores` fleet comparison.
- **Manager alerts**: critical anomalies from any store are queued. The hub sends at most 1 email / 5 min to `MANAGER_EMAIL` (backend/.env) through the email adapter (`backend/emailer.py`). `EMAIL_MODE=auto` prefers `SMTP_*` (Gmail App Password), then `EMAIL_BASE` + `EMAIL_API_KEY`, else writes `.html` + `.json` to `.dev/outbox`; `smtp`, `outbox`, `http` and `disabled` are explicit modes. There is a manual drill (`POST /api/alerts/drill`, bypasses dedupe/cooldown for 90 s) and a delivery test (`POST /api/alerts/test`, UI **Test email**). `GET /api/alerts` → masked recipient, email_mode, pending, cooldown, `email_log` (Mongo).
- **Shift report**: `GET /api/report/shift?store=` covers the current sim day vs the reactive baseline (waste saved, promotions run, stockouts prevented, revenue, margin uplift, lost sales avoided, anomalies). `POST /api/report/shift/email?store=` emails it (429 if sent less than 60 s ago per store). UI: `btn-shift-report` dialog → `Email to manager`.
- **What-if planner**: `POST /api/whatif` {store, days 1-7, global_mult, category_mult, delivery_hour} replays the same customers on the current vs proposed plan (`pipeline/ventory/planner.py`). `/planner` page.

- **Forecast selection**: The Spoilage Matrix selects LightGBM, empirical calendar quantiles or Poisson order regression with ingredient-mix conversion per store using `POST /api/model/select?store=`. The planner requests `compare_models: true` for matched current/proposed projections for all three models. Median and high-demand scenarios use p50 and p90 hourly consumption respectively. All three use the same history cutoff, three demand seeds, delivery rules and fixed menu prices.
