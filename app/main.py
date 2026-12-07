from contextlib import asynccontextmanager

import structlog
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config import get_settings
from app.database import engine
from app.limiter import limiter
from app.logging_config import setup_logging
from app.middleware import RequestLoggingMiddleware
from app.routers import auth, items, users
from app.telemetry import setup_telemetry

settings = get_settings()
setup_logging(debug=settings.debug)
logger = structlog.get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("application_startup", app_name=settings.app_name)
    app.state.arq = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    yield
    await app.state.arq.aclose()
    await engine.dispose()
    logger.info("application_shutdown")

app = FastAPI(title=settings.app_name, lifespan=lifespan)

setup_telemetry(app)

# Rate limiting setup
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# Request ID & structured access logging
app.add_middleware(RequestLoggingMiddleware)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(items.router)


# non compris in original
@app.get("/health")
async def health_check(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_settings: Annotated[Settings, Depends(get_settings)],
):
    result = await db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "app": current_settings.app_name,
        "db_connected": result.scalar() == 1,
    }