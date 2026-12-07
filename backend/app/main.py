from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import courses, health, report, sessions, teacher
from app.core.config import get_settings
from app.core.database import init_db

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

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(courses.router, prefix=settings.api_prefix)
app.include_router(sessions.router, prefix=settings.api_prefix)
app.include_router(teacher.router, prefix=settings.api_prefix)
app.include_router(report.router, prefix=settings.api_prefix)