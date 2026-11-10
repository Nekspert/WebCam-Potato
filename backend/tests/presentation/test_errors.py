import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.application.exceptions import (
    AlreadyInRoomError,
    ApplicationError,
    JoinTimeoutError,
    RoomNotFoundError,
    TooManyRequestsError,
)
from app.domain.enums import FinishReason
from app.domain.exceptions import (
    DomainError,
    InvalidAvatarModeError,
    InvalidCursorPositionError,
    InvalidFinishReasonError,
    InvalidMatchIdError,
    InvalidPlayerIdError,
    InvalidRoomCodeError,
    InvalidRoomStateError,
    InvalidWebRtcSignalError,
    RoomClosedError,
    UsernameTakenError,
)
from app.presentation.errors import (
    http_status_for,
    register_exception_handlers,
    ws_close_code_for,
)

pytestmark = pytest.mark.unit


class _SpecialRoomNotFound(RoomNotFoundError):
    """Subclass without its own mapping: must inherit 404 through MRO."""


class _UnknownDomainError(DomainError):
    pass


class _UnknownApplicationError(ApplicationError):
    pass


class _Payload(BaseModel):
    value: int

    @field_validator("value")
    @classmethod
    def _must_be_positive(cls, value: int) -> int:
        if value < 0:
            raise ValueError("must be positive")
        return value


@pytest.fixture()
def client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/domain/known")
    async def _domain_known() -> dict[str, str]:
        raise RoomClosedError("Room closed", {"room_code": "A7K2"})

    @app.get("/domain/invalid-room-code")
    async def _domain_invalid_room_code() -> dict[str, str]:
        raise InvalidRoomCodeError(
            "Room code must be 4 characters",
            {"alphabet": "A-HJ-NP-Z2-9"},
        )

    @app.get("/domain/invalid-finish-reason")
    async def _domain_invalid_finish_reason() -> dict[str, str]:
        FinishReason("nuclear")
        return {}

    @app.get("/domain/subclass")
    async def _domain_subclass() -> dict[str, str]:
        raise _SpecialRoomNotFound("missing")

    @app.get("/domain/unknown")
    async def _domain_unknown() -> dict[str, str]:
        raise _UnknownDomainError("boom")

    @app.get("/application/unknown")
    async def _application_unknown() -> dict[str, str]:
        raise _UnknownApplicationError("boom")

    @app.get("/application/join-timeout")
    async def _application_join_timeout() -> dict[str, str]:
        raise JoinTimeoutError("late")

    @app.get("/application/rate-limited")
    async def _application_rate_limited() -> dict[str, str]:
        raise TooManyRequestsError(
            "Too many",
            {"limit": 5, "window_sec": 60, "retry_after_sec": 60},
        )

    @app.post("/validation")
    async def _validation(payload: _Payload) -> dict[str, int]:
        return {"value": payload.value}

    @app.get("/http/415")
    async def _http_415() -> dict[str, str]:
        raise StarletteHTTPException(status_code=415, detail="Unsupported")

    @app.get("/http/409")
    async def _http_409() -> dict[str, str]:
        raise StarletteHTTPException(status_code=409, detail="Conflict")

    @app.get("/http/503")
    async def _http_503() -> dict[str, str]:
        raise StarletteHTTPException(status_code=503, detail="Unavailable")

    @app.post("/http/405")
    async def _http_405() -> dict[str, str]:
        return {}

    return TestClient(app, raise_server_exceptions=False)


def test_known_domain_error_keeps_code_and_details(client: TestClient) -> None:
    response = client.get("/domain/known")

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "ROOM_CLOSED",
            "message": "Room closed",
            "details": {"room_code": "A7K2"},
        }
    }


def test_invalid_room_code_is_validation_error(client: TestClient) -> None:
    response = client.get("/domain/invalid-room-code")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"] == {"alphabet": "A-HJ-NP-Z2-9"}


def test_invalid_finish_reason_is_validation_error(client: TestClient) -> None:
    response = client.get("/domain/invalid-finish-reason")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"] == {
        "allowed": ["timer", "forfeit", "aborted"]
    }


@pytest.mark.parametrize(
    "error",
    [
        InvalidRoomCodeError(),
        InvalidPlayerIdError(),
        InvalidMatchIdError(),
        InvalidFinishReasonError(),
        InvalidAvatarModeError(),
        InvalidCursorPositionError(),
        InvalidWebRtcSignalError(),
    ],
)
def test_identifier_validation_errors_are_422(error: DomainError) -> None:
    assert http_status_for(error) == 422


def test_subclass_is_resolved_through_mro(client: TestClient) -> None:
    response = client.get("/domain/subclass")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ROOM_NOT_FOUND"


def test_unknown_domain_error_is_500_server_error(client: TestClient) -> None:
    response = client.get("/domain/unknown")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "SERVER_ERROR"


def test_unknown_application_error_is_500_server_error(client: TestClient) -> None:
    response = client.get("/application/unknown")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "SERVER_ERROR"


def test_join_timeout_maps_to_408(client: TestClient) -> None:
    response = client.get("/application/join-timeout")

    assert response.status_code == 408
    assert response.json()["error"]["code"] == "JOIN_TIMEOUT"


def test_rate_limit_sets_retry_after(client: TestClient) -> None:
    response = client.get("/application/rate-limited")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert response.json()["error"]["code"] == "TOO_MANY_REQUESTS"


def test_request_validation_details_are_json_serializable(
    client: TestClient,
) -> None:
    response = client.post("/validation", json={"value": -1})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["errors"][0]["ctx"]["error"] == {}


def test_method_not_allowed_is_not_validation_error(client: TestClient) -> None:
    response = client.get("/http/405")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_unsupported_media_type_is_mapped(client: TestClient) -> None:
    response = client.get("/http/415")

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_bare_409_is_server_error(client: TestClient) -> None:
    response = client.get("/http/409")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "SERVER_ERROR"


def test_service_unavailable_is_mapped(client: TestClient) -> None:
    response = client.get("/http/503")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (InvalidRoomStateError(), 4409),
        (UsernameTakenError(), 4409),
        (AlreadyInRoomError(), 4409),
        (TooManyRequestsError(), 4429),
        (JoinTimeoutError(), 4408),
        (_UnknownDomainError(), 4500),
    ],
)
def test_ws_close_code_mapping(error: Exception, expected: int) -> None:
    assert ws_close_code_for(error) == expected
