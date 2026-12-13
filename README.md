# Ventory Plus · Predictive restaurant inventory

When tuna is close to expiry, which dish should a kitchen promote, at what discount, and with what effect on margin? Ventory joins point-of-sale tickets with smart-scale readings, forecasts consumption for **14 ingredients**, and explains each menu decision. A second simulated kitchen receives the same underlying demand so managers can measure what the policy changes.

![Command Center showing an offline scale, manager email drill and a Spicy Tuna Roll discounted from $17 to $15.30](docs/screenshots/Ventory_Command_Center.webp)

[Read the illustrated stakeholder guide (PDF)](For%20stakeholder/Ventory-Stakeholder-Guide.pdf)

## What changed in a reproducible shift?

In a **24-hour Downtown Loop replay** starting 2 March 2026 at 10:30 (seed **42**), the optimiser discounted surplus, protected scarce ingredients and replenished stock early. A tuna discrepancy was injected halfway through the shift.

| Simulated outcome | Reactive kitchen | Managed kitchen | Difference |
|---|---:|---:|---:|
| Revenue | $7,439.50 | $7,969.30 | **+$529.80** |
| Margin after ingredient cost, waste and shrinkage | $5,753.99 | $6,172.94 | **+$418.95** |
| Expired stock at cost | $18.88 | $11.62 | **−$7.26** |
| Unfilled demand at menu price | $703.50 | $63.00 | **−$640.50** |

**Availability drove the largest operational change.** Unfilled demand fell by $640.50, and expiry cost fell by $7.26. Both kitchens receive identical arrivals, basket sizes, and underlying dish and substitution preferences. Promotions and availability can change which items end up on the bill. At menu prices, the total value of fulfilled and unfilled items rose by $79.00. Together, **$79.00 + $640.50 − $189.70 in extra discounts = $529.80 in additional net revenue**. Margin also accounts for ingredient cost, waste and shrinkage.

This run produced **555 POS lines, 1,008 scale readings and 1,008 reconciled rows**. The screenshots illustrate other live simulations with different stores and durations. The table reports the fixed replay that anyone can reproduce.

## Run it on a laptop

Download the ZIP from **Code → Download ZIP**, extract it and start with the replay. It runs one kitchen on CPU and writes Iceberg data, Parquet exports and a queryable DuckDB database. The replay and benchmark need Python 3.11 and the platform prerequisites in [SETUP.md](SETUP.md).

| Experience | Terminal from repository root | Windows launcher |
|---|---|---|
| Reproduce the 24-hour shift | `bash scripts/replay.sh` | `windows\Replay-Ventory.bat` |
| Benchmark the forecast | `bash scripts/benchmark.sh` | `windows\Benchmark-Ventory.bat` |
| Open the live dashboard | Ubuntu/WSL2: `bash scripts/setup.sh`, then `bash scripts/dev.sh` | `windows\Setup-Ventory.bat`, then `windows\Start-Ventory.bat` |

The dashboard opens at **http://127.0.0.1:8001/**. Stop it with Ctrl+C or `windows\Stop-Ventory.bat`. The setup guide also covers full models, SMTP and the optional Docker stack.

## What managers can do

| View | Decision or action |
|---|---|
| **Command Center** | Watch sales, orders, sensor events and menu actions together. Pause, change speed from 1× to 20×, retrain, or inject shrinkage, a cooler failure, a demand spike or an offline sensor. |
| **Spoilage Matrix** | Choose the store’s live forecast model, then select an ingredient to compare on-hand quantity, expiry, waste exposure and projected stockout time under median and high consumption. |
| **Digital Menu** | See which dishes are promoted, hidden, sold out or available. Inspect price, portions, margin and the reason for each action. The tuna roll above gets a **10%** discount because **0.6 kg** of tuna is at risk. |
| **Pipeline** | Trace POS and scale data through reconciliation and hourly marts. Inspect data quality, model runs and Iceberg snapshots, or query the local warehouse with read-only SQL. |
| **Business Impact and Stores** | Compare waste, margin, lost sales and promotions against the reactive kitchen. Switch among **3 stores** with different menus and demand patterns to see where a policy helps. |
| **What-If Planner** | Change stock targets by category and move the delivery time. Replay **1–7 days** across **3 demand scenarios**, and compare three ingredient forecasters side by side before applying a plan. |
| **Shift Report** | Review orders, promotions, prevented stockouts, anomalies and margin uplift for the selected store. Use **Email to manager** to send the summary. |

**Compare a decision.** The planner evaluates **3 models × 2 plans** against identical customer draws and fixed prices. Select typical (p50) or high (p90) hourly demand for emergency ordering. Compare margin, waste, lost sales, revenue, purchases and ingredient stockout hours in the chart and table, then inspect the ingredient breakdown. Applying a plan changes stock targets and delivery time. Choose the store’s live forecaster separately in **Spoilage Matrix**. LightGBM is the startup default.

**Try a live manager alert.** In **Command Center → Manager drill**, choose **Shrinkage / theft** or **Cooler failure**, select an ingredient, and click **Inject & email now**. The matching detection for that ingredient or cooler triggers an immediate alert. Routine critical alerts are batched to at most **one email every 5 minutes**, with a **30-minute** repeat window per problem. The default transport saves messages to `.dev/outbox`. Configure SMTP or [Resend over HTTPS](SETUP.md#https-email) for inbox delivery, then use **Save recipient** and **Test email** to verify the route.

<details>
<summary><strong>View the dashboard screenshots</strong> · inventory, menu, operations and planning</summary>

| Live sales and event stream | Ingredient stockout and expiry forecasts |
|---|---|
| ![Command Center sales velocity and event stream](docs/screenshots/Ventory_Yield_Engine.webp) | ![Spoilage Matrix with chicken depletion forecast](docs/screenshots/Ventory_Spoilage_Matrix.webp) |
| **Digital menu with prices and decision reasons** | **Pipeline telemetry and Iceberg snapshots** |
| ![Menu cards with available portions and pricing](docs/screenshots/Ventory_Digital_Menu.webp) | ![Pipeline topology, topic counts and lakehouse tables](docs/screenshots/Ventory_Pipeline.webp) |
| **Business impact over 166 simulated hours** | **Fleet comparison across three stores** |
| ![Reactive and managed waste and revenue curves](docs/screenshots/Ventory_Business_Impact.webp) | ![Downtown, airport and suburban store ledgers](docs/screenshots/Ventory_Stores.webp) |
| **Seven-day ordering scenario** | **Airport shift report and email action** |
| ![Proposed stock levels increase projected waste and stockout hours](docs/screenshots/Ventory_What-If_Planner.webp) | ![Airport shift report with margin uplift, lost sales avoided and email button](docs/screenshots/Ventory_Shift_Report.webp) |

</details>

## How data reaches a manager

```mermaid
flowchart TD
    Events["Python and Faker · simulated tickets and scale readings"]
    Events --> Local["Local engine · three store profiles"]
    Events --> Replay["Seeded single-store replay"]
    Events --> Kafka["Docker Compose · Kafka event log"]
    Local --> App["FastAPI and React · decisions and planner"]
    Local --> Records["MongoDB records and local Iceberg snapshots"]
    Replay --> Export["Iceberg → Parquet → dbt on DuckDB"]
    Kafka --> Spark["Spark Structured Streaming · event-time reconciliation"]
    Spark --> Ice["Iceberg tables on MinIO"]
    Ice --> SQL["Trino and dbt · hourly marts"]
    SQL --> Worker["LightGBM and Prophet worker"]
    Worker --> Gold["Gold decision tables → Streamlit"]
```

React drives the interactive simulator. Streamlit gives analysts a lightweight viewer for the Docker worker’s gold tables through Trino. MongoDB stores operational records such as alert history, while both paths can write Iceberg analytical tables.

The laptop engine processes events in memory and runs the shared SQL locally. The standalone replay builds the six models with the dbt CLI. The distributed path uses Kafka for replayable input, Spark for late and duplicate events, Iceberg for versioned tables, and Trino for SQL access to object storage. A late reading changes both its own weight difference and its successor’s. Recomputing the affected minutes keeps the same stock movement from being counted twice.

### How a forecast becomes a decision

```mermaid
flowchart TD
    POS["Tickets × recipe portions"] --> Reconcile["Compare expected and measured usage"]
    Scale["Scale readings"] --> Reconcile
    Reconcile --> Alert["Discrepancy rules → manager alert"]
    Usage["Completed hourly ingredient usage"] --> Select["Live ingredient model · LightGBM, Calendar or Poisson"]
    Orders["Hourly order counts"] --> Select
    Orders --> Prophet["Full mode · Prophet → 24-hour store traffic"]
    Select --> Risk["36-hour depletion bands + lots + timed deliveries"]
    Risk --> Menu["Promote surplus or protect scarce stock"]
    Risk --> PO["Simulated emergency order"]
    Usage --> Planner["Planner · fit all three at the same cutoff"]
    Orders --> Planner
    Planner --> Compare["Matched demand → current vs proposed ledgers"]
```

A lot-level expiry check estimates how much stock will remain unsold. When several dishes compete for a scarce ingredient, the optimiser protects the highest margin per unit. It checks inbound orders at their scheduled times: a 14:40 delivery cannot cover a 14:10 shortage. Anomaly rules separately check unexplained usage, sustained cooler temperature, demand spikes and missing scale readings.

## Which forecast fits the decision?

| Method | Prediction and design choice |
|---|---|
| **LightGBM quantiles** | Boosted trees learn ingredient usage from hour, weekday, lagged consumption and rolling averages. Separate low, median and high estimates feed depletion and reorder decisions. |
| **Calendar quantiles** | Estimate usage from the same ingredient, hour and weekday/weekend group. Sparse groups fall back to broader history. This makes a recurring lunch rush easy to explain. |
| **Poisson regression** | Fit hourly order counts, convert forecast traffic to ingredient quantities using observed usage per order and a recipe-based prior, then use recent held-out errors to estimate uncertainty. |
| **Prophet** | Models daily and weekly patterns in store-wide orders and forecasts the next **24 hours**. It supports the live traffic outlook in full mode and is fitted in the Docker worker. Compact laptop launchers skip Prophet. Set `VENTORY_FAST_BOOT=0` before dashboard startup to enable it. |

**Cost-weighted forecast error** divides the dollar value of absolute ingredient errors by actual ingredient usage at cost. Lower is better. The 36-hour benchmark covers **3 stores × 2 start dates × 14 ingredients**. The planning benchmark evaluates three start dates per store, at each horizon, on synthetic histories.

| Forecast horizon | Ingredient-hours | LightGBM | Calendar | Poisson | Same hour last week |
|---|---:|---:|---:|---:|---:|
| 24 hours | 3,024 | 29.30% | **23.97%** | 24.39% | 31.66% |
| 36 hours | 3,024 | 28.10% | **21.67%** | 23.40% | 27.48% |
| 72 hours | 9,072 | 29.37% | **24.20%** | 24.49% | 31.58% |
| 7 days | 21,168 | 28.95% | 24.75% | **24.46%** | 29.88% |

Calendar led on shorter horizons. At seven days, Poisson’s nominal 80% band contained **79.61%** of observations, versus **71.49%** for Calendar and **76.51%** for LightGBM. These scores measure forecast quality. The shift replay measures the combined effect of ordering and menu decisions. [Per-store benchmark results](test_reports/forecast_benchmark.json)

**Verification.** Seven CI jobs cover **31 pipeline tests**, **30 backend tests**, a **22-node dbt build** (3 seeds, 6 models, 13 tests), Spark/Iceberg replay, Compose configuration, frontend build, native Windows replay and benchmark launchers, and Chromium dashboard journeys. [CI results](https://github.com/vj0212/Ventory_Plus/actions/workflows/ci.yml) · [Verification guide](test_reports/README.md) · [MIT license](LICENSE)
