"""Idempotency contract of the queue-log listener controls.

``QueueListener`` is not safe to double-start (a second drain thread) or
to stop before start (raises on a ``None`` thread). The lifespan may hit
either path — repeated test clients in one process, a startup that failed
after the listener started — so the helpers must absorb both.
"""

import logging

import pytest

import app.core.logging as logging_module
from app.core.logging import setup_logging

pytestmark = pytest.mark.unit


class _FakeListener:
    def __init__(self) -> None:
        self.starts = 0
        self.stops = 0

    def start(self) -> None:
        self.starts += 1

    def stop(self) -> None:
        self.stops += 1


@pytest.fixture(autouse=True)
def _fresh_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logging_module, "_listener_started", False)


def test_start_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    listener = _FakeListener()
    monkeypatch.setattr(logging_module, "_queue_listener", lambda: listener)

    logging_module.start_queue_listener()
    logging_module.start_queue_listener()

    assert listener.starts == 1


def test_stop_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    listener = _FakeListener()
    monkeypatch.setattr(logging_module, "_queue_listener", lambda: listener)

    logging_module.start_queue_listener()
    logging_module.stop_queue_listener()
    logging_module.stop_queue_listener()

    assert listener.starts == 1
    assert listener.stops == 1


def test_stop_without_start_is_a_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logging_module, "_queue_listener", lambda: _FakeListener())

    # Must not raise: shutdown paths that never started logging exist.
    logging_module.stop_queue_listener()


def test_missing_listener_is_a_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logging_module, "_queue_listener", lambda: None)

    logging_module.start_queue_listener()
    logging_module.stop_queue_listener()


def test_dict_config_creates_a_real_listener() -> None:
    root_handlers = logging.root.handlers[:]
    root_level = logging.root.level
    try:
        setup_logging()
        listener = logging_module._queue_listener()
    finally:
        logging.root.handlers[:] = root_handlers
        logging.root.setLevel(root_level)

    assert isinstance(listener, logging_module.QueueListener)


def test_transport_does_not_log_handshake_query_or_frames(monkeypatch):
    from app.core.config import LoggingConfig

    monkeypatch.setattr(
        logging_module, "get_logging_settings", lambda: LoggingConfig(log_level="debug")
    )
    config = logging_module.get_logging_config()
    assert config["loggers"]["uvicorn.error"]["level"] >= logging.WARNING
    assert config["loggers"]["websockets"]["level"] >= logging.WARNING
    assert config["loggers"]["uvicorn.access"]["handlers"] == []


def test_json_logging_outputs_structured_record(monkeypatch):
    import json

    from app.core.config import LoggingConfig

    monkeypatch.setattr(
        logging_module, "get_logging_settings", lambda: LoggingConfig(log_format="json")
    )
    config = logging_module.get_logging_config()["formatters"]["default"]
    formatter = config["()"]()
    record = logging.LogRecord("game", logging.INFO, "", 0, "room %s", ("ready",), None)
    assert json.loads(formatter.format(record))["message"] == "room ready"
