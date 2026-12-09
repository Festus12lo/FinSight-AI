from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth_routes import router as auth_router
from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.services.seeder import ensure_demo_users


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.validate_production_security()
    Base.metadata.create_all(bind=engine)
    if settings.enable_demo_mode:
        with SessionLocal() as db:
            ensure_demo_users(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
