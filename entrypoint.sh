#!/bin/sh
# set -e

# echo "Running database migrations..."
# alembic upgrade head

# if [ -n "$FIRST_SUPERUSER_EMAIL" ] && [ -n "$FIRST_SUPERUSER_PASSWORD" ]; then
#     echo "Ensuring initial superuser exists..."
#     python -m app.cli create-superuser
# fi

# echo "Starting FastAPI server..."
# exec fastapi run app/main.py \
#     --host 0.0.0.0 \
#     --port 8000 \
#     --proxy-headers \
#     --forwarded-allow-ips="127.0.0.1"


set -e

echo "Running database migrations..."
alembic upgrade head

if [ -n "$FIRST_SUPERUSER_EMAIL" ] && [ -n "$FIRST_SUPERUSER_PASSWORD" ]; then
    echo "Ensuring initial superuser exists..."
    python -m app.cli create-superuser
fi

# 1. Configure Prometheus multiprocess directory so /metrics aggregates across all workers
export PROMETHEUS_MULTIPROC_DIR="/tmp/prometheus_multiproc"
rm -rf "$PROMETHEUS_MULTIPROC_DIR"
mkdir -p "$PROMETHEUS_MULTIPROC_DIR"

# 2. Calculate worker count: use WEB_CONCURRENCY if set, otherwise (2 * CPU cores) + 1
if [ -z "$WEB_CONCURRENCY" ]; then
    CPU_CORES=$(nproc 2>/dev/null || echo 1)
    WEB_CONCURRENCY=$((CPU_CORES * 2 + 1))
fi

echo "Starting FastAPI with $WEB_CONCURRENCY workers..."
exec fastapi run app/main.py \
    --host 0.0.0.0 \
    --port 8000 \
    --workers "$WEB_CONCURRENCY" \
    --proxy-headers \
    --forwarded-allow-ips="127.0.0.1"
