from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text

from app.database import Base, engine
from app import models
from app.routers.agents import router as agents_router
from app.routers.auth import router as auth_router
from app.routers.company_auth import router as company_auth_router
from app.routers.company_agents import router as company_agents_router
from app.routers.geofences import router as geofences_router
from app.routers.proximity import router as proximity_router


PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIRECTORY = PROJECT_ROOT / "app" / "static"


def migrate_database():
    # Upgrade an existing locations table before SQLAlchemy creates
    # the unique index that depends on the new column.
    existing_tables = set(inspect(engine).get_table_names())

    if "locations" in existing_tables:
        location_columns = {
            column["name"]
            for column in inspect(engine).get_columns("locations")
        }

        if "client_request_id" not in location_columns:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE locations "
                        "ADD COLUMN client_request_id VARCHAR(36)"
                    )
                )

    # Create missing tables and indexes after the column upgrade.
    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)

    if "agents" not in inspector.get_table_names():
        raise RuntimeError("Agents table was not created.")

    agent_columns = {
        column["name"]
        for column in inspector.get_columns("agents")
    }

    if "device_token_hash" not in agent_columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE agents "
                    "ADD COLUMN device_token_hash VARCHAR(64)"
                )
            )

    # Ensure the unique index exists on both new and upgraded databases.
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_locations_agent_client_request "
                "ON locations (agent_id, client_request_id)"
            )
        )


    # Add company ownership to existing agents without rebuilding the table.
    agent_columns = {
        column["name"]
        for column in inspect(engine).get_columns("agents")
    }

    if "company_id" not in agent_columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE agents "
                    "ADD COLUMN company_id INTEGER "
                    "REFERENCES companies(id) ON DELETE RESTRICT"
                )
            )

    # Create the ownership index and assign unassigned legacy agents.
    # Existing company assignments are deliberately never overwritten.
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_agents_company_id "
                "ON agents (company_id)"
            )
        )

        connection.execute(
            text(
                """
                INSERT INTO companies (name, slug, status, created_at)
                SELECT
                    'Legacy Company',
                    'legacy-company',
                    'active',
                    CURRENT_TIMESTAMP
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM companies
                    WHERE slug = 'legacy-company'
                )
                """
            )
        )

        legacy_company = connection.execute(
            text(
                "SELECT id, name FROM companies "
                "WHERE slug = 'legacy-company'"
            )
        ).fetchone()

        if legacy_company is None:
            raise RuntimeError("Legacy Company could not be created.")

        if legacy_company.name != "Legacy Company":
            raise RuntimeError(
                "The legacy-company slug already belongs to another company."
            )

        connection.execute(
            text(
                "UPDATE agents SET company_id = :company_id "
                "WHERE company_id IS NULL"
            ),
            {"company_id": legacy_company.id}
        )

        unassigned_agents = connection.execute(
            text(
                "SELECT COUNT(*) FROM agents WHERE company_id IS NULL"
            )
        ).scalar_one()

        if unassigned_agents != 0:
            raise RuntimeError(
                f"{unassigned_agents} agents remain without a company."
            )

        foreign_key_violations = connection.execute(
            text("PRAGMA foreign_key_check")
        ).fetchall()

        if foreign_key_violations:
            raise RuntimeError(
                "Foreign-key violations detected after company migration."
            )

    print("Legacy company ownership migration completed.")

    print("Database migration completed successfully.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate_database()
    yield


app = FastAPI(
    title="GPS Agent Tracker",
    description="Real-time GPS tracking and agent monitoring system",
    version="1.1.0",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


app.include_router(agents_router)
app.include_router(auth_router)
app.include_router(company_auth_router)
app.include_router(company_agents_router)
app.include_router(geofences_router)
app.include_router(proximity_router)

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIRECTORY),
    name="static"
)


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(STATIC_DIRECTORY / "index.html")


@app.get("/company", include_in_schema=False)
async def company_page():
    return FileResponse(STATIC_DIRECTORY / "company.html")

@app.get("/device", include_in_schema=False)
async def device_page():
    return FileResponse(STATIC_DIRECTORY / "device.html")


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "application": "GPS Agent Tracker",
        "server_time": datetime.now(timezone.utc).isoformat()
    }
