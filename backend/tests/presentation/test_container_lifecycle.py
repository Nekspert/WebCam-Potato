import pytest

from app.presentation.dependencies.container import aclose_all

pytestmark = pytest.mark.unit


class _Closable:
    def __init__(
        self,
        journal: list[str],
        name: str,
        *,
        raises: Exception | None = None,
    ) -> None:
        self._journal = journal
        self._name = name
        self._raises = raises
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True
        self._journal.append(self._name)
        if self._raises is not None:
            raise self._raises


@pytest.mark.asyncio
async def test_closes_in_reverse_registration_order() -> None:
    journal: list[str] = []
    resources = (
        _Closable(journal, "first"),
        _Closable(journal, "second"),
        _Closable(journal, "third"),
    )

    await aclose_all(resources)

    assert journal == ["third", "second", "first"]


@pytest.mark.asyncio
async def test_same_object_listed_twice_is_closed_once() -> None:
    journal: list[str] = []
    only = _Closable(journal, "only")

    await aclose_all((only, only))

    assert journal == ["only"]


@pytest.mark.asyncio
async def test_one_failure_does_not_stop_the_rest() -> None:
    journal: list[str] = []
    first = _Closable(journal, "first")
    broken = _Closable(journal, "broken", raises=ValueError("boom"))
    third = _Closable(journal, "third")

    with pytest.raises(ExceptionGroup) as exc_info:
        await aclose_all((first, broken, third))

    assert isinstance(exc_info.value.exceptions[0], ValueError)
    assert first.closed and broken.closed and third.closed
    assert journal == ["third", "broken", "first"]


@pytest.mark.asyncio
async def test_empty_lifecycle_is_a_noop() -> None:
    await aclose_all(())
