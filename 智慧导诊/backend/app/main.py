from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import admin, guidance, guide, knowledge, lbs_mcp, miniprogram, triage
from .core.config import BASE_DIR, get_settings
from .db.database import SessionLocal, init_db, engine
from .core import reliability as rt
import os
from .knowledge.repository import validate_integrity
from .seed import seed_demo


@asynccontextmanager
async def lifespan(app: FastAPI):
    errs = validate_integrity()
    if errs:
        raise RuntimeError("知识库完整性校验失败: " + "; ".join(errs[:5]))
    if os.getenv("PILOT_ROLE")!="replica":
        init_db()
        rt.prepare(engine)
    elif engine.dialect.name!="postgresql":
        raise RuntimeError("Replica needs PostgreSQL")
    if get_settings().seed_demo:
        with SessionLocal() as db:
            await seed_demo(db)
    try:
        yield
    finally:
        await rt.close()


settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.1.1", lifespan=lifespan)
def check_policy():
    from .core.maas import snapshot
    if os.getenv("MAAS_HOME") and snapshot().get("unavailable"):
        raise RuntimeError("Policy unavailable")

rt.install(app,lambda:engine,"/api",check_policy)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_methods=["*"],
                   allow_headers=["*"])

for r in (triage.router, guide.router, knowledge.router, guidance.router, admin.router, lbs_mcp.router, miniprogram.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}


DIST = BASE_DIR.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        f = (DIST / full_path).resolve()
        if full_path and f.is_file() and DIST in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
