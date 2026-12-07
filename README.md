# 1. Create .env from template
cp .env.example .env

# 2. Install dependencies & create .venv
uv sync

# 3. Check & format code with Ruff
uv run ruff check . --fix
uv run ruff format .

# 4. Run the development server (pointing to app/main.py)
uv run fastapi dev app/main.py

## Database settings

# 1. Add Alembic to your project
uv add alembic

# 2. Initialize Alembic using the official async template
uv run alembic init -t async alembic

# 1. Auto-generate a migration from changes in app/models.py
uv run alembic revision --autogenerate -m "create users table"

# 2. Apply all pending migrations to the database
uv run alembic upgrade head

# 3. Check current migration status
uv run alembic current

5. Build & Run
# Build the image and start both PostgreSQL and FastAPI
docker compose up --build -d

# View startup logs (confirming Alembic migrations ran cleanly)
docker compose logs -f api


# Authentication Dependency & Login Router (app/routers/auth.py)

Use FastAPI's OAuth2PasswordBearer and OAuth2PasswordRequestForm so Swagger UI (/docs) automatically provides an Authorize login button.


# Run the Test Suite

Run pytest via uv from your project root:
bash '''
uv run pytest -v
'''

Running Locally & in Production

Because create-superuser supports CLI flags, interactive prompts, and environment variables (FIRST_SUPERUSER_EMAIL / FIRST_SUPERUSER_PASSWORD), it works in both interactive terminals and automated deployments:
Interactive mode (prompts for email and hidden password):
bash
uv run python -m app.cli create-superuser
Utilisez le code avec précaution.
Non-interactive mode (CLI flags):
bash
uv run python -m app.cli create-superuser \
  --email admin@example.com \
  --password "super-secure-password"
Utilisez le code avec précaution.
Inside your production Docker container:
bash
docker compose exec api python -m app.cli create-superuser \
  --email admin@example.com \
  --password "super-secure-password"
Utilisez le code avec précaution.


Inside any route or dependency (such as get_current_user), you can also bind extra context like user_id so every subsequent log line in that request carries both request_id and user_id:
python
structlog.contextvars.bind_contextvars(user_id=user.id)
logger.info("item_created", item_id=item.id)