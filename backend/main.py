"""FastAPI 应用入口 — 挂载路由、启动调度器、CORS配置"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import StreamingResponse
from database import engine, Base
from routers import auth_router, position_router, candidate_router, export_router, system_router, hr_router, notification_router
from services.event_bus import event_bus

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("系统启动中...")
    Base.metadata.create_all(bind=engine)

    # 轻量级迁移：为已有表添加新列
    from sqlalchemy import inspect, text
    with engine.connect() as conn:
        inspector = inspect(engine)
        # PositionGrant.level 字段
        cols = [c["name"] for c in inspector.get_columns("position_grants")]
        if "level" not in cols:
            conn.execute(text("ALTER TABLE position_grants ADD COLUMN level VARCHAR(20) NOT NULL DEFAULT 'read'"))
            conn.commit()
            logger.info("迁移：position_grants 添加 level 列")

        # Candidate.score_version / score_feedback 字段
        c_cols = [c["name"] for c in inspector.get_columns("candidates")]
        if "score_version" not in c_cols:
            conn.execute(text("ALTER TABLE candidates ADD COLUMN score_version VARCHAR(20)"))
            conn.commit()
            logger.info("迁移：candidates 添加 score_version 列")
        if "score_feedback" not in c_cols:
            conn.execute(text("ALTER TABLE candidates ADD COLUMN score_feedback VARCHAR(20)"))
            conn.commit()
            logger.info("迁移：candidates 添加 score_feedback 列")

    from services.scheduler import start_scheduler
    start_scheduler()
    logger.info("系统启动完成")
    yield
    # Shutdown
    from services.scheduler import stop_scheduler
    stop_scheduler()
    logger.info("系统已关闭")


app = FastAPI(
    title="智能简历筛选系统",
    description="AI驱动的简历自动收集、打分、筛选与面试安排系统",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — 限定前端来源
_cors_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()
] or ["https://localhost:8443", "https://127.0.0.1:8443"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(position_router.router)
app.include_router(candidate_router.router)
app.include_router(export_router.router)
app.include_router(system_router.router)
app.include_router(hr_router.router)
app.include_router(notification_router.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "message": "智能简历筛选系统运行中"}


@app.get("/api/events")
async def sse_events(request: Request, token: str = Query("")):
    """SSE 实时事件推送"""
    from auth import decode_access_token
    payload = decode_access_token(token)
    if not payload:
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="无效凭据")
    user_id = int(payload.get("user_id", 0))

    q = event_bus.subscribe(user_id)

    async def event_generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=30)
                    yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield f": heartbeat\n\n"
        finally:
            event_bus.unsubscribe(user_id, q)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
