# Ventory Plus · Predictive restaurant inventory

Ventory turns POS tickets and smart-scale readings into decisions a kitchen manager can inspect. It estimates when an ingredient will run out, identifies unexplained depletion, and ranks dishes by the margin and perishable stock they can recover. A second kitchen receives the same underlying customer demand so the cost of changing the menu can be measured.

## What the project delivers

| Question | Evidence the system uses | Decision or output |
|---|---|---|
| Where did the tuna go? | Portions sold × recipe quantity, compared with measured depletion | An ingredient-level residual and an incident for investigation |
| Can the kitchen serve the next rush? | Hourly consumption quantiles, on-hand stock and scheduled arrivals | A stockout time and, in the live twin, a simulated emergency purchase order |
| Which dish should the manager promote? | Lot expiry, forecast consumption, recipe cost and contribution margin | A ranked menu with a reason and a proposed discount of 10–30% |
| Did the policy help? | Matched customer arrivals and separate FIFO inventory ledgers | Revenue, waste, lost sales and margin for both policies |
| Can the result be audited? | Two versioned event contracts, Iceberg snapshots and tested SQL marts | Source-to-mart lineage, queryable data and a repeatable local replay |

The three live store profiles represent a lunch-heavy downtown restaurant, an airport outlet and a suburban dinner trade. Each has its own menu, demand curve, pricing and inventory targets. The shared catalog contains **14 ingredients**.

## Run it locally

Download and extract this repository using **Code → Download ZIP**, or clone it with Git. For a first run on a moderate laptop, **start with the 24-hour replay**. It exercises ingestion, reconciliation, Iceberg, dbt and the menu policy on CPU with a single store. Python 3.11 is sufficient with the platform prerequisites in the setup guide.

| Experience | Terminal from repository root | Windows folder |
|---|---|---|
| **Reproduce the shift** | `bash scripts/replay.sh` | `windows\Replay-Ventory.bat` |
| **Score the forecast** | `bash scripts/benchmark.sh` | `windows\Benchmark-Ventory.bat` |
| **Open the interactive dashboard** | Ubuntu/WSL2: `bash scripts/setup.sh`, then `bash scripts/dev.sh` | `windows\Setup-Ventory.bat`, then `windows\Start-Ventory.bat` |
| **Stop the dashboard** | Ctrl+C in the launcher terminal | `windows\Stop-Ventory.bat` |

The first two launchers create isolated Python environments and can run without MongoDB, Node, Docker or cloud credentials. The replay prints the directory containing its Iceberg warehouse, Parquet exports, DuckDB database and dbt artifacts. The dashboard serves React and FastAPI together at **http://127.0.0.1:8001/**. Sequential training and compact models are the launch defaults. Installation, OpenMP prerequisites, full-model settings, Windows dependency updates and Compose commands are in [SETUP.md](SETUP.md).

## How the architecture fits together

The local and distributed runtimes share a kitchen model, recipe catalog, forecasting code and menu optimiser. Each runtime has its own ingestion and serving path.

```mermaid
flowchart TD
    Twin["Kitchen twin and payload factory"]
    Twin --> Local["In-process POS and scale events"]
    Twin --> Broker["Kafka topics"]
    Local --> Engine["Per-store reconciliation and forecasting"]
    Engine --> Desk["FastAPI and React command center"]
    Engine --> Snap["Local Iceberg snapshots"]
    Engine --> LocalSQL["DuckDB over recent events"]
    Snap --> Replay["Parquet export and dbt-duckdb replay"]
    Broker --> Spark["Spark Structured Streaming"]
    Spark --> Ice["Iceberg REST catalog and MinIO"]
    Ice --> Trino["Trino and dbt marts"]
    Trino --> ML["Forecast and menu worker"]
    ML --> Gold["Gold decision tables"]
    Gold --> Dashboard["Streamlit via Trino"]
```

**Laptop runtime.** The replay runs one store to completion. The interactive app runs three stores and keeps operational records in MongoDB. Its hourly SQL executor renders the six shared model files against in-memory data. The separate replay invokes the actual dbt CLI over exported Iceberg data. Browser routes load on demand, and local email delivery uses a file outbox.

**Distributed runtime.** The Compose producer emits events from one kitchen. Spark consumes both topics, writes keyed bronze records, and reconciles by event time. Trino exposes Iceberg to dbt and the ML worker. The worker uses the latest reconciled scale time as its clock, because the producer advances faster than wall time. It appends menu and stockout decisions to gold. Streamlit reads those tables. Spark runs on two local worker threads. The first container build compiles the pinned upstream MinIO server and client sources.

## How an event becomes a menu decision

```mermaid
flowchart TD
    POS["POS order line"] --> Recipe["Expand portions through recipe quantities"]
    IoT["Scale weight and timestamp"] --> Delta["Convert weight to units and compare readings"]
    Recipe --> Window["Reconcile ingredient and time window"]
    Delta --> Window
    Window --> Residual["Measured minus expected usage"]
    Residual --> Alert["Investigate shrinkage or temperature breach"]
    Window --> Hour["Hourly depletion and closing stock"]
    Hour --> Forecast["Forecast the next 36 hours"]
    Forecast --> Risk["Compare depletion with delivery and lot expiry"]
    Risk --> Menu["Promote, protect margin, mark sold out or keep active"]
```

- **Identity and replay.** POS lines retain the full transaction UUID and line index. In the single-kitchen Spark path, a scale reading is keyed by device and event time. Reprocessing a batch upserts existing business keys. A late reading can alter the following reading's delta, so Spark rebuilds the affected minutes using the preceding observation and corrects the corresponding alert.
- **Analytical grain.** Sales are aggregated by item-hour and depletion by ingredient-hour. The inventory mart takes the last observed on-hand quantity in event time. A delivery late in the hour can raise closing stock above the earlier low. Grain and reconciliation checks run with the dbt build.
- **Forecasting.** Three LightGBM quantile heads estimate p10, p50 and p90 from calendar features, lagged consumption and a rolling mean. Forecasts feed forward over 36 hours. In full mode Prophet also models store order volume. The optimiser accrues consumption up to each delivery instant, so a truck arriving at 14:40 cannot cover a shortage at 14:10.
- **Menu economics.** If beef is scarce, the policy protects dishes with the highest margin per unit of beef. When a lot is likely to expire inside the forecast horizon, it can promote recipes that use it. A manager can inspect the driver, estimated stockout time, discount and resulting price.

## Why the decisions matter

### A matched 24-hour replay

Downtown Loop starts at **10:30 on 2 March 2026**, seed **42**, in compact mode. Both kitchens receive the same underlying demand. The managed kitchen may change availability, substitute dishes, discount surplus and replenish early. The replay injects a tuna discrepancy halfway through the shift.

| Simulated outcome | Reactive kitchen | Managed kitchen | Change |
|---|---:|---:|---:|
| Revenue | $6,668.50 | $7,333.20 | +$664.70 |
| Ledger margin after COGS, waste and shrink | $5,119.80 | $5,622.59 | +$502.79 |
| Expired stock at ingredient cost | $40.51 | $28.91 | −$11.60 |
| Unfilled demand at menu price | $540.00 | $0.00 | −$540.00 |

The same run exported **502 POS lines, 1,008 scale readings and 1,008 reconciled rows**. The real dbt build completed **22 nodes** across three seeds, six models and thirteen data tests. The dollar deltas describe this synthetic shift. Lost sales and revenue are separate ledger measures and should not be added together. Actual supplier fees, labour and customer price sensitivity would change a deployment decision.

### Can the forecast beat last week?

The benchmark uses **3 stores × 2 forecast origins × 36 hours × 14 ingredients = 3,024 predictions**. Each fit sees only history before its origin. The baseline repeats the value from the same hour one week earlier. Absolute error and actual usage are multiplied by ingredient unit cost before aggregation, so a kilogram of tuna and one brioche bun contribute on a common dollar scale.

| Metric | Compact LightGBM | Same hour last week |
|---|---:|---:|
| Cost-weighted WAPE, lower is better | 28.10% | **27.48%** |
| Observations within p10–p90 | 74.60% | — |

The weekly baseline won by **0.62 percentage points** on these seeded histories. The nominal 80% interval covered 74.60% of observations. This limits how confidently the upper consumption estimate can size an order. The policy replay measures the combined effect of replenishment and menu rules. It cannot attribute the margin gain to the forecast alone.

## Verification and scope

| Check | What it establishes |
|---|---|
| 28 pipeline tests and 28 API tests | Forecast ordering, arrival timing, spoilage, reconciliation, store planning, API contracts and alert behaviour. API tests use isolated Mongo and email doubles. |
| Local Spark + Iceberg integration | An out-of-order scale reading and a repeated batch leave three bronze keys, corrected depletion of 0, 6 and 1 units, and two valid alerts. |
| Frontend typecheck and production build | Seven dashboard routes compile and the built UI can be served alongside the API. |
| Seeded replay and rolling-origin benchmark | Raw exports, mart tests, policy ledgers and forecast errors can be reproduced independently of the browser. |

All demand, lots, customers and sensors are simulated. The distributed demonstration is single-kitchen. The live engine also supports rolling detectors for heartbeat and demand spikes. The downloadable application assumes a trusted local operator. Real point-of-sale integration, multi-tenant access control and field validation would be separate deployment work.

## Explore the implementation

| Path | Responsibility |
|---|---|
| [pipeline/ventory](pipeline/ventory) | Kitchen twin, contracts, forecasts, policy, quality checks and Iceberg access |
| [streaming](pipeline/streaming) · [producers](pipeline/producers) | Kafka payloads, Spark processing and late-event handling |
| [dbt project](pipeline/dbt/ventory_dbt) · [ML worker](pipeline/ml) | SQL transformations, assertions and distributed decision publishing |
| [backend](backend) · [frontend](frontend) | Per-store engine, API, alerts and interactive command center |
| [scripts](scripts) · [windows](windows) | Local setup, replay, evaluation and launchers |
| [verification workflow](.github/workflows/ci.yml) | Python, frontend, dbt, Spark replay, Windows launcher and Compose checks |

[MIT License](LICENSE)
