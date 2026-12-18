"""FastAPI application factory and SQLite lifecycle management."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from .constants import WASTE_CATEGORIES
from .database import DATABASE_URL, Base, create_database_engine
from .models import WasteCategory
from .routers import categories, health, inventory, orders, sorting_events

LOGGER = logging.getLogger(__name__)


def create_app(database_url: Optional[str] = None) -> FastAPI:
    """Build an application instance; tests can supply an isolated SQLite URL."""
    engine = create_database_engine(database_url or DATABASE_URL)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        Base.metadata.create_all(bind=engine)
        with session_factory() as session:
            existing = set(session.scalars(select(WasteCategory.name)).all())
            missing = [
                WasteCategory(name=name)
                for name in WASTE_CATEGORIES
                if name not in existing
            ]
            if missing:
                session.add_all(missing)
                session.commit()
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title="E-Waste Sorting API",
        version="1.0.0",
        description=(
            "Records sorting outcomes, creates inventory for successful sorts, "
            "and reserves inventory when an order is placed."
        ),
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["https://e-waste-sorting-system.vercel.app"],
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        allow_credentials=False,
    )
    application.state.engine = engine
    application.state.session_factory = session_factory

    application.include_router(health.router)
    application.include_router(categories.router)
    application.include_router(sorting_events.router)
    application.include_router(inventory.router)
    application.include_router(orders.router)

    @application.exception_handler(IntegrityError)
    async def handle_integrity_error(
        _request: Request, _exception: IntegrityError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": "The request conflicts with existing database data."},
        )

    @application.exception_handler(SQLAlchemyError)
    async def handle_database_error(
        _request: Request, exception: SQLAlchemyError
    ) -> JSONResponse:
        LOGGER.error(
            "Database request failed",
            exc_info=(type(exception), exception, exception.__traceback__),
        )
        return JSONResponse(
            status_code=503,
            content={"detail": "The database is temporarily unavailable."},
        )

    return application


app = create_app()
