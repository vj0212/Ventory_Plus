import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture
def t0() -> datetime:
    return datetime(2026, 3, 2, 10, 30)  # a Monday


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(123)


@pytest.fixture(scope="session")
def trained():
    """One trained forecaster shared across tests (LightGBM training is the slow part)."""
    from ventory.forecasting import DepletionForecaster, synthesize_history

    end = datetime(2026, 3, 2, 10, 0)
    hist, orders = synthesize_history(end, 21, np.random.default_rng(5))
    model = DepletionForecaster(n_estimators=120)
    metrics = model.fit(hist, now=end)
    return model, hist, orders, metrics, end
