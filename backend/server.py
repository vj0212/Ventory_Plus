"""Ventory Yield Engine API bootstrap.

The engine hub owns three in-process kitchen twins (one per store). Startup trains the
LightGBM/Prophet models off the event loop, so the API can answer /health immediately with
`booted=false` and the UI shows a "connecting" state until training finishes.
"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

# MongoDB connection (raises a clear KeyError if MONGO_URL/DB_NAME are missing).
from lib.db import client, db, ensure_indexes
from lib.engine import InjectionError
from lib.hub import get_hub, init_hub
from routers.sim import router as sim_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = logging.getLogger("ventory.boot")
    app.state.index_task = asyncio.create_task(ensure_indexes())
    hub = init_hub(db)

    async def boot() -> None:
        try:
            await hub.start()
            logger.info("all stores booted")
        except Exception:  # keep the task exception visible instead of silently lost
            logger.exception("engine hub failed to boot")

    app.state.engine_boot = asyncio.create_task(boot())
    yield
    await hub.stop()
    app.state.engine_boot.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.engine_boot
    app.state.index_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()


app = FastAPI(title="Ventory Yield Engine", version="1.0.0", lifespan=lifespan)
api_router = APIRouter(prefix="/api")


@app.exception_handler(InjectionError)
async def injection_conflict(request, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@api_router.get("/")
async def root():
    return {"service": "ventory-yield-engine", "version": "1.0.0", "docs": "/docs"}


@api_router.get("/health")
async def health():
    """Liveness + model-boot readiness. Returns 200 even while booting."""
    try:
        booted = all(e.booted for e in get_hub().engines.values())
    except RuntimeError:  # hub not initialised yet
        booted = False
    return {"status": "ok", "booted": booted}


api_router.include_router(sim_router)
app.include_router(api_router)

# Explicit origins by default. A wildcard is allowed for a throwaway public demo, but it
# cannot be combined with credentialed requests (browsers reject that pair).
_origins = [o.strip() for o in os.environ.get(
    "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]
_allow_all = "*" in _origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_all else _origins,
    allow_credentials=not _allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Single-port mode (Windows launcher / production): serve the built React app from FastAPI.
# During Vite development there is no frontend/dist, so this block is skipped and :3000 is
# used instead. API routes are registered above, so /api/* keeps priority over the SPA fallback.
DIST_DIR = (Path(__file__).resolve().parents[1] / "frontend" / "dist")
if (DIST_DIR / "index.html").is_file():
    if (DIST_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="ui-assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def serve_ui(path: str):
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="not found")
        target = (DIST_DIR / path).resolve()
        if target.is_file() and target.is_relative_to(DIST_DIR):
            return FileResponse(target)
        return FileResponse(DIST_DIR / "index.html")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)
