"""ResearchPilot AI - FastAPI application entry point.

Run:  uvicorn app.main:app --reload --port 8000   (from the backend/ directory)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import routes_chat, routes_compare, routes_documents, routes_evaluation, routes_notebook, routes_system
from app.config import get_settings
from app.container import Services, build_services
from app.utils.errors import ResearchPilotError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("researchpilot")


def create_app(services: Services | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        svc = app.state.services
        svc.embedder.load_in_background()  # model loads once, without blocking startup
        svc.documents.restore()
        log.info("ResearchPilot AI ready. LLM: %s", svc.llm.status()["state"])
        yield

    app = FastAPI(title="ResearchPilot AI", version="1.0.0", lifespan=lifespan,
                  description="Evidence-grounded research paper assistant (semantic retrieval + RAG).")
    app.state.services = services or build_services(get_settings())

    settings = app.state.services.settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ResearchPilotError)
    async def domain_error(_: Request, exc: ResearchPilotError):
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(x) for x in first.get("loc", [])[1:])
        message = f"{field}: {first.get('msg', 'invalid input')}" if field else first.get("msg", "Invalid input")
        return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": message, "details": {}}})

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, exc: Exception):
        log.exception("Unhandled error")
        return JSONResponse(status_code=500, content={"error": {"code": "internal_error", "message": f"Unexpected server error: {type(exc).__name__}", "details": {}}})

    for module in (routes_system, routes_documents, routes_chat, routes_compare, routes_notebook, routes_evaluation):
        app.include_router(module.router)
    return app


app = create_app()
