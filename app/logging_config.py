"""Application logging setup and privacy-safe device identifiers."""

import hashlib
import logging
import sys
from typing import Any

import structlog
from structlog.typing import EventDict, WrappedLogger

_SENSITIVE_FIELDS = frozenset({"password", "token", "api_key", "authorization", "secret"})


class _SafeBoundLogger(structlog.stdlib.BoundLogger):
    """Prevent stdlib from appending the unsanitized exception traceback."""

    def exception(self, event: str | None = None, *args: Any, **kw: Any) -> Any:
        kw.setdefault("exc_info", True)
        return self._proxy_to_logger("error", event, *args, **kw)


def _safe_exception_stack(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    if event_dict.pop("exc_info", False):
        traceback = sys.exc_info()[2]
        frames = []
        while traceback is not None:
            frame = traceback.tb_frame
            frames.append(
                {
                    "file": frame.f_code.co_filename,
                    "line": traceback.tb_lineno,
                    "function": frame.f_code.co_name,
                }
            )
            traceback = traceback.tb_next
        event_dict["stack_trace"] = frames
    return event_dict


def _safe_event_fields(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    safe = {
        key: event_dict[key]
        for key in (
            "event",
            "level",
            "timestamp",
            "device_id",
            "request_id",
            "method",
            "path",
            "status_code",
            "duration_ms",
            "error_type",
            "stack_trace",
        )
        if key in event_dict
    }
    safe.update(
        (key, value)
        for key, value in event_dict.items()
        if key.casefold() in _SENSITIVE_FIELDS
    )
    return safe


def _redact_sensitive_fields(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    return {
        key: "***" if key.casefold() in _SENSITIVE_FIELDS else value
        for key, value in event_dict.items()
    }


def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _safe_exception_stack,
            _safe_event_fields,
            _redact_sensitive_fields,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=_SafeBoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,
    )
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)


def device_id_digest(device_id: str) -> str:
    return hashlib.sha256(device_id.encode("utf-8", errors="surrogatepass")).hexdigest()
