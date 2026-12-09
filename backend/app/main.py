from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import SessionLocal, init_db
from app.routers import demo, items, matches, staff
from app.seed import seed_database
from app.ws_manager import ws_manager


_bootstrapped = False


def ensure_bootstrapped() -> None:
    global _bootstrapped
    if _bootstrapped:
        return
    init_db()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        seed_database(db)
        _bootstrapped = True
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_bootstrapped()
    yield


app = FastAPI(
    title="Lost & Found Detective API",
    version="1.0.0",
    description="Multi-agent AI platform matching campus lost-item reports with found-item submissions.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def bootstrap_guard(request, call_next):
    ensure_bootstrapped()
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self)"
    return response

Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")

app.include_router(items.router)
app.include_router(matches.router)
app.include_router(staff.router)
app.include_router(demo.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "lost-and-found-detective"}


@app.websocket("/ws/agents")
async def agent_stream_ws(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep socket alive; client may send ping messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)

