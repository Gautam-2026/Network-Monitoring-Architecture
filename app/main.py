import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from app.db.database import engine, get_session
from app.db.models import Base
from app.logging_config import configure_logging, device_id_digest
from app.routes.analytics import router as analytics_router
from app.routes.devices import router as devices_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="NetPulse", lifespan=lifespan)
logger = structlog.get_logger(__name__)


@app.middleware("http")
async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    started = time.perf_counter()
    structlog.contextvars.clear_contextvars()
    request_id = request.headers.get("X-Request-ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", request_id):
        request_id = uuid.uuid4().hex
    request.state.request_id = request_id
    structlog.contextvars.bind_contextvars(request_id=request_id)
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception as error:
        logger.exception("request_failed", error_type=type(error).__name__)
        raise
    finally:
        try:
            route = request.scope.get("route")
            path = getattr(route, "path", request.url.path)
            logger.info(
                "request_completed",
                method=request.method,
                path=path,
                status_code=status_code,
                duration_ms=(time.perf_counter() - started) * 1000,
            )
        finally:
            structlog.contextvars.clear_contextvars()


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, error: Exception) -> Response:
    return PlainTextResponse(
        "Internal Server Error",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        headers={"X-Request-ID": request.state.request_id},
    )


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
    request: Request, error: DeviceAlreadyExistsError
) -> JSONResponse:
    logger.warning(
        "device_request_error",
        error_type=type(error).__name__,
        device_id=(
            device_id_digest(error.device_id) if error.device_id is not None else None
        ),
    )
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT, content={"detail": str(error)}
    )


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
    request: Request, error: DeviceNotFoundError
) -> JSONResponse:
    logger.warning(
        "device_request_error",
        error_type=type(error).__name__,
        device_id=(
            device_id_digest(error.device_id) if error.device_id is not None else None
        ),
    )
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(error)}
    )


app.include_router(
    devices_router, dependencies=[Depends(get_session, scope="function")]
)
app.include_router(
    analytics_router, dependencies=[Depends(get_session, scope="function")]
)
