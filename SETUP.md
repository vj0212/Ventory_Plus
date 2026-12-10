# Ventory Yield Engine — complete local setup (single file)

This is the **one file** to follow from a fresh clone to a running UI + backend.
It covers every library and runtime the live app needs. Docker is **not** required for the live app; the optional full lakehouse stack is at the end.

---

## 0. What you will end up with

| Component | URL / path |
|---|---|
| React UI (Vite) | http://localhost:3000 |
| FastAPI backend | http://localhost:8001 |
| Interactive API docs | http://localhost:8001/docs |
| MongoDB | `127.0.0.1:27017`, data in `.dev/mongo/` |
| Local email outbox | `.dev/outbox/*.html` + `*.json` |
| Logs | `.dev/backend.log`, `.dev/frontend.log`, `.dev/mongo/mongod.log` |
| Folder guides | `PROJECT_GUIDE.pdf` in the root and every source folder |

**One command to launch everything:** `make dev`  
**Underlying script:** `scripts/dev.sh`  
**Backend entry file:** `backend/server.py`  
**UI entry file:** `frontend/index.html` → `frontend/src/main.tsx` (routes in `frontend/src/App.tsx`)

---

## 1. Prerequisites

- Ubuntu/Debian Linux (tested on **Ubuntu 24.04**, WSL2 works), **amd64 or arm64**.
- **~2 GB free disk** for Python/Node/MongoDB packages and build artifacts.
- **~3 GB RAM** for the live app (FastAPI + 3 store twins + MongoDB + Vite). The optional Docker stack is a different story — see “RAM reality” below.
- Network access for the first install (PyPI, npm, Node, MongoDB, uv).
- One **sudo prompt** — only for missing system packages (`libgomp1`, `python3-venv`, `make`, `curl`).

### RAM reality: 8 GB is for Docker, not the app

| What you run | Typical RAM | Notes |
|---|---|---|
| **Live app** (`make dev`) | **~1.5–2.5 GB** | Recommended path on an 8 GB laptop. Measured here: FastAPI 314 MB + MongoDB 140 MB + Vite ~300 MB. |
| Live app, full model boot | ~2–2.5 GB peak | 3 stores train sequentially on small VMs (automatic). |
| **Full Docker stack** | **~6–8 GB** | 11 services, including Kafka, Trino, Iceberg REST, Spark (JVM) plus 4 Python services. 8 GB is a conservative, safe number, not a hard requirement. |
| Docker on this Windows host (8 GB total) | Not practical | Windows + Docker Desktop need their own memory; use the native live app instead. |

`scripts/dev.sh` auto-detects available memory: below ~4.5 GB it sets `VENTORY_BOOT_CONCURRENCY=1`, so the three stores train **sequentially** — full LightGBM + Prophet, lower peak memory (~50–90 s first boot on this 3.7 GB WSL machine). On a larger machine all three train in parallel.

```bash
# Absolute minimum memory: small LightGBM, Prophet skipped
VENTORY_FAST_BOOT=1 VENTORY_BOOT_CONCURRENCY=1 make dev

# Full models, painless on 16 GB+
VENTORY_FAST_BOOT=0 VENTORY_BOOT_CONCURRENCY=3 make dev
```

WSL2 on an 8 GB Windows host defaults to ~3.7 GB for Linux. Add swap (file on disk, not more RAM) so a boot spike cannot kill the VM. Create `C:\Users\<you>\.wslconfig`:

```ini
[wsl2]
swap=6GB
# Optional: leave Windows breathing room; uncomment only if you can spare it.
# memory=4GB
```

Then from PowerShell: `wsl --shutdown`, reopen Ubuntu, and run `make dev` again.

Check the basics:

```bash
python3 --version     # 3.10+; setup installs Python 3.11 via uv
git --version
curl --version
```

If `git`/`curl`/`make` are missing:

```bash
sudo apt update
sudo apt install -y git curl make
```

---

## 2. Download the project

```bash
git clone <your-repository-url> Ventory_Plus
cd Ventory_Plus
```

If you downloaded a ZIP instead, unzip it and enter the folder; there is no subdirectory nesting.

---

## 3. One-command setup

```bash
make setup
```

`scripts/setup.sh` does all of the following:

| What | Where / version |
|---|---|
| `libgomp1` (required by LightGBM), `python3-venv`, `make`, `curl` | system packages via apt, only if missing |
| `uv` (Python package/runtime manager) | `~/.local/bin/uv` |
| Python **3.11** | managed by uv |
| Backend venv + runtime + test deps | `backend/.venv` |
| Pipeline venv + dbt/test deps | `pipeline/.venv` |
| Node.js **24.23.0** | `~/.local/opt/node` |
| Yarn **1.22.22** | `~/.local/bin/yarn` |
| MongoDB Community **8.0.16** | `~/.local/opt/mongodb` |
| Frontend dependencies | `frontend/node_modules` |
| `backend/.env` | copied from `backend/.env.example` |
| Local paths | `scripts/local.env` |

Setup is idempotent: running it again recreates the Python venvs and reuses cached packages.

> If `make` is not installed or `make setup` fails, run the same script directly:
>
> ```bash
> bash scripts/setup.sh
> ```

---

## 4. Launch the UI + backend

```bash
make dev
```

`scripts/dev.sh`:

1. starts **MongoDB** (`mongod --dbpath .dev/mongo --port 27017`) if it is not already running;
2. starts **FastAPI** with `backend/.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001 --reload`;
3. starts **Vite** with `cd frontend && yarn dev` on port **3000**;
4. prints the URLs and stops all three on **Ctrl-C**.

Open **http://localhost:3000**.

The first boot trains LightGBM/Prophet for the three stores. `GET /api/health` returns `{"status":"ok","booted":false}` until training finishes. On this 3.7 GB WSL machine, full sequential boot takes **~50–90 s**; `VENTORY_FAST_BOOT=1` shortens it. The UI shows a “connecting” state and then fills in.

If `make` is unavailable:

```bash
bash scripts/dev.sh
```

---

## 4.1 Windows: double-click launcher (no WSL, no daily CLI)

You cannot get the full app by double-clicking `index.html` — it is a client-server app, and the browser needs the FastAPI backend + MongoDB. On **native Windows** you can still get a double-click experience:

1. In Explorer, double-click **`windows\Setup-Ventory.bat`** once.
   - It uses `winget` to install **Python 3.11**, **Node.js LTS**, **MongoDB Community Server** and the **VC++ runtime** (approve UAC/winget prompts).
   - Creates `backend\.venv`, installs the Python packages, installs Yarn, runs `yarn install` and **builds `frontend/dist`**.
   - Copies `backend\.env`, creates `data\mongo`, and records the MongoDB path.
2. Double-click **`windows\Start-Ventory.bat`**.
   - Starts MongoDB and FastAPI (the backend serves the built React app on a single port).
   - Opens **http://127.0.0.1:8001/** in your default browser.
3. Optional — **real Gmail alerts**: double-click **`windows\Configure-Gmail.bat`**, enter your Gmail address and a Google **App Password**, then restart Ventory.
   - In the UI, **Manager Alerts → Test email** verifies delivery.
   - Use **Inject anomaly** or **Manager drill** to generate a real critical alert.
4. To stop everything, double-click **`windows\Stop-Ventory.bat`**.

Notes:

- Node/Yarn are needed **only during setup/build**; daily use is just double-clicking the start file.
- This is still a local web server; closing the browser does not stop it. Use `Stop-Ventory.bat`.
- First boot trains the models; the browser may show the “connecting” state for ~30–90 s.
- If a `winget` package ID is unavailable on your Windows version, install that component manually from its official site and rerun `Setup-Ventory.bat`.
- The same Windows path serves the UI from FastAPI, so there is no `:3000` Vite server in this mode.
- Gmail requires **2-Step Verification** and an **App Password**; your normal Google password will be rejected (the app shows a clear 503).
- After pulling a code update into an existing Windows install, run **`windows\Update-Deps.bat`** (installs `jsonschema` + `reportlab`), then **`windows\Rebuild-UI.bat`**, then **Stop → Start**.

---

## 5. Verify it is running

In a second terminal:

```bash
curl http://127.0.0.1:8001/api/health
# {"status":"ok","booted":true}

curl http://127.0.0.1:3000/api/health
# same payload through the Vite /api proxy

curl http://127.0.0.1:8001/api/stores
# 3 stores: downtown, airport, suburb
```

Then open http://localhost:3000 and check:

- **Command Center** KPI tiles and live event stream update.
- **Inventory** shows 14 ingredient cards; click one for the forecast.
- **Digital Menu** shows ACTIVE / PROMOTED / HIDDEN / SOLD_OUT states.
- **Pipeline** shows Kafka/Iceberg/dbt/model telemetry, the SQL console, and the data-platform control plane: catalog, lineage, 18-check quality scorecard, run history, SLOs and model card.
- **Stores** compares all three locations.
- **Planner** runs a what-if projection.
- **Manager Alerts** shows the active `email_mode`; use **Inject anomaly**, **Manager drill** or **Test email**. In outbox mode the messages land in `.dev/outbox/`; in Gmail/SMTP mode they arrive in the inbox (check Spam once).

Each source folder ships a **`PROJECT_GUIDE.pdf`** explaining what it does, how it is implemented and why that approach was chosen, with line-numbered code excerpts. Regenerate them after code changes:

```bash
backend/.venv/bin/python scripts/generate_folder_pdfs.py
```

Run the test suites:

```bash
make test              # 25 pipeline tests + 28 API tests
make test-frontend     # TypeScript typecheck
cd frontend && yarn build
```

Optional real dbt build (uses the pipeline venv):

```bash
cd pipeline
.venv/bin/python scripts/run_local_dbt.py --hours 24 --dbt .venv/bin/dbt
```

---

## 6. What runs what (file map)

| Purpose | File / command |
|---|---|
| Launch everything | `make dev` → `scripts/dev.sh` |
| Backend app | `backend/server.py` (FastAPI + lifespan; `backend/routers/sim.py` routes) |
| Backend dependencies | `backend/requirements.txt` + `backend/requirements-dev.txt` |
| Environment | `backend/.env` (from `backend/.env.example`) |
| Engine / hub | `backend/lib/engine.py`, `backend/lib/hub.py` |
| Shared domain logic | `pipeline/ventory/` (twin, optimiser, forecasting, anomaly, lakehouse, dbt runner) |
| UI shell | `frontend/index.html` |
| React entry | `frontend/src/main.tsx` |
| Routes | `frontend/src/App.tsx` |
| Vite proxy (`/api` → 8001) | `frontend/vite.config.ts` |
| Frontend dependencies | `frontend/package.json` + `frontend/yarn.lock` |
| Email delivery | `backend/emailer.py`; outbox at `.dev/outbox/` |
| Pipeline tests | `pipeline/tests/` |
| API tests | `backend/tests/` |
| CI | `.github/workflows/ci.yml` |

---

## 7. Manual setup (if you do not want the script)

Use this only if `scripts/setup.sh` cannot run on your machine.

### 7.1 System packages

```bash
sudo apt update
sudo apt install -y git curl make python3 python3-venv libgomp1
```

`libgomp1` is mandatory: LightGBM’s Linux wheel links against `libgomp.so.1`.

### 7.2 Python 3.11 + backend

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.11

cd backend
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
cp .env.example .env
```

### 7.3 Pipeline tests / real dbt

```bash
cd ../pipeline
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

### 7.4 Node 24 + Yarn + frontend

```bash
cd ../frontend
# Example x64 tarball; use linux-arm64 on arm64.
curl -LO https://nodejs.org/dist/v24.23.0/node-v24.23.0-linux-x64.tar.gz
mkdir -p "$HOME/.local/opt"
tar -xzf node-v24.23.0-linux-x64.tar.gz -C "$HOME/.local/opt"
export PATH="$HOME/.local/opt/node-v24.23.0-linux-x64/bin:$PATH"

npm install --global --prefix "$HOME/.local" yarn@1.22.22
export PATH="$HOME/.local/bin:$PATH"
yarn install --frozen-lockfile
```

### 7.5 MongoDB (userspace, no sudo)

```bash
mkdir -p "$HOME/.local/opt" "$HOME/.local/share/ventory/mongo"
cd /tmp
curl -LO https://fastdl.mongodb.org/linux/mongodb-linux-x86_64-ubuntu2404-8.0.16.tgz
tar -xzf mongodb-linux-x86_64-ubuntu2404-8.0.16.tgz
mv mongodb-linux-x86_64-ubuntu2404-8.0.16 "$HOME/.local/opt/mongodb"
```

Use `ubuntu2204` on Ubuntu 22.04 and `aarch64` on arm64. Then start it:

```bash
"$HOME/.local/opt/mongodb/bin/mongod" \
  --dbpath "$HOME/.local/share/ventory/mongo" \
  --bind_ip 127.0.0.1 --port 27017 \
  --fork --logpath "$HOME/.local/share/ventory/mongo/mongod.log"
```

### 7.6 Start backend and UI manually

```bash
# terminal 1 — backend
cd backend
.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001 --reload

# terminal 2 — UI
cd frontend
yarn dev
```

Open http://localhost:3000.

---

## 8. Environment variables

`backend/.env` is copied from `backend/.env.example`. The required values are:

| Variable | Default | Purpose |
|---|---|---|
| `MONGO_URL` | `mongodb://127.0.0.1:27017` | MongoDB connection |
| `DB_NAME` | `ventory` | Database name |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Allowed browser origins |
| `APP_TZ` | `UTC` | Timezone used to anchor “today” |
| `APP_PUBLIC_URL` | `http://localhost:3000` | Link used in email footers |
| `MANAGER_EMAIL` | `jhavikram533@gmail.com` | Alert recipient; also editable at runtime from the UI (**Save recipient**) |
| `EMAIL_MODE` | `auto` | `auto`, `smtp`, `http`, `outbox`, `disabled` |
| `SMTP_HOST` | unset | e.g. `smtp.gmail.com` |
| `SMTP_PORT` | `587` | 587 STARTTLS, 465 SSL |
| `SMTP_USER` | unset | Gmail address |
| `SMTP_PASSWORD` | unset | Google **App Password** (16 chars) |
| `SMTP_FROM` | `SMTP_USER` | From address |
| `SMTP_USE_TLS` | `true` | STARTTLS for port 587 |
| `SMTP_USE_SSL` | unset | `1` for port 465 |
| `EMAIL_BASE` | unset | HTTP email gateway base URL |
| `EMAIL_API_KEY` | unset | Gateway API key |
| `EMAIL_OUTBOX_DIR` | `.dev/outbox` | Local email sink |
| `VENTORY_FAST_BOOT` | unset | `1` = small LightGBM, skip Prophet (tests/CI) |

**Email demo:** with the defaults, anomaly alerts and drills write real `.html` + `.json` messages to `.dev/outbox/`.

### Real Gmail delivery (5 minutes)

Gmail no longer accepts normal passwords for SMTP. Use an **App Password**:

1. Google Account → **Security** → enable **2-Step Verification**.
2. Google Account → **Security** → **App passwords** → create one named “Ventory”.
3. In `backend/.env` set:

```dotenv
MANAGER_EMAIL=your.name@gmail.com
EMAIL_MODE=smtp
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your.name@gmail.com
SMTP_PASSWORD=the16charapppassword
SMTP_FROM=your.name@gmail.com
SMTP_USE_TLS=true
```

4. Restart the backend (`make dev`, or Windows **Stop → Start**).
5. In the UI: **Manager Alerts → Test email**. Then use **Inject anomaly** or **Manager drill**.

On Windows, `windows\Configure-Gmail.bat` prompts for the address and App Password and writes these lines for you. If test email fails with 503, the App Password is wrong or 2-Step Verification is off; if it fails with 502, check the network/port 587.

---

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `libgomp.so.1: cannot open shared object file` | `sudo apt install libgomp1`; rerun `make setup`. |
| `make: command not found` | `sudo apt install make`, or run `bash scripts/setup.sh` / `bash scripts/dev.sh`. |
| `python3 -m venv` / `ensurepip` error | `sudo apt install python3-venv`; or use the uv path above. |
| `address already in use` on 3000/8001/27017 | Stop the conflicting process, or edit ports in `scripts/dev.sh` and `frontend/vite.config.ts`. |
| Backend starts but `booted:false` forever | Wait for training; check `.dev/backend.log`; ensure `libgomp1` and `backend/.env` exist. |
| MongoDB will not start | Check `.dev/mongo/mongod.log`; remove a stale `.dev/mongo/mongod.lock` and retry. |
| Vite watcher errors on WSL `/mnt/*` | `export VENTORY_POLLING=1` before `yarn dev` (or use `make dev`). |
| UI loads but API calls fail | Backend must be on `:8001`; Vite proxies `/api` to it. Check `curl http://127.0.0.1:8001/api/health`. |
| No email files | Check `EMAIL_MODE` and `MANAGER_EMAIL` in `backend/.env`; inspect `.dev/outbox/` and `.dev/backend.log`. Outbox mode writes files rather than sending. |
| Gmail test email returns 503 | Use a Google **App Password**, not the normal password, and enable 2-Step Verification. Then restart. |
| Gmail test email returns 502 | Network/port blocked; try port 587 with `SMTP_USE_TLS=true` or port 465 with `SMTP_USE_SSL=1`. Check Spam. |
| Node engine mismatch / Yarn install fails | Use Node 24 (`node -v`); rerun `yarn install --frozen-lockfile`. |
| Start over cleanly | Stop `make dev`, then `rm -rf .dev backend/.lakehouse backend/.venv pipeline/.venv frontend/node_modules frontend/dist` and rerun `make setup`. |

---

## 10. Optional full Docker lakehouse

Only needed if you want real Kafka + Spark + Iceberg + Trino + Streamlit instead of the in-process runtime.

**Requirements:** Docker Engine/Desktop with Compose v2, **~8 GB RAM available to Docker**. First boot builds Spark jars and pulls ~10 images (10–15 min).

```bash
cd pipeline
docker compose up -d --build
```

| Service | URL |
|---|---|
| Streamlit | http://localhost:8501 |
| Kafka UI | http://localhost:8080 |
| MinIO console | http://localhost:9001 (`admin` / `password`) |
| Trino | http://localhost:8088 |
| Spark UI | http://localhost:4040 |

Stop it with:

```bash
cd pipeline
docker compose down -v
```

---

## 11. Uninstall userspace tools (optional)

This removes downloaded runtimes but keeps the source:

```bash
rm -rf backend/.venv pipeline/.venv frontend/node_modules frontend/dist .dev
rm -rf "$HOME/.local/opt/node" "$HOME/.local/opt/mongodb"
rm -f "$HOME/.local/bin/mongod" "$HOME/.local/bin/node" "$HOME/.local/bin/npm" \
      "$HOME/.local/bin/npx" "$HOME/.local/bin/yarn" "$HOME/.local/bin/uv"
```

---

**Short version:**

```bash
git clone <your-repository-url> Ventory_Plus
cd Ventory_Plus
make setup
make dev
# open http://localhost:3000
```
