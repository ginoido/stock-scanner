import numpy as np
import pandas as pd

from scanner import macro_study as m


def test_reaction_days_premarket_and_after_close():
    trading = pd.DatetimeIndex(["2024-01-10", "2024-01-11", "2024-01-12", "2024-01-16"])
    ts = pd.Series(pd.to_datetime(["2024-01-11 13:30",    # 08:30 ET -> same day
                                   "2024-01-11 21:30",    # 16:30 ET -> next day
                                   "2024-01-13 13:30"]))  # Saturday -> next trading day
    out = m.reaction_days(ts, trading)
    assert list(out.dt.strftime("%Y-%m-%d")) == ["2024-01-11", "2024-01-12", "2024-01-16"]


def test_rolling_scale_point_in_time_and_robust():
    v = np.array([1.0, -1, 1, -1, 1, -1, 1, -1, 1, -1, 1, -1, 1, -1, 100.0, 1, -1])
    s = m.rolling_scale(v)
    assert np.isfinite(s).all()
    # the outlier at index 14 does not change its own scale, nor blow up the next ones
    assert s[14] < 5
    assert s[15] < 5


def test_slope_recovers_known_relation():
    rng = np.random.default_rng(0)
    x = rng.normal(size=200)
    y = 0.5 * x + rng.normal(scale=0.1, size=200)
    b, t, n = m._slope(x, y)
    assert abs(b - 0.5) < 0.05 and t > 10 and n == 200
