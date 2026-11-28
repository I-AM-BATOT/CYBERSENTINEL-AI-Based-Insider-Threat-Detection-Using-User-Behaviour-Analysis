"""The API must not crash when the data files are missing (e.g. before they are copied into /data)."""
import pandas as pd

from app.services.store import DataStore


def test_empty_store_methods_do_not_crash():
    s = DataStore()
    assert s.overview(90)["kpis"] == {}
    assert s.list_users(None, None, "max_risk", "desc", 1, 25)["items"] == []
    assert s.user_detail("X") is None
    assert s.alert_detail("X|2010-01-01") is None
    assert s.risk_histogram() == []
    assert s.data_range() == {"start": None, "end": None}
    assert len(s.filter_alerts("high", "a", None, None, 10, "day", "desc")) == 0
    assert list(s.alerts.columns).count("alert_id") == 1 and isinstance(s.users, pd.DataFrame)
