"""FastAPI 应用入口 — 挂载路由、启动调度器、CORS配置"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import StreamingResponse
from database import engine, Base
from routers import auth_router, position_router, candidate_router, export_router, system_router, hr_router, notification_router
from routers import org_router, hr_permission_router
from services.event_bus import event_bus

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("main")


def _run_migrations():
    """在同步上下文中执行 Alembic 迁移（仅当有待执行迁移时才运行）"""
    try:
        from alembic.config import Config
        from alembic import command
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory
        from sqlalchemy import create_engine as _ce
        from config import settings as _s

        alembic_cfg = Config(str(Path(__file__).parent / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(Path(__file__).parent / "alembic"))

        # 快速检查：当前版本是否已是 head，是则跳过迁移（head 动态读取，避免新增迁移后被误跳过）
        head_rev = ScriptDirectory.from_config(alembic_cfg).get_current_head()
        _eng = _ce(f"sqlite:///{_s.DATABASE_PATH}", connect_args={"check_same_thread": False})
        with _eng.connect() as conn:
            ctx = MigrationContext.configure(conn)
            current_rev = ctx.get_current_revision()
        _eng.dispose()

        if current_rev == head_rev:
            logger.info("Database already at head, skipping migrations")
            return

        command.upgrade(alembic_cfg, "head")
        logger.info("Database migrations complete")
    except Exception as e:
        logger.error(f"Alembic migration failed: {e}")
        Base.metadata.create_all(bind=engine)
        logger.info("Fallback: Base.metadata.create_all() completed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("系统启动中...")

    # 使用 Alembic 执行数据库迁移（在线程池中运行，避免阻塞事件循环）
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _run_migrations)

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
    version="2.0.0",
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

# 统一响应包装中间件
from middleware.response_wrapper import ResponseWrapperMiddleware
app.add_middleware(ResponseWrapperMiddleware)

# 全局异常处理器 — 统一错误响应格式
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": exc.detail, "data": None},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    errors = [
        {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"code": 422, "message": "请求参数校验失败", "data": errors},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": "服务器内部错误", "data": None},
    )

app.include_router(auth_router.router)
app.include_router(org_router.router)
app.include_router(position_router.router)
app.include_router(candidate_router.router)
app.include_router(export_router.router)
app.include_router(system_router.router)
app.include_router(hr_router.router)
app.include_router(hr_router.leader_board_router)
app.include_router(hr_permission_router.router)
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
