import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.api.auth import (
    dashboard_auth_router,
    router as auth_router,
)
from backend.app.api.ask import router as ask_router
from backend.app.api.dashboard import router as dashboard_router
from backend.app.api.frames import router as frames_router
from backend.app.api.live import router as live_router
from backend.app.api.privacy import router as privacy_router
from backend.app.api.search import router as search_router
from backend.app.api.vision_provider import router as vision_provider_router
from backend.app.core.config import CORS_ALLOWED_ORIGINS, DASHBOARD_STATIC_DIR
from backend.app.core.security_middleware import EssentialSecurityMiddleware
from backend.app.services.automatic_embeddings import (
    automatic_embedding_service,
)
from backend.app.services.automatic_retention import (
    automatic_retention_service,
)
from backend.app.services.data_management import recover_interrupted_restores
from backend.app.services.live_sessions import live_session_manager
from backend.app.services.qwen_inference import qwen_inference_manager
from backend.app.services.workload_executors import shutdown_workload_executors


@asynccontextmanager
async def lifespan(application):
    await asyncio.to_thread(recover_interrupted_restores)
    await automatic_embedding_service.start()
    await automatic_retention_service.start()
    cleanup_task = asyncio.create_task(
        live_session_manager.cleanup_periodically()
    )
    try:
        yield
    finally:
        cleanup_task.cancel()
        await asyncio.gather(cleanup_task, return_exceptions=True)
        await live_session_manager.shutdown()
        await qwen_inference_manager.shutdown()
        await automatic_retention_service.shutdown()
        await automatic_embedding_service.shutdown()
        await asyncio.to_thread(shutdown_workload_executors)


def configure_cors(application, allowed_origins):
    if not allowed_origins:
        return

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_credentials=False,
        allow_methods=["DELETE", "GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type"],
    )

app = FastAPI(lifespan=lifespan)
app.add_middleware(EssentialSecurityMiddleware)
configure_cors(app, CORS_ALLOWED_ORIGINS)
app.mount(
    "/dashboard/static",
    StaticFiles(directory=DASHBOARD_STATIC_DIR),
    name="dashboard-static",
)
app.include_router(frames_router)
app.include_router(search_router)
app.include_router(ask_router)
app.include_router(live_router)
app.include_router(dashboard_router)
app.include_router(privacy_router)
app.include_router(vision_provider_router)
app.include_router(auth_router)
app.include_router(dashboard_auth_router)
