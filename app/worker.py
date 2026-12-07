from datetime import UTC, datetime

import structlog
from arq.connections import RedisSettings
from arq.cron import cron
from sqlalchemy import delete, or_

from app.config import get_settings
from app.database import AsyncSessionLocal, engine
from app.logging_config import setup_logging
from app.models import RefreshToken

import time
from prometheus_client import start_http_server
from app.telemetry import ARQ_JOB_DURATION_SECONDS, ARQ_JOBS_TOTAL, ARQ_QUEUE_DEPTH


settings = get_settings()
setup_logging(debug=settings.debug)
logger = structlog.get_logger("worker")


async def purge_expired_refresh_tokens(ctx: dict) -> int:
    """Delete expired or revoked refresh tokens from PostgreSQL."""
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            delete(RefreshToken).where(
                or_(
                    RefreshToken.expires_at < now,
                    RefreshToken.revoked.is_(True),
                )
            )
        )
        await db.commit()
        deleted_count = result.rowcount or 0

    logger.info("purged_refresh_tokens", deleted_count=deleted_count)
    return deleted_count


async def send_welcome_email(ctx: dict, user_id: int, email: str) -> None:
    """Example on-demand background job enqueued from a FastAPI route."""
    logger.info("sending_welcome_email", user_id=user_id, email=email)
    # Place async SMTP / Resend / SES API call here


async def startup(ctx: dict) -> None:
    # Expose worker metrics on http://worker:9091/metrics
    start_http_server(9091)
    logger.info("arq_worker_started", metrics_port=9091)


async def shutdown(ctx: dict) -> None:
    await engine.dispose()
    logger.info("arq_worker_stopped")


async def on_job_start(ctx: dict) -> None:
    ctx["job_start_time"] = time.perf_counter()

async def after_job_end(ctx: dict) -> None:
    job_name = ctx.get("job_name", "unknown")
    duration = time.perf_counter() - ctx.get("job_start_time", time.perf_counter())
    ARQ_JOB_DURATION_SECONDS.labels(job_name=job_name).observe(duration)
    ARQ_JOBS_TOTAL.labels(job_name=job_name, status="completed").inc()

    # Update queue depth gauge using ARQ's built-in Redis connection
    redis = ctx.get("redis")
    if redis:
        ARQ_QUEUE_DEPTH.set(await redis.zcard("arq:queue"))

class WorkerSettings:
    functions = [send_welcome_email, purge_expired_refresh_tokens]
    cron_jobs = [cron(purge_expired_refresh_tokens, hour=3, minute=0)]
    on_startup = startup
    on_shutdown = shutdown
    on_job_start = on_job_start
    after_job_end = after_job_end
    redis_settings = RedisSettings.from_dsn(settings.redis_url)

