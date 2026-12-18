from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import asr, courses, health, presets, report, sessions, teacher
from app.core.config import get_settings
from app.core.database import init_db
from fastapi.staticfiles import StaticFiles
settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")

# MVP 不用 alembic：启动时按模型自动建表（S2 引入迁移后再换）
init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 挂在 /api/uploads 下：vite 的 proxy 已把 /api 转发给后端，前端不用额外配代理规则
# check_dir=False：目录不存在时不崩（首次上传接口会自动 mkdir）；没上传过课件时静态访问返回 404
app.mount(
    f"{settings.api_prefix}/uploads",
    StaticFiles(directory="uploads", check_dir=False),
    name="uploads",
)


app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(courses.router, prefix=settings.api_prefix)
app.include_router(sessions.router, prefix=settings.api_prefix)
app.include_router(teacher.router, prefix=settings.api_prefix)
app.include_router(report.router, prefix=settings.api_prefix)
app.include_router(presets.router, prefix=settings.api_prefix)
app.include_router(asr.router, prefix=settings.api_prefix)
