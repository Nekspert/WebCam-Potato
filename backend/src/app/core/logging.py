import logging.config
from typing import Any

from .config import get_logging_config as get_logging_settings


def get_logging_config() -> dict[str, Any]:
    formatter = {
        "format": get_logging_settings().log_format,
    }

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
            "default": handler,
        },

        "root": {
            "level": get_logging_settings().log_level_value,
            "handlers": ["default"],
        },

        "loggers": {
            "uvicorn": {
                "level": get_logging_settings().log_level_value,
                "handlers": ["default"],
                "propagate": False,
            },
            "uvicorn.error": {
                "level": get_logging_settings().log_level_value,
                "handlers": ["default"],
                "propagate": False,
            },
            "uvicorn.access": {
                "level": get_logging_settings().log_level_value,
                "handlers": ["default"],
                "propagate": False,
            },

            "sqlalchemy.engine": {
                "level": "INFO",  # WARNING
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


def setup_logging() -> None:
    logging.config.dictConfig(get_logging_config())
