# Ventory Yield Engine

> **A real-time lakehouse and machine-learning engine that turns restaurant inventory from *reactive tracking* into *predictive menu optimisation*: which ingredient runs out at 19:42, which lot of salmon spoils tomorrow, and which dish to promote right now to sell it first.**

Ventory knows what is in the walk-in cooler today. This project adds what is about to happen — and a menu that reacts to it every micro-batch.

**Live app:** FastAPI + React + MongoDB, no Docker required.  
**Full data platform:** Kafka → Spark Structured Streaming → Iceberg on MinIO → Trino/dbt → LightGBM + Prophet (Docker Compose).

> **New here? Follow the single-file guide: [`SETUP.md`](SETUP.md).** It lists every library/runtime, the one-command setup, and the exact file/command that launches the UI + backend.
>
> **Folder documentation:** every source folder contains **`PROJECT_GUIDE.pdf`** — a detailed what/how/why walkthrough with line-numbered code excerpts. Regenerate all guides after code changes with `python scripts/generate_folder_pdfs.py` (installed by `make setup`).

---

## 1. What it does

| Pain | Reactive kitchen | With the Yield Engine |
|---|---|---|
| **Perishable waste** | 4–10% of purchases are thrown away; managers find out at closing. | Each FIFO lot is projected against forecast demand, and dishes using at-risk stock are discounted hours before expiry. |
| **Stockouts** | Best-sellers sell out during dinner; lost sales are invisible. | LightGBM quantile forecasts give a minute-level stockout ETA. An auto-PO is raised when the ETA is inside 5 h, and margin protection hides low-margin dishes that share the scarce ingredient. |
| **Shrinkage / theft** | Found in a weekly count, if at all. | Every micro-batch reconciles **POS-implied usage** with **smart-scale measured depletion** and alerts on the gap. |
| **Cold-chain failures** | Found when food smells off. | A temperature-streak detector shortens the shelf life of affected lots, and the optimiser immediately prioritises them. |
| **Proving ROI** | Vendor slide decks. | A **counterfactual A/B**: a shadow “reactive” kitchen receives the same arrivals, and every dollar of impact is measured, not asserted. |

---

## 2. Impact (one representative 4-day simulation)

| Metric | Reactive baseline | Yield Engine |
|---|---|---|
| Perishable waste | **$425** | **$138** (**−67%**) |
| Lost sales | **$5,907** | **$169** |
| Revenue | baseline | **+19%** |

> This is a **simulation**, not a field trial. It is stochastic: the impact is largest in stores that over-order short-shelf-life seafood or run out at dinner, and smallest in a lunch-only store with little expiry pressure. The **Stores** tab compares all three locations live. The A/B and the saved numbers are produced by two kitchens sharing the same seeded demand, starting stock and par levels; only the optimiser differs.

---

## 3. Architecture

```
            ┌──────────────── Synthetic data (Faker) ────────────────┐
            │  POS terminals: tickets, lines, discounts, channel     │
            │  Smart scales:  weight_kg, temperature, battery, RSSI  │
            └───────────────┬──────────────────────┬────────────────┘
                            │ pos.transactions     │ iot.scale.readings
                            ▼                      ▼
                  ┌──────────────────────────────────────────┐
                  │  Apache Kafka 3.8 (KRaft, 3 partitions)  │
                  └───────────────────┬──────────────────────┘
                                      ▼
   ┌───────────────────────────────────────────────────────────────────────┐
   │ Spark 3.5 Structured Streaming (10 s trigger)                         │
   │  • bronze appends (pos_order_lines, iot_scale_readings)               │
   │  • foreachBatch: POS ⋈ recipe BOM → theoretical usage                 │
   │                  IoT lag(weight) → measured depletion                 │
   │                  full-outer merge per (1-min window, ingredient)      │
   │                  MERGE INTO silver.merged_inventory_events            │
   │                  shrinkage / cold-chain rules → gold.anomalies        │
   └───────────────────────────────────┬───────────────────────────────────┘
                                       ▼
          ┌────────────────────────────────────────────────────────┐
          │ Apache Iceberg v2 tables on MinIO (S3) via REST catalog│
          │ bronze → silver → gold, partitioned by day             │
          └─────────────┬────────────────────────────┬─────────────┘
                        ▼                            ▼
       ┌───────────────────────────────┐   ┌──────────────────────────────┐
       │ dbt-core (dbt-trino / Trino)  │   │ ML engine (ml/run_engine.py) │
       │ stg_* → dim_menu_economics    │──►│ LightGBM p10/p50/p90 + Prophet│
       │ fct_hourly_sales_velocity     │   │ stockout ETA · spoilage risk │
       │ fct_inventory_depletion       │   │ menu optimiser · auto-PO     │
       └───────────────────────────────┘   └──────────────┬───────────────┘
                                                          ▼ gold.menu_decisions
                              ┌──────────────────────────────────────────────┐
                              │ Streamlit dashboard + reactive digital menu  │
                              │ React command center · email alerts/reports  │
                              └──────────────────────────────────────────────┘
```

### Two runtimes, one domain core

All business logic lives in **`pipeline/ventory`**. The same package runs in the Docker platform and inside the live FastAPI app:

| Layer | Docker stack (`pipeline/docker-compose.yml`) | Live app (FastAPI + React) |
|---|---|---|
| Streams | `producers/stream_emitter.py` → Kafka | same `ventory.generators`, in-process |
| Bus | Kafka 3.8 KRaft + Kafka UI | in-process topic log (offsets, partitions) |
| Processing | Spark Structured Streaming `foreachBatch` | same POS ⋈ IoT reconciliation per 1 s micro-batch |
| Lakehouse | Iceberg REST catalog on MinIO | Iceberg via pyiceberg (SQLite catalog, local Parquet) |
| Transform | `dbt build` on Trino 463 | the same dbt `.sql` files run on DuckDB every sim hour |
| ML | LightGBM + Prophet service | same `ventory.forecasting`, retrained every 6 sim hours |
| UI | Streamlit `:8501` | React 19 command center (7 screens) |

**Exact detector split:** Spark implements the two stateless rules (shrinkage and cold-chain). The live engine implements the full set: 4-window rolling residual, 1.5 h cool-down, sensor heartbeat, and the Prophet-based demand-spike z-score. This is stated in `pipeline/streaming/spark_merge_job.py` rather than over-claimed.

---

## 4. How it works

1. **Kitchen digital twin** (`simulator.py`): 14 perishable ingredients, one smart scale each, FIFO lots with expiry, daily 06:00 delivery to par, Poisson arrivals with a lunch/dinner curve × day-of-week × per-store profile, and a multinomial basket over the store’s menu.
2. **Streams** (`generators.py`): POS tickets with terminal, server, channel, payment method and discounts; scale readings with ±4 g load-cell noise, temperature, battery and RSSI.
3. **Reconciliation**: for each ingredient and window, `residual = measured depletion − Σ(recipe qty × portions sold)`, netting deliveries and waste and carrying offline windows forward.
4. **Anomalies** (`anomaly.py`): shrinkage, cold chain (2 consecutive readings above limit + 2.4 °C), sensor heartbeat, demand spike (3-window Poisson z-score > 3), each with a 1.5 h cool-down.
5. **Lakehouse**: bronze/silver/gold Iceberg tables, snapshot commits every 45 s, 10 metadata versions, and snapshot expiry for ~30 min of time travel. Any snapshot is queryable with SQL.
6. **dbt models**: dedupe at-least-once Kafka deliveries (`row_number()` on `line_id`), filter impossible readings, and build `dim_menu_economics`, `fct_hourly_sales_velocity` and `fct_inventory_depletion`.
7. **Forecasting** (`forecasting.py`): one global LightGBM across ingredients with categorical `ing_code`; lags 1/24/48/168 h, a 24 h rolling mean, hour, day-of-week and weekend flag; p50 regression plus p10/p90 quantile heads; recursive 36 h forecast. Prophet models store-level orders with multiplicative daily/weekly seasonality.
8. **Exact stockout ETA**: walk cumulative p50 usage against on-hand stock, pro-rate the current hour, add inbound POs, and interpolate to the minute. The p90 version gives a worst-case ETA.
9. **Menu optimiser** (`optimizer.py`): `SOLD_OUT` when a portion cannot be assembled; `HIDDEN` when a scarce ingredient will run out before the next delivery and its risk ≥ 0.7 (keep the highest margin per unit of that ingredient); `PROMOTED` when cost-weighted spoilage exposure ≥ 0.25 (10–30% discount in 5% steps); auto-PO when the stockout ETA is within 5 h and before the next delivery, sized to p50 demand (20–50% of par). Ranking is `margin × (1 + spoilage) − margin × stockout`, plus a small promotion tie-break bonus.
10. **Three stores**: Downtown Loop (lunch-heavy), Airport Terminal B (flat concourse day), Lakeside Suburb (dinner and weekend heavy).
11. **Manager alerts**: critical anomalies are batched into at most one email per 5 minutes, deduped per problem for 30 minutes, and logged to MongoDB. Only *prevented* stockouts are counted — a PO is credited only if stock is still positive when the forecast stockout time passes.
12. **Shift report and what-if planner**: one-click shift summary (waste saved, promotions, stockouts prevented, anomalies, margin uplift); a plan replay that holds demand seeds fixed and compares current vs proposed par levels and delivery hour.
13. **Manager alerting — automatic and manual**:
   - **Automatic**: every *critical* anomaly (shrinkage or cold-chain breach) from any store enters the hub queue. The dispatcher sends at most one email every 5 minutes, emails the same `store + kind + entity` problem only once per 30 minutes, and folds repeats into the next message as “still open”. Every send/failure is written to MongoDB `email_log` and surfaced at `GET /api/alerts`.
   - **Manual drill**: `POST /api/alerts/drill` injects a real shrinkage or cold-chain event with `rearm=True` and arms a 90-second drill window. The next critical detection bypasses the dedupe/cooldown and sends immediately — this is the button the UI labels “Inject & email now”.
   - **Shift report**: `POST /api/report/shift/email` emails the current shift summary, rate-limited to one send per store per 60 seconds.
   - **Delivery modes**: `EMAIL_MODE=auto` (default) uses **SMTP** when `SMTP_*` is configured, else an HTTP gateway when `EMAIL_BASE` + `EMAIL_API_KEY` are set, else the local `.dev/outbox`. Explicit modes are `smtp`, `http`, `outbox` and `disabled`. `POST /api/alerts/test` (and the UI’s **Test email** button) sends a delivery test. `email_guard.py` rejects forms, credential requests, shorteners and anchor-text/host mismatches; every send carries an idempotency key.
   - **Gmail in three steps**: enable 2-Step Verification → create an **App Password** (Google Account → Security → App passwords) → set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=<you>@gmail.com`, `SMTP_PASSWORD=<app password>`, `SMTP_FROM=<you>@gmail.com`, `MANAGER_EMAIL=<you>@gmail.com`, `EMAIL_MODE=smtp` in `backend/.env`, then restart. On Windows, double-click `windows\Configure-Gmail.bat` instead of editing the file.
   - **Recipient without restart**: the Manager Alerts panel has a **Save recipient** field backed by `POST /api/alerts/recipient`; the change is persisted in MongoDB and used immediately by automatic alerts, drills and shift reports. Only the *sender* credentials need a restart/config file.
14. **Data-platform control plane**: every dbt run executes **18 data-quality checks** (freshness, volume, schema, uniqueness, accepted values, ranges, referential integrity, business rules) and records a pipeline run. `GET /api/platform` exposes the **catalog, lineage, quality scorecard, run history, SLOs and model card**; the Pipeline screen renders all of it. This is implemented in-process (`pipeline/ventory/quality.py`, `platform.py`) so it runs on a laptop without Airflow, Great Expectations or a lineage server.
15. **Formal Kafka data contracts**: Draft 2020-12 JSON Schemas in `pipeline/contracts/` for `pos.transaction` v2 and `iot.scale.reading` v3. The engine validates a sample of every micro-batch with `pipeline/ventory/contracts.py` and reports checked/violated counts on `/api/platform`; the same files can be published to a Schema Registry.
16. **Lakehouse maintenance**: `POST /api/lakehouse/maintenance` (and the Pipeline button) expires old Iceberg snapshots and returns table stats. PyIceberg 0.12's local API exposes snapshot expiry; compaction/manifest rewrite are delegated to Spark/Trino in the Docker stack.

---

## 5. Scale

| Metric | Value |
|---|---|
| Ingredients / smart scales / dishes / stores | 14 / 14 / 17 / 3 |
| Core menu + location-specific dishes | 12 + 5 |
| Synthetic warm-start history | 21 days × 24 h × 14 ingredients ≈ 7,000 rows |
| Events per micro-batch (5× speed) | ~15–20 (POS + 14 IoT readings) |
| Live engine tick latency | ~20–90 ms (1–2 s on hour-close ticks that run dbt and forecasts) |
| LightGBM training (p50 + p10 + p90 + holdout) | ~1.3–3.5 s |
| Hold-out WAPE (48 h) | ~24% on synthetic history, ~33–37% once live promotions distort demand |
| Prophet in-sample MAPE (hours with > 3 orders) | ~22% |
| dbt project | 6 models + 3 seeds + 10 data tests (`PASS=19`) |
| Data-quality checks | 18 per dbt run (freshness, volume, uniqueness, validity, ranges, referential, business rules) |
| Data contracts | 2 versioned JSON Schemas (`pos.transaction` v2, `iot.scale.reading` v3), validated per micro-batch |
| Tests | **25 pipeline tests + 28 API tests** |
| Full Docker stack | 11 services; ~8 GB RAM for Docker |
| Live app only | **~1.5–2.5 GB** measured; 3 GB is a safe ceiling (FastAPI + 3 stores + MongoDB + Vite) |

---

## 6. Quick start (apt-based Linux / WSL2)

> The complete step-by-step guide — prerequisites, every library, manual fallback, troubleshooting, and exactly what launches the UI + backend — is in **[`SETUP.md`](SETUP.md)**.

### Prerequisites

- Ubuntu/Debian (tested on Ubuntu 24.04), amd64 or arm64.
- `git`, `curl`, `make`, and one sudo prompt (for `libgomp1`, which LightGBM links against).
- No Docker needed for the live app.

```bash
git clone <your-repo-url> Ventory_Plus
cd Ventory_Plus
make setup      # uv + Python 3.11 + Node 24 + Yarn 1 + MongoDB + all dependencies
make dev        # MongoDB + FastAPI :8001 + Vite :3000
```

Open **http://localhost:3000**. The first `/api/health` response is `{"status":"ok","booted":false}` while the three stores train; the UI shows a “connecting” state. Expect ~5–20 s on a normal machine, ~50–90 s for full sequential boot on a 3.7 GB WSL VM, or shorter with `VENTORY_FAST_BOOT=1`.

`make setup` uses apt only for missing system packages; `uv`, Node, Yarn and MongoDB are installed under `~/.local` and `~/.local/opt`, so nothing is installed system-wide beyond `libgomp1`/`python3-venv` if absent.

### RAM: the 8 GB number is for Docker, not the app

Measured on this 3.7 GB WSL machine with **full** LightGBM + Prophet: backend RSS **~314 MB**, MongoDB **~140 MB**, and Vite adds roughly **~300 MB** — so the live app is comfortably in the **~1.5–2.5 GB** range, with 3 GB as a safe ceiling.

`scripts/dev.sh` auto-detects available memory: below ~4.5 GB it sets `VENTORY_BOOT_CONCURRENCY=1`, so the three stores train **sequentially** (full models, lower peak, ~50–90 s first boot on this machine). On a larger machine all three train in parallel. For the lowest-memory mode (small LightGBM, Prophet skipped):

```bash
VENTORY_FAST_BOOT=1 VENTORY_BOOT_CONCURRENCY=1 make dev   # absolute minimum memory
VENTORY_FAST_BOOT=0 VENTORY_BOOT_CONCURRENCY=3 make dev   # parallel, largest machine
```

The **~8 GB figure** applies to the optional full **11-service Docker stack** (Kafka, Trino, Iceberg REST and Spark are JVMs, plus four Python services). It is a conservative safe number, not a hard floor; a tuned stack can fit in ~6 GB. On an 8 GB Windows host, Windows + Docker Desktop leave too little for it — use the native live app, and add WSL swap if you want more headroom (see `SETUP.md`).

### Windows: double-click, no WSL required

Double-clicking `index.html` alone **cannot** work — the UI needs the FastAPI backend and MongoDB. On native Windows, use the included launcher instead:

1. **`windows\Setup-Ventory.bat`** — once. Uses `winget` to install Python 3.11, Node.js, MongoDB and the VC++ runtime; creates the backend venv, installs dependencies, builds the frontend, and copies `.env`.
2. **`windows\Start-Ventory.bat`** — starts MongoDB + FastAPI and opens **http://127.0.0.1:8001/** in your browser. The backend serves the built React app, so no `:3000`/Node server is needed at runtime.
3. **`windows\Configure-Gmail.bat`** — optional: prompts for your Gmail address and Google App Password, writes the SMTP settings into `backend\.env`, and tells you to restart.
4. **`windows\Stop-Ventory.bat`** — stops both.

If you already ran an earlier setup, after pulling the latest code run **`windows\Update-Deps.bat`** once (adds `jsonschema` + `reportlab`), then **`windows\Rebuild-UI.bat`** to rebuild the UI, then stop/start.

This is a local server, not a `file://` page: the browser can now reach `/api`, the live simulation, the SQL console and the manager-alert flow. First boot trains models; expect ~30–90 s of “connecting”. See `SETUP.md` §4.1 for details and fallbacks.

### Manual path (if you prefer)

```bash
sudo apt update && sudo apt install -y libgomp1 python3-venv curl git
curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.11

cd backend
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
cp .env.example .env

cd ../pipeline
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt

cd ../frontend
npm install -g yarn@1.22.22
yarn install --frozen-lockfile
```

Run MongoDB (`mongod --dbpath .dev/mongo --bind_ip 127.0.0.1 --fork --logpath .dev/mongo/mongod.log`), then `cd backend && .venv/bin/uvicorn server:app --port 8001` and `cd frontend && yarn dev`.

### Docker path (full lakehouse, optional)

Requires Docker Engine/Desktop and **~8 GB RAM available to Docker**. First boot builds Spark jars and pulls ~10 images; allow 10–15 minutes.

```bash
cd pipeline
docker compose up -d --build
```

| Service | Address |
|---|---|
| Streamlit | http://localhost:8501 |
| Kafka UI | http://localhost:8080 |
| MinIO console | http://localhost:9001 (`admin` / `password`) |
| Trino | http://localhost:8088 |
| Spark UI | http://localhost:4040 |

The Docker stack and the live app share the same `pipeline/ventory` contracts; they are independent runtimes, not two halves of one deployment.

---

## 7. Verify

```bash
make test              # 25 pipeline tests + 28 API tests
make test-frontend     # TypeScript typecheck
cd frontend && yarn build
cd pipeline && python scripts/run_local_dbt.py --hours 24 --dbt .venv/bin/dbt
```

The API tests are hermetic: `TestClient` in-process, `mongomock-motor` for Mongo, and a stubbed `send_email` — no live server, database or real email sends. `VENTORY_FAST_BOOT=1` (set by the tests) keeps the code paths but skips Prophet and trains a small LightGBM.

CI (`.github/workflows/ci.yml`) runs the pipeline suite, a real dbt build, the hermetic API suite, frontend typecheck/build, and `docker compose config -q`.

Verified on Ubuntu 24.04 in this repository: **25/25 pipeline tests**, **28/28 API tests**, **dbt `PASS=19`**, `yarn typecheck`, `yarn build`, and a live FastAPI + Vite + MongoDB smoke test through the Vite `/api` proxy.

---

## 8. API

All routes are under `/api`. Most accept `?store=downtown|airport|suburb` (default `downtown`; unknown store → 404).

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | liveness + model boot readiness |
| GET | `/snapshot` | live dashboard state |
| GET | `/forecast/{ingredient}` | depletion forecast and stockout ETA |
| GET | `/impact` | A/B impact vs the reactive baseline |
| GET | `/model` | model, dbt, Iceberg and Kafka telemetry |
| GET | `/platform` | catalog, lineage, quality scorecard, run history, SLOs, model card |
| GET | `/metrics` | Prometheus-style text metrics (events, anomalies, quality score, WAPE) |
| GET | `/anomalies/history` | anomalies persisted for the current run |
| GET | `/stores` | fleet comparison |
| GET | `/report/shift` | shift report |
| POST | `/report/shift/email` | email the shift report (rate-limited 1/min/store) |
| GET | `/alerts` | manager alert status and email log |
| POST | `/alerts/drill` | inject + email a manager drill |
| POST | `/alerts/test` | send a one-off delivery test to `MANAGER_EMAIL` |
| POST | `/alerts/recipient` | change the manager recipient at runtime (`{"email": "..."}`; empty clears) |
| GET | `/plan` | current stock plan |
| POST | `/plan/apply` | apply a stock plan |
| POST | `/plan/revert` | revert to default stock levels |
| POST | `/whatif` | what-if plan projection |
| POST | `/sim/control` | pause, resume, speed, reset |
| POST | `/sim/inject` | inject an anomaly |
| POST | `/model/retrain` | retrain the forecaster |
| POST | `/lakehouse/query` | read-only SQL over the local Iceberg tables |
| POST | `/lakehouse/maintenance` | expire old Iceberg snapshots and return table stats |

The lakehouse console accepts a single `SELECT`/`WITH`, rejects a function/statement allowlist, and opens DuckDB with external access disabled — it cannot read host files or install extensions.

---

## 9. Repository layout

```
pipeline/                        Docker data platform + shared core
  docker-compose.yml             Kafka, Kafka UI, MinIO, Iceberg REST, Spark, Trino, dbt, ML, Streamlit
  contracts/                     Draft 2020-12 JSON Schemas for the Kafka topics
  ventory/                       catalog, generators, simulator, forecasting, optimizer,
                                 anomaly, lakehouse, dbt_runner, stores, planner, contracts,
                                 quality (18 checks), platform (catalog/lineage/SLOs/model card)
  producers/stream_emitter.py    Faker → Kafka producer (with chaos monkey)
  streaming/                     Spark Structured Streaming job + Kafka schemas
  dbt/ventory_dbt/               dbt project (sources, staging, marts, seeds, tests)
  ml/run_engine.py               retrain → forecast → optimise → write Iceberg gold
  streamlit_app/app.py           Streamlit dashboard + digital menu
  tests/                         22 pytest tests
  scripts/run_local_dbt.py       real `dbt build` on twin-generated data
backend/                         FastAPI: lib/engine.py, lib/hub.py, routers/sim.py
frontend/                        React 19 + Vite + Tailwind v4 + shadcn/base-ui + Recharts + Motion
SETUP.md                         step-by-step install + launch guide (single file)
PROJECT_GUIDE.pdf                root system guide (each source folder has its own)
Makefile                         make setup / make dev / make test
scripts/setup.sh, dev.sh         the commands Makefile calls
scripts/generate_folder_pdfs.py  regenerates the per-folder PDF guides
windows/Setup-Ventory.bat        one-time native Windows setup (winget + build)
windows/Start-Ventory.bat        double-click MongoDB + backend + browser
windows/Configure-Gmail.bat      Gmail SMTP setup (App Password)
windows/Update-Deps.bat          install updated Python dependencies
windows/Rebuild-UI.bat           rebuild frontend/dist after a code update
windows/Stop-Ventory.bat         stop the Windows processes
docs/PITCH_SCRIPT.md             3-minute pitch script
.github/workflows/ci.yml         tests + dbt build + frontend build + compose validation
```

---

## 10. Design decisions

- **One shared core.** The live app, Spark job, ML service and Streamlit import the same `ventory` package, so the demo cannot drift from the platform logic.
- **A counterfactual instead of claims.** Two kitchens, same arrivals and starting stock, different menu policy; the delta is measured.
- **Quantile forecasts over point forecasts.** p90 drives the worst-case stockout ETA; p50 sizes purchase orders.
- **Margin protection instead of blanket 86-ing.** When beef is scarce, keep the dish that earns the most per kilo of beef.
- **Iceberg over plain Parquet.** ACID appends from a streaming writer, `MERGE` for idempotent micro-batches, time travel, and Spark/Trino/DuckDB reading the same tables.
- **Reproducibility.** Pinned top-level Python dependencies, a committed `yarn.lock`, seeded simulations fixed to a Monday, and a hermetic test suite.

---

## 11. What is simulated, and what is not

**Simulated:** all POS and IoT data (Faker), the three stores, demand, prices, recipes, supplier lead times, and the A/B outcome. No production POS/scale integration is included.

**Real code:** the streaming contracts, dbt models and tests, Iceberg writes and snapshot expiry, LightGBM/Prophet training and forecasting, the optimizer rules, the FastAPI contracts, the React UI, and the Docker topology.

**Operational notes:** the app has no authentication (public demo). Email defaults to a local outbox (`.dev/outbox`) so the anomaly → manager-alert demo works offline. For real **Gmail** delivery set `SMTP_HOST/PORT/USER/PASSWORD/FROM` + `MANAGER_EMAIL` + `EMAIL_MODE=smtp` (App Password, not your normal password) and use the **Test email** button; `EMAIL_BASE` + `EMAIL_API_KEY` is the alternative HTTP gateway, and `EMAIL_MODE=disabled` turns email off. The full Docker stack is optional; the live app is the recommended local path.

---

## 12. Functionality: original build vs current repository

| Capability | Original build | Current repository |
|---|---|---|
| **Automatic anomaly → manager email** | Present, but required the Emergent managed-email key; otherwise 503. | **Preserved and extended.** Critical shrinkage/cold-chain hits queue → 5-min batch cooldown → 30-min dedupe → **Gmail/SMTP**, HTTP gateway, or local `.dev/outbox`. A **Test email** button/endpoint verifies Gmail setup. |
| **Manual “inject & email now” drill** | Present via `/api/alerts/drill`. | **Preserved**; the drill re-arms the detector and bypasses dedupe/cooldown for 90 s. Covered by the API test suite. |
| **Shift-report email** | Present, 60 s per-store rate limit. | **Preserved** in `POST /api/report/shift/email`. |
| **Alert guardrails** | Form/credential/shortener checks, idempotency, Mongo `email_log`. | **Preserved**; provider network failures are now logged instead of escaping the dispatcher, and a missing manager email no longer grows the pending queue. |
| **3-store engine, optimiser, A/B, what-if, Iceberg/dbt, Streamlit, Docker** | Present. | **Preserved**; reset is now fleet-wide so the stores stay time-aligned, and the A/B demand RNG is kept aligned across substitutions. |
| **Data-platform operations** | In-app telemetry only. | **Added**: in-process catalog, lineage, 18 data-quality checks per dbt run, run history, SLOs and a model card at `/api/platform`, rendered on the Pipeline screen. |
| **Frontend production build** | Broken by the `tscongif.json` filename typo. | **Fixed and verified**: `tsconfig.json`, `yarn typecheck`, `yarn build`. |
| **Clean installation** | `emergentintegrations==0.2.2` (404 on PyPI) and Emergent npm tarballs blocked a clean clone. | **Fixed**: minimal backend requirements, platform plugins removed, clean `yarn.lock`, one-command `make setup`. |
| **Tests** | Live-server API tests that sent real emails and depended on boot/cooldown state. | **Hermetic**: 28 API tests (TestClient + mongomock-motor + stubbed email) and 25 pipeline tests. |
| **SQL console** | Prefix check only; DuckDB could read host files. | **Sandboxed**: external access disabled, extension autoload disabled, statement/function allowlist. |
| **Spark detector scope** | Docstring/README implied full parity with the live engine. | **Documented exactly**: Spark = shrinkage + cold-chain; live engine = rolling residual, cooldown, heartbeat and demand-spike z-score. |
| **Docker MinIO readiness** | Healthcheck depended on an unconfigured `mc` alias. | **Fixed**: retrying `minio-init` + `service_completed_successfully`; compose validated. |

**Bottom line:** no feature was removed. The anomaly-detection → manager-alert path (automatic and manual), shift-report email, dedupe/cooldown, anti-phishing guard and audit log are all intact; email delivery is now configurable and demonstrable offline through the local outbox.

---

## 13. Industry-grade AI / data-engineering extensions

The current repository already covers the core of a modern AI-enabled data platform. These are the highest-value additions to push it toward an industry-grade reference implementation; each is additive and can reuse the shared `ventory` core and typed API.

| Theme | Already implemented | High-value next step (CV-ready) |
|---|---|---|
| **GenAI copilot** | Deterministic alert explanations and “recommended next steps” embedded in emails. | Schema-aware **NL→SQL** for the lakehouse console, grounded **anomaly explanations** and manager runbooks, with an evaluation harness and hard guardrails. |
| **Agentic remediation** | Auto-POs, plan apply/revert, what-if projection. | **Human-in-the-loop agent**: propose a PO/plan → preview with `/whatif` → approve → apply, with an audit trail and rollback. |
| **RAG / vector search** | Rich menu, recipe, lot and incident data. | **pgvector/Chroma** index over SOPs, supplier contracts and past incidents; semantic search with citations for “why did this lot spoil?”. |
| **MLOps** | Quantile LightGBM + Prophet, retrain every 6 sim hours, hold-out WAPE/coverage. | **Model registry**, drift detection (PSI/KS), champion–challenger/shadow scoring, automated retrain gates and a feature store. |
| **Data quality & observability** | 10 dbt tests plus in-process **18-check DQ scorecard**, **2 versioned JSON-Schema data contracts**, catalog, lineage, run history, SLOs and model card at `/api/platform`; **Prometheus-style `/api/metrics`**; Iceberg stats and telemetry. | Externalise to **Great Expectations/Soda**, **OpenLineage/Marquez**, a Schema Registry, **OpenTelemetry/Prometheus/Grafana** and alerting on SLO breaches. |
| **Streaming & CDC** | Kafka + Spark Structured Streaming, at-least-once dedupe, idempotent `MERGE`. | **Debezium CDC**, Schema Registry/data contracts, Kafka Connect sinks, exactly-once sinks and Flink for stateful detectors across batches. |
| **Lakehouse operations** | Iceberg v2, snapshots, expiry, day partitioning. | **Compaction/manifest rewrite**, partition evolution, merge-on-read deletes, retention policies and cost-aware file sizing. |
| **Orchestration & semantics** | dbt models on Trino and DuckDB. | **Dagster/Airflow** orchestration, dbt **MetricFlow** semantic layer, reverse ETL to the POS/menu system. |
| **Governance & security** | Email guard, SQL sandbox, alert audit log. | **Auth/RBAC**, secrets manager, PII classification, data contracts, model cards and immutable audit logs. |
| **Deployment** | Docker Compose, CI, one-command local setup. | **Kubernetes/Helm/Terraform**, image signing/scanning, load tests and SLO/error-budget dashboards. |

### So — is it “enough”?

| Dimension | Current state | Verdict |
|---|---|---|
| **Data engineering** | Kafka → Spark → Iceberg → Trino/dbt, medallion layers, at-least-once dedupe, idempotent `MERGE`, snapshots/expiry, SQL sandbox, CI, in-process catalog/lineage/18-check DQ/SLOs/model card | **Strong portfolio-grade demo**, not production-grade: no schema registry/CDC, external orchestrator or lineage server; observability is in-app plus a Prometheus-style endpoint, not a full OpenTelemetry/Grafana stack. |
| **Machine learning** | Global quantile LightGBM + Prophet, minute-level stockout ETA, spoilage risk, margin-aware optimiser, counterfactual A/B, what-if planner | **Appropriate algorithms for the problem**, but evaluated on synthetic data; no drift/registry/champion–challenger, and multi-step quantile calibration is not measured. |
| **GenAI / agentic** | Deterministic alert explanations and runbooks in email | **Gap**: no NL→SQL copilot, RAG or human-in-the-loop remediation agent. |
| **Governance / production ops** | Email guard, SQL allowlist, audit log, Compose/CI | **Gap**: no auth/RBAC, lineage, SLOs, Kubernetes/Terraform or secrets manager. |

**Verdict:** for the stated problem — predictive menu optimisation from POS + smart-scale data — the core loop is **complete and coherent**, and it is **more than enough for a CV/portfolio/interview**. It is **not yet production-grade AI data engineering**; the shortest path there is, in order:

1. **Real-data backtesting** (rolling-origin evaluation on a public/real POS dataset) and report ranges, not a single simulated run.
2. **MLOps**: model registry, PSI/KS drift, champion–challenger, retrain gates.
3. **Lineage + data quality + observability**: OpenLineage, Great Expectations/Soda, OpenTelemetry/Prometheus/Grafana.
4. **Streaming maturity**: Schema Registry, Debezium CDC, Flink stateful detectors, exactly-once sinks.
5. **Governance**: auth/RBAC, secrets manager, model cards, audit/SLOs.

> Interview framing: the project already demonstrates the *data-engineering fundamentals* (streaming, lakehouse, medallion layers, dbt, quantile ML, counterfactual evaluation, alerting). The roadmap above shows how to extend it into **GenAI copilots, agentic workflows, MLOps and governance** — the trends that distinguish a modern AI-enabled data platform from a classic pipeline.

---

## 14. CV bullets

Copy-paste ready:

- Built **Ventory Yield Engine**, a real-time lakehouse + ML menu-optimisation platform (FastAPI, React 19, Kafka, Spark Structured Streaming, Iceberg, Trino, dbt, LightGBM, Prophet) with **one shared Python domain core across two runtimes**.
- Designed a **counterfactual A/B simulator** for 3 restaurant profiles, **14 perishable SKUs**, FIFO lots, Poisson demand and expiry-aware menus; a representative 4-day run cut waste **67%** ($425 → $138) and raised revenue **19%**.
- Implemented **quantile LightGBM (p10/p50/p90) + Prophet** forecasting with a minute-level stockout ETA, 10–30% spoilage-saver pricing, margin-protection hiding and automatic purchase orders.
- Built **6 dbt models + 10 data tests** (`PASS=19` with seeds), **25 pipeline tests** and **28 hermetic API tests**; CI runs pytest, a real dbt build, frontend typecheck/build and compose validation.
- Built an **in-process data-platform control plane**: catalog, column-level lineage, **18 data-quality checks per dbt run**, **versioned JSON-Schema data contracts**, pipeline run history, SLOs and a model card, exposed at `/api/platform` and rendered in the UI without adding Airflow/Great Expectations/lineage servers.
- Engineered an **automatic + manual manager-alert pipeline**: critical anomaly → dedupe/cooldown queue → **Gmail/SMTP**, HTTP gateway or offline outbox, with a runtime-editable recipient, anti-phishing validation, idempotency keys, MongoDB audit log, a 90-second incident drill and a one-click delivery test.
- Delivered a **7-screen React 19 / TypeScript command center** with 1.2 s live polling, typed API contracts, and graceful offline degradation.
- Hardened the public SQL console by disabling DuckDB external access and enforcing a statement/function allowlist; containerised the full stack with health checks and a one-command local setup.

> Numbers are from the bundled synthetic simulation and the test suites in this repository; they are reproducible with `make test` and the three store profiles, not field measurements.

---

## 15. License

Add a license of your choice (MIT/Apache-2.0 recommended) before publishing. Menu photographs are loaded from Unsplash; check Unsplash’s terms if you redistribute them.
