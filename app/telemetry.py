from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Gauge, Histogram
from prometheus_fastapi_instrumentator import Instrumentator

from app.config import get_settings
from app.database import engine

# Custom Prometheus metrics for ARQ background jobs & queue health
ARQ_JOBS_TOTAL = Counter(
    "arq_jobs_total",
    "Total ARQ background jobs processed",
    ["job_name", "status"],
)
ARQ_JOB_DURATION_SECONDS = Histogram(
    "arq_job_duration_seconds",
    "Duration of ARQ background jobs in seconds",
    ["job_name"],
)
ARQ_QUEUE_DEPTH = Gauge(
    "arq_queue_depth",
    "Number of pending jobs currently in the ARQ Redis queue",
)

def setup_telemetry(app: FastAPI) -> None:
    settings = get_settings()

    # 1. Expose /metrics endpoint and track HTTP request latency & status codes
    Instrumentator(
        should_group_status_codes=False,
        excluded_handlers=["/metrics", "/health"],
    ).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

    # 2. Configure OpenTelemetry distributed tracing if OTLP_ENDPOINT is set
    if not settings.otlp_endpoint:
        return

    resource = Resource.create({SERVICE_NAME: settings.app_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=settings.otlp_endpoint)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")
    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)
    RedisInstrumentor().instrument()
