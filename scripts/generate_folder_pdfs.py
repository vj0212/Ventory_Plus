#!/usr/bin/env python3
"""Generate a detailed PDF guide in every source folder.

Each PDF answers: what the folder does, how it is implemented, why this approach was
chosen, and includes line-numbered code excerpts. Regenerate after code changes:

    backend/.venv/bin/python scripts/generate_folder_pdfs.py
    (or any venv with `reportlab` installed)
"""
from __future__ import annotations

import textwrap
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
GENERATED = date.today().isoformat()
NAVY = colors.HexColor("#0B1220")
EMERALD = colors.HexColor("#0E7C66")
SLATE = colors.HexColor("#334155")
LIGHT = colors.HexColor("#F1F5F9")

styles = getSampleStyleSheet()
styles.add(ParagraphStyle("VTitle", parent=styles["Title"], fontSize=22, leading=26,
                          textColor=NAVY, spaceAfter=4))
styles.add(ParagraphStyle("VSub", parent=styles["Normal"], fontSize=10, leading=14,
                          textColor=SLATE, spaceAfter=10))
styles.add(ParagraphStyle("H1v", parent=styles["Heading1"], fontSize=14, leading=18,
                          textColor=EMERALD, spaceBefore=10, spaceAfter=4))
styles.add(ParagraphStyle("H2v", parent=styles["Heading2"], fontSize=11, leading=14,
                          textColor=NAVY, spaceBefore=8, spaceAfter=3))
styles.add(ParagraphStyle("Bodyv", parent=styles["BodyText"], fontSize=9.2, leading=13,
                          textColor=colors.HexColor("#1E293B"), spaceAfter=5))
styles.add(ParagraphStyle("Smallv", parent=styles["BodyText"], fontSize=8, leading=11,
                          textColor=SLATE))
styles.add(ParagraphStyle("Codev", parent=styles["Code"], fontName="Courier", fontSize=6.1,
                          leading=7.4, textColor=colors.HexColor("#0F172A"),
                          backColor=LIGHT, borderPadding=3, spaceBefore=2, spaceAfter=6))


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(16 * mm, 10 * mm, "Ventory Yield Engine · folder guide")
    canvas.drawRightString(A4[0] - 16 * mm, 10 * mm, f"page {doc.page}")
    canvas.restoreState()


def _para(text: str, style: str = "Bodyv") -> Paragraph:
    return Paragraph(text, styles[style])


def _code_block(path: Path, start: int = 1, max_lines: int = 110) -> list:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    segment = lines[start - 1:start - 1 + max_lines]
    if not segment:
        return []
    numbered = []
    for offset, line in enumerate(segment, start=start):
        prefix = f"{offset:4d}  "
        wrapped = textwrap.wrap(line.expandtabs(4), width=104,
                                subsequent_indent=" " * (len(prefix) + 6),
                                drop_whitespace=False) or [""]
        numbered.append(prefix + wrapped[0])
        numbered.extend(" " * (len(prefix) + 6) + w for w in wrapped[1:])
    if start - 1 + max_lines < len(lines):
        numbered.append(f"      ... ({len(lines) - (start - 1 + max_lines)} more lines)")
    return [_para(f"<font name='Courier'>{escape(str(path.relative_to(ROOT)))}</font>", "H2v"),
            Preformatted("\n".join(numbered), styles["Codev"])]


FOLDERS: list[dict] = [
    {
        "path": ".",
        "title": "Project root — system overview",
        "sections": [
            ("What this project is",
             "Ventory Yield Engine is a real-time lakehouse plus ML menu-optimisation system. "
             "It ingests POS and smart-scale events, reconciles theoretical POS usage against measured "
             "scale depletion, lands bronze/silver/gold Iceberg tables, builds dbt marts, forecasts "
             "depletion and orders, and turns risk into menu decisions, purchase orders and manager alerts. "
             "The repository ships two runtimes: a self-contained FastAPI + React live app and an optional "
             "Kafka/Spark/Trino/MinIO Docker stack."),
            ("How the root is organised",
             "backend/ owns the live API and engine hub; pipeline/ owns the shared domain core, dbt, Spark, "
             "ML and Streamlit; frontend/ owns the React 19 command center; scripts/ and windows/ provide "
             "one-command setup and launch; SETUP.md is the single-file install/run guide; README.md is the "
             "architecture, evaluation and CV narrative."),
            ("Why this shape",
             "The goal is to demonstrate data-engineering discipline on a laptop. Heavy distributed services "
             "are optional Docker containers, while the same `pipeline/ventory` code powers an in-process "
             "twin so the platform can be run, tested and inspected with ~2 GB of RAM. That keeps the logic "
             "identical across both runtimes and avoids a demo that cannot be executed locally."),
        ],
        "excerpts": [("README.md", 1, 70), ("SETUP.md", 1, 55), ("Makefile", 1, 40)],
    },
    {
        "path": "backend",
        "title": "Backend — FastAPI service",
        "sections": [
            ("What it does",
             "Serves the live API, boots three store engines, persists anomalies/model runs/email logs/plans "
             "in MongoDB, exposes the data-platform metadata endpoint and Prometheus-style metrics, and "
             "serves the built React app on a single port when frontend/dist exists."),
            ("How it works",
             "`server.py` loads `.env`, creates the FastAPI app and starts the hub in its lifespan. The hub "
             "trains and runs one engine per store. REST routes live under `/api` in `routers/sim.py`; Pydantic "
             "models in `models/sim.py` validate every response. `lib/db.py` owns the async Mongo client and "
             "indexes; `lib/hub.py` owns alert dispatch and plans; `lib/engine.py` is the in-process pipeline."),
            ("Why this approach",
             "FastAPI gives typed, async HTTP and OpenAPI for free. MongoDB stores operational state without "
             "a relational migration burden. The engine is in-process so a single laptop can run the whole "
             "platform without Kafka/Spark/Trino, while the Docker path exercises the same contracts."),
        ],
        "excerpts": [("backend/server.py", 1, 120), ("backend/requirements.txt", 1, 40)],
    },
    {
        "path": "backend/lib",
        "title": "Backend lib — engine, hub, database, dates",
        "sections": [
            ("What it does",
             "`engine.py` runs one restaurant: Faker streams, a kitchen twin, anomaly detection, Iceberg "
             "flushes, dbt + quality checks, forecasts, optimiser decisions and A/B ledgers. `hub.py` runs "
             "three engines, dispatches manager alerts and persists plans. `db.py` owns Mongo indexes. "
             "`dates.py` anchors 'today' in the configured timezone."),
            ("How it works",
             "Each engine tick advances simulated time, serves the optimised and baseline kitchens from the "
             "same demand stream, appends POS/IoT data, computes residuals, runs detectors and the optimiser. "
             "On hour close it runs dbt on DuckDB, evaluates 18 quality checks and records a pipeline run; "
             "every 6 sim hours it retrains LightGBM + Prophet. The hub drains critical incidents and emails "
             "at most once per 5 minutes with 30-minute dedupe."),
            ("Why this approach",
             "Keeping the engine synchronous per tick but pushing heavy work (training, dbt) to threads keeps "
             "the API responsive. The baseline kitchen is the counterfactual: identical demand and stock, "
             "different policy, so impact is measured rather than asserted. Mongo stores only operational "
             "history; the analytical truth stays in Iceberg/dbt."),
        ],
        "excerpts": [("backend/lib/engine.py", 280, 130), ("backend/lib/hub.py", 1, 90),
                     ("backend/lib/db.py", 1, 60)],
    },
    {
        "path": "backend/models",
        "title": "Backend models — Pydantic API contracts",
        "sections": [
            ("What it does",
             "Declares every request/response shape: KPIs, inventory, menu, forecasts, impact, model runs, "
             "alerts, plans, what-if results, platform metadata (catalog/lineage/quality/runs/SLOs/model "
             "card/contracts) and maintenance responses."),
            ("How it works",
             "Pydantic v2 models are used as FastAPI `response_model`s, so an unexpected engine payload fails "
             "validation rather than silently leaking an untyped dict. `frontend/src/lib/types.ts` mirrors "
             "these interfaces by hand at the HTTP boundary."),
            ("Why this approach",
             "There is no cross-language type inference between Python and TypeScript. An explicit schema on "
             "both sides, validated at runtime on the server, is the most reliable contract and gives the UI "
             "a stable target. Platform/quality types live here too so the metadata plane is as typed as the "
             "business API."),
        ],
        "excerpts": [("backend/models/sim.py", 240, 150)],
    },
    {
        "path": "backend/routers",
        "title": "Backend routers — REST surface",
        "sections": [
            ("What it does",
             "Maps HTTP to engine/hub methods: snapshot, forecast, impact, model, platform, metrics, sim "
             "controls, anomalies, alerts/test/recipient, plans, what-if, shift report, lakehouse query and "
             "maintenance."),
            ("How it works",
             "Every route resolves a store (default `downtown`, unknown -> 404), delegates to the engine or "
             "hub, and returns typed models. Mutating controls are explicit; the lakehouse SQL endpoint is "
             "read-only with a statement allowlist and DuckDB external access disabled."),
            ("Why this approach",
             "Thin routers keep business logic in the engine and make the API auditable. Store scoping at the "
             "route boundary gives consistent 404s. The SQL sandbox balances demo interactivity with the "
             "reality that a public read-only SQL endpoint can otherwise read host files."),
        ],
        "excerpts": [("backend/routers/sim.py", 1, 190)],
    },
    {
        "path": "backend/tests",
        "title": "Backend tests — hermetic API suite",
        "sections": [
            ("What it does",
             "Verifies the API contracts, three-store boot, what-if, shift report/email, automatic anomaly "
             "alert, manual drill, delivery test, runtime recipient change, platform metadata, metrics, SQL "
             "guard and lakehouse maintenance."),
            ("How it works",
             "`conftest.py` sets env before importing the app, swaps Mongo for `mongomock-motor`, stubs "
             "`lib.hub.send_email`, sets `VENTORY_FAST_BOOT=1`, sequential boot and an isolated warehouse, "
             "then drives the real FastAPI app through `TestClient`."),
            ("Why this approach",
             "The original tests required a live server, real Mongo and real email, which is slow and sends "
             "mail. In-process testing with mocked infrastructure is deterministic, safe in CI and still "
             "executes the real routing, engine and persistence code."),
        ],
        "excerpts": [("backend/tests/conftest.py", 1, 80),
                     ("backend/tests/test_tscheck_manager_alert.py", 1, 110)],
    },
    {
        "path": "frontend",
        "title": "Frontend — React 19 command center",
        "sections": [
            ("What it does",
             "A 7-screen operator UI for the command center, inventory/spoilage matrix, digital menu, "
             "pipeline/data platform, business impact, fleet comparison and what-if planner."),
            ("How it works",
             "Vite dev server proxies `/api` to FastAPI on 8001. In production/Windows the built `dist` is "
             "served by FastAPI itself, so one port is enough. React Query polls the API; Tailwind v4 and "
             "shadcn/base-ui provide the dark telemetry design system."),
            ("Why this approach",
             "Separating the UI allows fast iteration with HMR, while the single-port build keeps the Windows "
             "double-click path simple. Polling is deliberate: it is robust behind proxies, easy to debug, "
             "and sufficient for 1-second simulation updates without WebSocket infrastructure."),
        ],
        "excerpts": [("frontend/package.json", 1, 80), ("frontend/vite.config.ts", 1, 90)],
    },
    {
        "path": "frontend/src",
        "title": "Frontend src — app shell, routes and state",
        "sections": [
            ("What it does",
             "Mounts React, the query client, router and solar-system of pages; provides the store context "
             "and the AppShell navigation/status bar."),
            ("How it works",
             "`main.tsx` mounts `StrictMode`, one `QueryClientProvider`, one `BrowserRouter` and `App`. "
             "`App.tsx` maps seven routes plus a safe fallback. `store-context.tsx` persists the selected "
             "store in localStorage; `AppShell` shows boot/streaming/degraded state."),
            ("Why this approach",
             "One router and one query client avoid duplicate providers and cache bugs. The shell renders "
             "even when the API fails, and pages degrade to empty states instead of blank screens — a "
             "requirement for a demo that may be viewed through a static preview."),
        ],
        "excerpts": [("frontend/src/App.tsx", 1, 40), ("frontend/src/main.tsx", 1, 25),
                     ("frontend/src/lib/store-context.tsx", 1, 40)],
    },
    {
        "path": "frontend/src/pages",
        "title": "Frontend pages — the seven screens",
        "sections": [
            ("What it does",
             "CommandCenter (KPIs, live stream, menu actions), Inventory (spoilage/stockout matrix + "
             "forecast chart), DigitalMenu, Pipeline (topology, Kafka/Iceberg, dbt/model, SQL, data-platform "
             "control plane, maintenance), Impact (A/B), Stores (fleet), Planner (what-if)."),
            ("How it works",
             "Each page uses typed hooks (`useSnapshot`, `usePlatform`, `useModelReport`, etc.), renders "
             "panels from `components/`, and gates live content on `data && !isError`. Charts use Recharts; "
             "the menu/table panels use the shared design system."),
            ("Why this approach",
             "The pages mirror the operator workflow rather than a feature list: see the state, inspect risk, "
             "act on the menu, verify impact, then test a plan. Keeping data fetching in hooks prevents "
             "duplicated query keys and refetch logic."),
        ],
        "excerpts": [("frontend/src/pages/Pipeline.tsx", 90, 130),
                     ("frontend/src/pages/CommandCenter.tsx", 1, 90)],
    },
    {
        "path": "frontend/src/components",
        "title": "Frontend components — panels, streams, data platform",
        "sections": [
            ("What it does",
             "Reusable KPI tiles, menu cards, event/anomaly feeds, topology, manager alerts, shift report, "
             "simulation controls, and the data-platform panels (quality, runs, catalog, lineage, governance)."),
            ("How it works",
             "Components are presentational and receive typed props from pages; mutations live in hooks. "
             "`DataPlatformPanels.tsx` renders the `/api/platform` metadata as the operational control plane. "
             "`components/ui` is vendored shadcn/base-ui scaffolding and is intentionally untouched."),
            ("Why this approach",
             "Splitting display from fetching keeps components testable and reusable. The data-platform panels "
             "turn backend metadata into an operator experience instead of a JSON dump, which is the difference "
             "between a pipeline demo and a platform."),
        ],
        "excerpts": [("frontend/src/components/DataPlatformPanels.tsx", 1, 190),
                     ("frontend/src/components/ManagerAlertsPanel.tsx", 1, 110)],
    },
    {
        "path": "frontend/src/lib",
        "title": "Frontend lib — API client, hooks, types",
        "sections": [
            ("What it does",
             "Owns the fetch boundary (`api.ts`), React Query hooks, hand-mirrored TS types, formatting, store "
             "context and the lucide/recharts compatibility shims."),
            ("How it works",
             "`apiGet/apiPost` throw `ApiError` with the FastAPI detail body; hooks set query keys and poll "
             "intervals; mutations show Sonner toasts and invalidate the right keys. Types mirror "
             "`backend/models/sim.py`."),
            ("Why this approach",
             "Centralising fetch/error handling prevents per-page drift and makes the typed boundary explicit. "
             "The shims exist because lucide 1.x dropped brand icons and Recharts 3 changed Tooltip generics; "
             "keeping compatibility in one file avoids scattering casts through pages."),
        ],
        "excerpts": [("frontend/src/lib/api.ts", 1, 55), ("frontend/src/lib/hooks.ts", 1, 120),
                     ("frontend/src/lib/types.ts", 140, 130)],
    },
    {
        "path": "pipeline",
        "title": "Pipeline — Docker platform and shared core",
        "sections": [
            ("What it does",
             "Contains the shared `ventory` domain package, Kafka producer, Spark streaming job, dbt project, "
             "ML service, Streamlit dashboard and Docker Compose topology for the full lakehouse."),
            ("How it works",
             "Compose runs Kafka, Kafka UI, MinIO, Iceberg REST, Spark, Trino, dbt, ML and Streamlit. The "
             "producer emits Faker POS/IoT; Spark lands bronze and merges silver; dbt builds marts; ML writes "
             "gold; Streamlit reads via Trino. The same `ventory` code powers the live app."),
            ("Why this approach",
             "The Docker path proves the real service topology, while the shared core means the local demo is "
             "not a separate implementation. The stack is optional because it needs ~6–8 GB Docker memory; "
             "the live app is the default on a small machine."),
        ],
        "excerpts": [("pipeline/docker-compose.yml", 1, 150), ("pipeline/requirements.txt", 1, 30)],
    },
    {
        "path": "pipeline/ventory",
        "title": "ventory core — one brain for both runtimes",
        "sections": [
            ("What it does",
             "Domain master data, kitchen twin, Faker payloads, reconciliation anomaly detectors, quantile "
             "LightGBM + Prophet forecasting, menu optimiser, what-if planner, store profiles, Iceberg "
             "helpers, the dbt Jinja/DuckDB runner, JSON-Schema contracts, 18 quality checks and platform "
             "metadata."),
            ("How it works",
             "The live engine imports these modules directly; Spark imports the catalog/recipes; the ML "
             "service imports forecasting/optimiser/lakehouse; Streamlit reads the resulting tables. The "
             "modules are pure Python/pandas and have no FastAPI or Mongo dependency."),
            ("Why this approach",
             "A single domain package prevents the demo and the Docker platform from drifting. Keeping it "
             "framework-free lets the same code run in a thread, a Spark container, a CLI script and pytest. "
             "Heavy services are adapters around this core, not alternate implementations."),
        ],
        "excerpts": [("pipeline/ventory/forecasting.py", 1, 130),
                     ("pipeline/ventory/optimizer.py", 1, 120),
                     ("pipeline/ventory/quality.py", 1, 140)],
    },
    {
        "path": "pipeline/producers",
        "title": "Producers — Faker to Kafka",
        "sections": [
            ("What it does",
             "Continuously emits POS transactions and smart-scale telemetry from one kitchen twin, with an "
             "optional chaos monkey for shrinkage and sensor outages."),
            ("How it works",
             "`PayloadFactory` builds versioned JSON payloads; `Kitchen` keeps inventory physically consistent "
             "so scale deltas match sales; `confluent_kafka.Producer` sends with idempotence and zstd "
             "compression. `--dry-run` prints the same JSON without Kafka."),
            ("Why this approach",
             "Generating both streams from one twin prevents the classic demo failure where weight and sales "
             "disagree. Idempotent producer settings and at-least-once delivery are realistic and exercised by "
             "the dbt dedupe."),
        ],
        "excerpts": [("pipeline/producers/stream_emitter.py", 1, 120)],
    },
    {
        "path": "pipeline/streaming",
        "title": "Streaming — Spark Structured Streaming",
        "sections": [
            ("What it does",
             "Reads both Kafka topics, appends bronze, computes POS x IoT measured depletion per 1-minute "
             "window, merges silver idempotently and emits shrinkage/cold-chain anomalies to gold."),
            ("How it works",
             "`spark_merge_job.py` parses with explicit schemas, explodes POS lines, joins recipes, lags scale "
             "weight, full-outer merges POS/IoT windows and `MERGE`s on `(window_start, ingredient_id)`. "
             "Checkpoints live in MinIO/S3."),
            ("Why this approach",
             "Structured Streaming gives a real micro-batch contract with Iceberg ACID and checkpointed "
             "offsets. The batch-local `lag()` limitation is documented: the stateful rolling/heartbeat/"
             "demand-spike detectors live in the live engine, not Spark."),
        ],
        "excerpts": [("pipeline/streaming/spark_merge_job.py", 1, 160),
                     ("pipeline/streaming/schemas.py", 1, 40)],
    },
    {
        "path": "pipeline/ml",
        "title": "ML service — Trino marts to gold decisions",
        "sections": [
            ("What it does",
             "Retrains LightGBM/Prophet from dbt marts, forecasts 36h depletion, computes stockout ETAs and "
             "spoilage risk, runs the menu optimiser and writes gold decisions/forecasts to Iceberg."),
            ("How it works",
             "`load_history` pads cold starts with synthetic history and reads marts via Trino; `cycle` trains, "
             "forecasts, builds ingredient risks, derives portions from stock and appends gold rows. It loops "
             "every `LOOP_SECONDS`."),
            ("Why this approach",
             "A separate service mirrors production separation of training/serving from ingestion. Reading "
             "only marts keeps the ML contract at the analytics layer, and writing gold makes decisions "
             "consumable by Streamlit and the menu without coupling to the training process."),
        ],
        "excerpts": [("pipeline/ml/run_engine.py", 1, 120)],
    },
    {
        "path": "pipeline/streamlit_app",
        "title": "Streamlit — Docker-stack command center",
        "sections": [
            ("What it does",
             "A low-code operational dashboard over Trino: 24h revenue/units, inventory variance, promoted "
             "count, anomaly feed, digital menu cards and stockout forecasts."),
            ("How it works",
             "`app.py` opens a cached Trino connection, runs SQL against marts/gold and auto-refreshes with "
             "`st.fragment(run_every=...)`. Each panel degrades to a caption while tables are being created."),
            ("Why this approach",
             "Streamlit is the fastest way to expose the lakehouse without a second frontend build. It reads "
             "the same gold/dbt tables as the React app, so both runtimes agree on the analytical truth."),
        ],
        "excerpts": [("pipeline/streamlit_app/app.py", 1, 110)],
    },
    {
        "path": "pipeline/dbt",
        "title": "dbt — analytics engineering project",
        "sections": [
            ("What it does",
             "Holds dbt profiles, sources, staging views, finance/sales/depletion marts, seeds and schema "
             "tests for both the Trino Docker target and the local DuckDB target."),
            ("How it works",
             "`profiles.yml` defines `trino` and `local`; `schema.yml` declares sources with DuckDB external "
             "locations and column tests; marts are built from the seeds and staging views. `run_local_dbt.py` "
             "exports Iceberg snapshots to Parquet and runs `dbt build` on DuckDB."),
            ("Why this approach",
             "dbt makes transformations reviewable, testable and engine-independent. The same SQL runs on "
             "Trino in Docker and DuckDB locally, so the demo exercises the real dbt project without a "
             "cluster."),
        ],
        "excerpts": [("pipeline/dbt/ventory_dbt/dbt_project.yml", 1, 40),
                     ("pipeline/dbt/ventory_dbt/models/marts/fct_inventory_depletion.sql", 1, 60),
                     ("pipeline/dbt/ventory_dbt/models/schema.yml", 1, 70)],
    },
    {
        "path": "pipeline/dbt/ventory_dbt",
        "title": "dbt project — models, seeds, tests",
        "sections": [
            ("What it does",
             "The dbt project itself: 6 models, 3 seed files and 10 data tests, with staging and marts "
             "schemas generated by a custom macro."),
            ("How it works",
             "Staging deduplicates at-least-once POS deliveries and filters impossible scale readings; marts "
             "build menu economics, hourly sales velocity and inventory depletion. Seeds are generated from "
             "`pipeline/ventory/catalog.py`."),
            ("Why this approach",
             "Separating staging from marts keeps dedupe/validation reusable and business logic explicit. "
             "Seeds make the recipe BOM and menu master data versioned with the SQL, so tests can assert "
             "referential integrity."),
        ],
        "excerpts": [("pipeline/dbt/ventory_dbt/models/staging/stg_pos_order_lines.sql", 1, 40),
                     ("pipeline/dbt/ventory_dbt/models/marts/dim_menu_economics.sql", 1, 30)],
    },
    {
        "path": "pipeline/contracts",
        "title": "Contracts — Kafka JSON Schemas",
        "sections": [
            ("What it does",
             "Versioned Draft 2020-12 schemas for `pos.transaction` v2 and `iot.scale.reading` v3."),
            ("How it works",
             "`pipeline/ventory/contracts.py` loads them once, validates sampled payloads per micro-batch and "
             "exposes contract metadata on `/api/platform`. The schema files can be published to a registry."),
            ("Why this approach",
             "Contracts catch producer/consumer drift before data lands in bronze. They are plain JSON "
             "Schema — portable, reviewable and independent of Python or Kafka vendor SDKs."),
        ],
        "excerpts": [("pipeline/contracts/pos_transaction.schema.json", 1, 90),
                     ("pipeline/contracts/iot_scale_reading.schema.json", 1, 70)],
    },
    {
        "path": "pipeline/tests",
        "title": "Pipeline tests — domain and data-platform guarantees",
        "sections": [
            ("What it does",
             "25 tests: streams/twin/payload contracts, LightGBM accuracy and quantile ordering, Prophet, "
             "stockout interpolation, optimiser rules, anomaly detectors, dbt dedupe, Iceberg append/expiry, "
             "what-if reproducibility, JSON-Schema contracts and 18 quality checks."),
            ("How it works",
             "Tests use fixed dates (a Monday) and seeded RNGs, an in-memory DuckDB dbt runner, a temporary "
             "Iceberg SQL catalog and small pandas frames. The quality tests prove both clean-batch pass and "
             "bad-data failure paths."),
            ("Why this approach",
             "Deterministic domain tests catch regressions without Docker/Kafka. They are fast enough for CI "
             "and exercise the same modules used by the live app and the services."),
        ],
        "excerpts": [("pipeline/tests/test_quality.py", 1, 80),
                     ("pipeline/tests/test_forecasting_and_optimizer.py", 1, 90)],
    },
    {
        "path": "pipeline/scripts",
        "title": "Pipeline scripts — dbt, seeds, PDFs",
        "sections": [
            ("What it does",
             "`run_local_dbt.py` simulates the twin, exports Iceberg Parquet and runs a real `dbt build`; "
             "`export_seeds.py` regenerates dbt seeds from the catalog; `generate_folder_pdfs.py` (root "
             "scripts/) renders these guides."),
            ("How it works",
             "`run_local_dbt` swaps the engine warehouse, ticks the engine, exports bronze/silver Parquet, "
             "sets DuckDB/Trino env and invokes the dbt CLI. Seeds are written with `csv.DictWriter` from "
             "catalog objects so master data has one source of truth."),
            ("Why this approach",
             "Running the real dbt CLI (not a mock) is the strongest evidence the project's transformations "
             "work. Exporting pyiceberg snapshots to Parquet lets DuckDB execute the same SQL without Trino."),
        ],
        "excerpts": [("pipeline/scripts/run_local_dbt.py", 1, 90),
                     ("pipeline/scripts/export_seeds.py", 1, 40)],
    },
    {
        "path": "pipeline/infra",
        "title": "Infra — containers and Trino catalog",
        "sections": [
            ("What it does",
             "Dockerfiles for the Python services and Spark, plus the Trino Iceberg REST catalog config."),
            ("How it works",
             "The Python image installs `libgomp1` (LightGBM) and pipeline requirements; the Spark image "
             "downloads Iceberg/Kafka/S3 jars and runs `local[*]`; Trino points at the Iceberg REST catalog "
             "and MinIO with native S3."),
            ("Why this approach",
             "Pinned open-source images and small purpose-built images keep the stack reproducible. Spark is "
             "local within its container to fit a single machine; Trino's native S3 avoids a Hadoop "
             "dependency."),
        ],
        "excerpts": [("pipeline/infra/python/Dockerfile", 1, 20),
                     ("pipeline/infra/spark/Dockerfile", 1, 30),
                     ("pipeline/infra/trino/catalog/iceberg.properties", 1, 20)],
    },
    {
        "path": "scripts",
        "title": "Root scripts — setup, run, documentation",
        "sections": [
            ("What it does",
             "`setup.sh` installs uv/Python 3.11/venvs/Node/Yarn/MongoDB and frontend deps; `dev.sh` starts "
             "MongoDB, FastAPI and Vite; `generate_folder_pdfs.py` produces these guides."),
            ("How it works",
             "Setup uses apt only for missing `libgomp1`/venv/make/curl, installs everything else under "
             "`~/.local`, writes `scripts/local.env`, and copies `.env.example`. Dev detects available memory, "
             "sets sequential store boot when needed, starts processes and traps Ctrl-C."),
            ("Why this approach",
             "A clean clone must be runnable on an apt machine without Docker or system pollution. User-space "
             "installs plus one sudo prompt is the smallest reproducible footprint; the scripts are also the "
             "executable documentation."),
        ],
        "excerpts": [("scripts/setup.sh", 1, 130), ("scripts/dev.sh", 1, 60)],
    },
    {
        "path": "windows",
        "title": "Windows — double-click launchers",
        "sections": [
            ("What it does",
             "`Setup-Ventory.bat` installs Python/Node/MongoDB via winget and builds the app; "
             "`Start-Ventory.bat` starts MongoDB + FastAPI and opens the browser; `Configure-Gmail.bat` "
             "writes SMTP settings; `Rebuild-UI.bat` rebuilds the frontend; `Stop-Ventory.bat` stops processes."),
            ("How it works",
             "Batch starts `mongod` and Uvicorn, waits for `/api/health`, and opens `http://127.0.0.1:8001/`. "
             "FastAPI serves `frontend/dist`, so the browser needs only one port. Gmail uses a Google App "
             "Password written to `backend/.env`."),
            ("Why this approach",
             "The app is client-server, so double-clicking `index.html` cannot work. A batch launcher gives a "
             "double-click experience without WSL or daily CLI, while keeping the same backend/UI and logs."),
        ],
        "excerpts": [("windows/Start-Ventory.bat", 1, 80),
                     ("windows/Configure-Gmail.bat", 1, 90)],
    },
    {
        "path": "docs",
        "title": "Docs — pitch and archived platform notes",
        "sections": [
            ("What it does",
             "`PITCH_SCRIPT.md` is a 3-minute demo script; `archive/PLATFORM_TEMPLATE.md` preserves the "
             "original Emergent build-pod notes for provenance and is not a local run guide."),
            ("How it works",
             "The pitch follows problem → architecture → anomaly → menu reaction → measured impact → close, "
             "with the exact UI actions and metrics."),
            ("Why this approach",
             "A scripted narrative keeps demos honest and repeatable. Archiving platform notes avoids mixing "
             "old `/app`/supervisor assumptions with the standalone setup."),
        ],
        "excerpts": [("docs/PITCH_SCRIPT.md", 1, 40)],
    },
    {
        "path": "memory",
        "title": "Memory — internal specification capsule",
        "sections": [
            ("What it does",
             "A compact internal spec of the engine loop, API, routes, tests and v2 features for future "
             "maintainers."),
            ("How it works",
             "It records tick timing, hour-close behavior, lakehouse path, Mongo collections, API shapes and "
             "how to run tests/dbt."),
            ("Why this approach",
             "A short capsule is faster to load than the full README and keeps operational invariants explicit "
             "for contributors."),
        ],
        "excerpts": [("memory/SPEC.md", 1, 45)],
    },
    {
        "path": "tests",
        "title": "Browser test scaffolding — Playwright",
        "sections": [
            ("What it does",
             "Playwright config and shared helpers for browser checks against `http://localhost:3000`."),
            ("How it works",
             "One worker, desktop/mobile Chromium projects and helper functions for waiting/dismissing toasts. "
             "The suite is scaffolding; the primary automated gates are the pipeline and API pytest suites."),
            ("Why this approach",
             "Browser tests are valuable but require a running UI and backend. Keeping the config ready lets "
             "E2E checks be added without rebuilding the harness; CI avoids them to stay fast and hermetic."),
        ],
        "excerpts": [("tests/playwright.config.ts", 1, 55), ("tests/fixtures/helpers.ts", 1, 40)],
    },
    {
        "path": "test_reports",
        "title": "Test reports — prior validation evidence",
        "sections": [
            ("What it does",
             "JSON reports from two earlier validation iterations on the hosted build (12 checks and 18 checks, "
             "including browser flows, email sends, multi-store and planner)."),
            ("How it works",
             "Each file lists criteria, lane, status and evidence. They are historical artefacts, not a live "
             "test harness; the current hermetic suites live in `backend/tests` and `pipeline/tests`."),
            ("Why this approach",
             "Retaining evidence makes the project's validation history auditable without implying the "
             "hosted environment is still required."),
        ],
        "excerpts": [("test_reports/iteration_2.json", 1, 60)],
    },
    {
        "path": "frontend/src/components/ui",
        "title": "UI primitives — vendored shadcn/base-ui",
        "sections": [
            ("What it does",
             "Accessible dialogs, menus, selects, tabs, tables, inputs and toasts generated from the "
             "shadcn/base-ui template."),
            ("How it works",
             "The wrappers forward props to base-ui primitives and apply Tailwind theme tokens. The app uses "
             "only the subset it needs; unused primitives remain available for future screens."),
            ("Why this approach",
             "Vendoring primitives keeps the UI self-contained (no runtime component CDN) and consistent with "
             "the design system. They are treated as template code and not modified unless a concrete "
             "accessibility/behavior bug requires it."),
        ],
        "excerpts": [("frontend/src/components/ui/button.tsx", 1, 70),
                     ("frontend/src/components/ui/table.tsx", 1, 60)],
    },
]


def build_pdf(folder: dict) -> Path:
    path_text = folder["path"]
    target_dir = ROOT if path_text == "." else ROOT / path_text
    target = target_dir / "PROJECT_GUIDE.pdf"
    doc = SimpleDocTemplate(str(target), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"{folder['title']} — Ventory Yield Engine",
                            author="Ventory Yield Engine")
    story = [
        _para(folder["title"], "VTitle"),
        _para(f"Folder: <font name='Courier'>{path_text}</font> · generated {GENERATED} · "
              "Ventory Yield Engine", "VSub"),
        _para("This guide explains what the folder does, how the implementation works, and why this "
              "approach was selected. Code excerpts are line-numbered and truncated to the most relevant "
              "range. It is generated from the source tree by <font name='Courier'>scripts/generate_folder_pdfs.py</font>.",
              "Smallv"),
        Spacer(1, 4 * mm),
    ]
    for heading, body in folder["sections"]:
        story.append(_para(heading, "H1v"))
        story.append(_para(body))
    story.append(_para("Files in this folder", "H1v"))
    rows = [["File", "Lines", "Purpose"]]
    for p in sorted(target_dir.iterdir()):
        if p.is_file() and p.name != "PROJECT_GUIDE.pdf":
            try:
                n = sum(1 for _ in p.open("rb"))
            except OSError:
                n = 0
            rows.append([p.name, str(n), "source/config" if p.suffix not in (".pdf",) else "document"])
        elif p.is_dir():
            rows.append([p.name + "/", "-", "subfolder (has its own guide)"])
    table = Table(rows, colWidths=[80 * mm, 18 * mm, 70 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(table)
    story.append(PageBreak())

    story.append(_para("Key code excerpts", "H1v"))
    story.append(_para("The excerpts below are the parts most useful for understanding the folder's "
                      "contract and trade-offs. Use the file names to open the full source."))
    for item in folder.get("excerpts", []):
        rel, start, max_lines = item
        file_path = ROOT / rel
        blocks = _code_block(file_path, start, max_lines)
        if blocks:
            story.extend(blocks)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return target


if __name__ == "__main__":
    for folder in FOLDERS:
        out = build_pdf(folder)
        print(f"wrote {out.relative_to(ROOT)}")
