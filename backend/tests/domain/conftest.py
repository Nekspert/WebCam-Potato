import pytest

from app.core.config import GameRulesConfig


@pytest.fixture()
def game_rules() -> GameRulesConfig:
    """Deterministic gameplay rules for domain tests (seeded RNG)."""

    return GameRulesConfig(rng_seed=20240101)
