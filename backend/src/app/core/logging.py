"""Queue-based logging: configure once, start/stop from the app lifespan.

``dictConfig`` installs ``queue_handler`` on the root logger together with
its ``listener`` (the ``"handlers": ["console"]`` key). Log records are
then enqueued by application code and drained by one listener thread, so
the event loop never blocks on console I/O. The listener is process-global
by necessity — so is the module flag that keeps start/stop idempotent:

* double ``start`` would spawn a second drain thread;
* ``stop`` before any ``start`` raises inside ``QueueListener.stop``, which
  shutdown paths that never started logging must not hit.
"""

import asyncio
import json
import logging.config
from datetime import UTC, datetime
from logging import Logger
from logging.handlers import QueueHandler, QueueListener
from typing import Any

from .config import get_logging_config as get_logging_settings

_listener_started = False


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)


def get_logging_config() -> dict[str, Any]:
    settings = get_logging_settings()
    formatter = (
        {"()": JsonFormatter}
        if settings.log_format == "json"
        else {"format": settings.log_format}
    )
    # Uvicorn includes the JWT query in handshake logs. Debug frame logs
    # can also contain SDP. nginx supplies query-free access logs.
    transport_level = max(logging.WARNING, settings.log_level_value)

    handler = {
        "class": "logging.StreamHandler",
        "formatter": "default",
        "stream": "ext://sys.stdout",
    }

    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": formatter,
        },
        "handlers": {
            "console": handler,
            "queue_handler": {
                "class": "logging.handlers.QueueHandler",
                "handlers": ["console"],
                "respect_handler_level": True,
            },
        },
        "root": {
            "level": get_logging_settings().log_level_value,
            "handlers": ["queue_handler"],
        },
        "loggers": {
            "uvicorn": {
                "level": get_logging_settings().log_level_value,
                "handlers": ["queue_handler"],
                "propagate": False,
            },
            "websockets": {"level": transport_level},
            "uvicorn.error": {
                "level": transport_level,
                "handlers": ["queue_handler"],
                "propagate": False,
            },
            "uvicorn.access": {
                "level": transport_level,
                "handlers": [],
                "propagate": False,
            },
            "sqlalchemy.engine": {
                "level": "WARNING",
                "handlers": [],
                "propagate": True,
            },
            "alembic": {
                "level": "INFO",
                "handlers": [],
                "propagate": True,
            },
        },
    }


def _queue_listener() -> QueueListener | None:
    """The listener ``dictConfig`` attached to the root ``queue_handler``.

    ``QueueHandler.listener`` is populated by ``logging.config.dictConfig``
    (the ``"handlers"`` key), not declared on the class stubs; a process
    that never applied the config has no listener, which callers treat as
    a no-op rather than an error.
    """
    handler = logging.getHandlerByName("queue_handler")
    if not isinstance(handler, QueueHandler):
        return None
    listener: Any = getattr(handler, "listener", None)
    return listener if isinstance(listener, QueueListener) else None


def start_queue_listener() -> None:
    """Start the drain thread once; repeated calls are no-ops."""
    global _listener_started
    if _listener_started:
        return
    listener = _queue_listener()
    if listener is None:
        return
    listener.start()
    _listener_started = True


def stop_queue_listener() -> None:
    """Stop the drain thread once; stopping before start is a no-op.

    The flag is cleared even when the listener is missing or ``stop``
    raises, so one bad shutdown cannot wedge every later lifespan in this
    process.
    """
    global _listener_started
    if not _listener_started:
        return
    listener = _queue_listener()
    try:
        if listener is not None:
            listener.stop()
    finally:
        _listener_started = False


def _log_background_exit(task: asyncio.Task[None], logger: Logger) -> None:
    """Report a background task that ended for any reason other than cancel.

    ``periodic`` only returns on cancellation, so an exit recorded here is
    a defect that would otherwise stay silent until shutdown gathers the
    task's result.
    """
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error(
            "Background task %s exited unexpectedly",
            task.get_name(),
            exc_info=exc,
        )


def setup_logging() -> None:
    logging.config.dictConfig(get_logging_config())
