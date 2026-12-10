# Ventory Plus · Predictive restaurant inventory

When tuna is close to expiry, which dish should a kitchen promote, at what discount, and with what effect on margin? Ventory joins point-of-sale tickets with smart-scale readings, forecasts consumption for **14 ingredients**, and explains each menu decision. A second simulated kitchen receives the same underlying demand so managers can measure what the policy changes.

![Command Center showing an offline scale, manager email drill and a Spicy Tuna Roll discounted from $17 to $15.30](docs/screenshots/Ventory_Command_Center.webp)

## What changed in a reproducible shift?

In a **24-hour Downtown Loop replay** starting 2 March 2026 at 10:30 (seed **42**), the optimiser discounted surplus, protected scarce ingredients and replenished stock early. A tuna discrepancy was injected halfway through the shift.

| Simulated outcome | Reactive kitchen | Managed kitchen | Difference |
|---|---:|---:|---:|
| Revenue | $6,668.50 | $7,333.20 | **+$664.70** |
| Margin after ingredient cost, waste and shrinkage | $5,119.80 | $5,622.59 | **+$502.79** |
| Expired stock at cost | $40.51 | $28.91 | **−$11.60** |
| Unfilled demand at menu price | $540.00 | $0.00 | **−$540.00** |

This run produced **502 POS lines, 1,008 scale readings and 1,008 reconciled rows**. The screenshots illustrate other live simulations with different stores and durations. The table reports the fixed replay that anyone can reproduce.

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
| **What-If Planner** | Change stock targets by category and move the delivery time. Replay **1–7 days** across **3 demand scenarios**, and compare both models side by side before applying a plan. |
| **Shift Report** | Review orders, promotions, prevented stockouts, anomalies and margin uplift for the selected store. Use **Email to manager** to send the summary. |

**Compare a decision.** In **What-If Planner**, choose a store, adjust a stock target or delivery hour, and run the projection. The grouped bars show **2 models × 2 plans** against identical customer orders. Switch the metric between gross margin, waste, lost sales, revenue, purchase cost and stockout hours. Select either model for the ingredient breakdown. Menu prices stay fixed so the comparison isolates forecast-driven emergency ordering. To use a model live, open **Spoilage Matrix → Live forecast model for this store**. Each store starts with LightGBM when the server starts.

**Try a live manager alert.** In **Command Center → Manager drill**, choose **Shrinkage / theft** or **Cooler failure**, select an ingredient, and click **Inject & email now**. The next critical detection at that store triggers an immediate alert. Routine critical alerts are batched to at most **one email every 5 minutes**, with a **30-minute** repeat window per problem. The default transport saves messages to `.dev/outbox`. Configure SMTP for inbox delivery, then use **Save recipient** and **Test email** to verify the route.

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

## How the architecture works

```mermaid
flowchart TD
    Twin["Simulated POS and smart scales"] --> Local["Local per-store engine"]
    Twin --> Kafka["Kafka topics"]
    Local --> UI["FastAPI and React · MongoDB operational records"]
    Local --> Ice["Local Iceberg snapshots"]
    Ice --> Replay["Parquet export · dbt on DuckDB"]
    Kafka --> Spark["Spark Structured Streaming"]
    Spark --> Lake["Iceberg on MinIO"]
    Lake --> SQL["Trino and dbt marts"]
    SQL --> Worker["ML worker"]
    Worker --> Gold["Gold decisions served through Streamlit"]
```

The laptop dashboard runs three stores in-process with sequential model startup. The standalone replay builds the same six SQL models with the dbt CLI. The single-kitchen Compose deployment runs the broker, streaming processor and object store as separate services. Both paths share the recipe catalog, forecasting code and optimiser.

### From a scale reading to a decision

```mermaid
flowchart TD
    Sales["POS portions × recipe quantity"] --> Compare["Compare expected and measured usage"]
    Scale["Scale weight change in ingredient units"] --> Compare
    Compare --> Incident["Investigate unexplained depletion"]
    Compare --> Hour["Ingredient-hour usage and closing stock"]
    Hour --> Forecast["36-hour consumption forecast"]
    Forecast --> Risk["Check arrival times and lot expiry"]
    Risk --> Menu["Promote surplus or protect scarce stock"]
    Risk --> Order["Simulate an emergency order"]
```

**Why event time matters.** A late scale reading changes its own depletion estimate and the next reading's estimate. Spark recomputes the affected minutes and updates the alert. Business keys make retries safe. The hourly mart uses the last observed stock level so a late-hour delivery appears in closing inventory.

**Why forecast ranges matter.** LightGBM learns from demand lags and rolling averages. Calendar quantiles estimate consumption from the same ingredient, hour and weekday/weekend group. Both supply low, median and high forecasts to the same inventory policy. The policy walks consumption forward to each scheduled arrival, so a **14:40** delivery cannot cover a **14:10** shortage. Full mode also fits Prophet to store order volume. When several dishes need scarce beef, the optimiser protects the dish earning the highest margin per unit of beef.

## How well does the forecast work?

Across **3 stores × 2 forecast origins × 36 hours × 14 ingredients = 3,024 held-out predictions**, calendar quantiles recorded **21.67% cost-weighted WAPE**, compact LightGBM **28.10%**, and repeating the same hour from the previous week **27.48%**. Lower is better. Weighting errors by ingredient cost puts kilograms of tuna and individual buns on a common dollar scale. The nominal 80% intervals covered **72.62%** of observations for calendar quantiles and **74.60%** for LightGBM. Both underestimated uncertainty on these synthetic histories. The replay's margin gain measures the combined ordering and menu policy.

**Verification.** The repository includes **30 pipeline tests**, **29 API tests**, a **22-node dbt build** (3 seeds, 6 models, 13 tests), a Spark/Iceberg replay for late and duplicate readings, native Windows replay and benchmark checks, and Chromium tests for store switching, menu explanations and model comparison. [CI results](https://github.com/vj0212/Ventory_Plus/actions/workflows/ci.yml) · [Verification guide](test_reports/README.md) · [MIT license](LICENSE)
