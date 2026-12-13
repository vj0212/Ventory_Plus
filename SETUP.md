# Running Ventory locally

Download the repository with **Code → Download ZIP** on GitHub and extract it, or clone it with Git. Run the commands from the extracted repository root. The first install needs internet access. All three local modes run on CPU.

## Choose a starting point

| Goal | Linux / macOS terminal | Windows 10/11 x64 |
|---|---|---|
| Run one kitchen for 24 simulated hours, inspect Iceberg exports and build the analytical marts | `bash scripts/replay.sh` | Double-click `windows\Replay-Ventory.bat` |
| Score the three ingredient forecasts across four horizons | `bash scripts/benchmark.sh` | Double-click `windows\Benchmark-Ventory.bat` |
| Explore three live stores in the browser | On Ubuntu 22.04/24.04 or WSL2, run `bash scripts/setup.sh`, then `bash scripts/dev.sh` | Run `windows\Setup-Ventory.bat` once, then `windows\Start-Ventory.bat` |

For the first two rows, install **64-bit Python 3.11** with venv/pip and the Windows Python launcher (`py -3.11 --version`). On Unix, use `PYTHON=python3.11 bash scripts/replay.sh` if `python3` selects another interpreter. LightGBM needs the OpenMP runtime. Install `libgomp1` on Ubuntu, or `libomp` on macOS. Windows users can install the Microsoft Visual C++ 2015–2022 x64 redistributable.

Start with the replay on an 8 GB laptop. It processes one store, trains a 40-tree model per quantile and exits. The benchmark trains one store/fold at a time. Actual memory and disk use depend on the platform, installed wheels and warehouse history. The full Docker platform runs several JVMs and belongs on a machine with more headroom. GPU hardware, a cloud account and real POS devices are optional for all demonstrations.

## Read a replay

The replay prints the revenue reconciliation (menu-value change plus avoided lost sales less additional discounts), its unique output directory, baseline and policy ledgers, Iceberg export counts, the dbt result and the top-selling dishes. Each run has a fresh warehouse and DuckDB file. Run `bash scripts/replay.sh 12` or `windows\Replay-Ventory.bat 12` for a shorter shift. From the replay directory, open `ventory.duckdb` with a DuckDB client and run:

```sql
select event_hour, ingredient_id, theoretical_usage, measured_usage,
       variance_value, closing_on_hand
from marts.fct_inventory_depletion
where ingredient_id = 'tuna'
order by event_hour;
```

The benchmark prints JSON with a row count, cost-weighted WAPE for all three ingredient models and a weekly baseline, interval coverage and each fold's underlying totals. Use the preset to reproduce the figures in the README.

## Open the command center

1. Use the dashboard setup and start commands in the table. On Windows, setup uses winget where available. To use already installed runtimes, run `windows\Setup-Ventory.bat --use-installed`. If installing manually, provide Python 3.11, Node.js 24 LTS, MongoDB Community Server, npm and the VC++ runtime, then rerun setup in a new terminal.
2. Open **http://127.0.0.1:8001/**. FastAPI serves the built React UI on the same port. The API reference is at **/docs**. Check **/api/health** for `"booted": true` after all three stores finish training.
3. Open **Pipeline** for lineage, quality and SQL, **Inventory** for stockout risk, **Digital Menu** for decisions and **Impact** for the matched-demand comparison. The Planner previews changes in par levels and delivery timing.
4. Stop the Unix launcher with **Ctrl+C**. Use `windows\Stop-Ventory.bat` on Windows. A MongoDB service already running on port 27017 can be reused.

Windows logs for a separately launched MongoDB are under `data\mongo`. On Linux use `.dev/mongo/mongod.log` and the launcher terminal. A startup error on 8001 usually means an existing application is listening. Stop the intended instance before restarting. After a Windows update use `Update-Deps.bat` and `Rebuild-UI.bat` before starting again.

Launchers default to sequential store training and fast boot. To also train Prophet and the 220-tree depletion heads, set `VENTORY_FAST_BOOT=0` in the launching shell before start (`set VENTORY_FAST_BOOT=0` in Windows Command Prompt). This increases CPU and memory demand. Local Iceberg snapshots and Mongo records persist. Live simulation clocks restart on a new launch.

The default email transport writes to `.dev/outbox`. For optional Gmail delivery use `windows\Configure-Gmail.bat` after setup and supply your own address and App Password. Keep the command center on loopback. The controls assume a single trusted local operator.

Restart the backend after configuring Gmail. Use **Test email** in Manager Alerts and check the latest entry in **/api/alerts**. Gmail tries the configured port first (587 with STARTTLS or 465 with implicit TLS). A connection failure before submission can use the other port. A certificate failure or rejected password stops the attempt. The log shows the port and failed step. If both connections fail before login, compare on a different network. For an uncertain submission, check Gmail Sent before retrying. Keep App Passwords in your local backend/.env and out of logs and commits.

## Development and the distributed platform

For Python test dependencies and a dedicated pipeline environment, run `bash scripts/setup.sh --dev` on Ubuntu, followed by `make test`. Run `make test-frontend` and `cd frontend && yarn build` for the client. For live UI editing run `yarn dev` in the frontend directory while the API is running. The Vite proxy on port 3000 forwards API requests to port 8001.

With Docker Engine/Desktop and Compose v2 installed:

```bash
docker compose -f pipeline/docker-compose.yml up -d --build
docker compose -f pipeline/docker-compose.yml ps
docker compose -f pipeline/docker-compose.yml logs -f spark-streaming dbt ml-engine
docker compose -f pipeline/docker-compose.yml down
```

Open Streamlit on **8501**, Kafka UI on **8080**, Trino on **8088** and the MinIO console on **9001** (local demo credentials `admin` / `password`). Allow the first dbt build and ML cycle to finish before inspecting gold. The two SQL engines use the same dbt model files. Starting Compose is independent of starting the React dashboard.

### HTTPS email

If Gmail SMTP disconnects, you can opt into sending alerts and reports through Resend over HTTPS. This shares message content and recipients with Resend. Ventory never switches providers automatically.

1. Sign up at [Resend](https://resend.com) with the manager inbox for testing. Create a [sending API key](https://resend.com/api-keys).
2. After setup run `windows\Configure-Resend.bat` or run `python scripts/configure_resend.py` with the backend environment activated. Keep the key local. The default test sender only reaches your account address. To email other recipients, verify your own domain and set `RESEND_FROM` to an address there in `backend/.env`.
3. Restart Ventory. Confirm Manager Alerts shows **resend**, enter the same address and press **Save recipient**. A previously saved recipient overrides the file. Use **Test email**, then **Inject & email now** with a stocked ingredient. The regular Inject anomaly menu observes automatic email cooldowns. Only shrinkage and cooler breaches trigger critical emails.
4. A provider acceptance is separate from inbox delivery. Check the [Resend log](https://resend.com/emails) for delivery or bounce status. To return to Gmail, run the Gmail configuration helper and restart.
