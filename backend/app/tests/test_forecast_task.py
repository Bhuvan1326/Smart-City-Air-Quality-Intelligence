"""
Unit tests for app.workers.tasks.forecast's pure logic (feature building,
the statistical/model-blended forecast, and model-registry loading). These
don't touch the database -- _forecast_async/_retrain_async (the DB-backed
orchestration around this logic) are integration-tested separately.
"""

import numpy as np

from app.workers.tasks.forecast import (
    _build_forecast_features,
    _load_latest_model,
    _statistical_forecast,
)



def test_build_forecast_features_shape_and_order():
    features = _build_forecast_features(
        current_aqi=120.0, hour=8, day_of_week=2, ward="W03"
    )
    assert features.shape == (1, 8)
    row = features[0]
    assert row[0] == 120.0
    assert row[1] == 8
    assert row[2] == 2
    assert row[3] == 0
    assert row[4] == 1


def test_build_forecast_features_weekend_and_non_industrial_flags():
    features = _build_forecast_features(
        current_aqi=80.0, hour=14, day_of_week=6, ward="W01"
    )
    row = features[0]
    assert row[3] == 1
    assert row[4] == 0


def test_build_forecast_features_uses_documented_climatology_placeholders():
    features = _build_forecast_features(
        current_aqi=100.0, hour=10, day_of_week=1, ward="W02"
    )
    row = features[0]
    assert row[5] == 26.0
    assert row[6] == 55.0
    assert row[7] == 3.0




def test_statistical_forecast_returns_one_entry_per_hour():
    forecasts = _statistical_forecast(current_aqi=100.0, hours_ahead=6, ward="W01")
    assert len(forecasts) == 6
    assert [f["hours_ahead"] for f in forecasts] == [1, 2, 3, 4, 5, 6]


def test_statistical_forecast_entries_have_required_explainability_fields():
    forecasts = _statistical_forecast(current_aqi=90.0, hours_ahead=3, ward="W05")
    for entry in forecasts:
        assert "aqi_forecast" in entry
        assert "confidence_score" in entry
        assert "confidence_lower" in entry
        assert "confidence_upper" in entry
        assert "contributing_factors" in entry
        assert "feature_importance" in entry
        assert (
            entry["confidence_lower"]
            <= entry["aqi_forecast"]
            <= entry["confidence_upper"]
        )


def test_statistical_forecast_aqi_never_below_floor():
    forecasts = _statistical_forecast(current_aqi=5.0, hours_ahead=24, ward="W06")
    assert all(f["aqi_forecast"] >= 10 for f in forecasts)


def test_statistical_forecast_confidence_degrades_with_lookahead():
    forecasts = _statistical_forecast(current_aqi=100.0, hours_ahead=48, ward="W01")
    confidences = [f["confidence_score"] for f in forecasts]
    assert confidences[0] >= confidences[-1]
    assert confidences[-1] >= 0.55


def test_statistical_forecast_industrial_ward_has_higher_industrial_contribution():
    industrial = _statistical_forecast(current_aqi=100.0, hours_ahead=1, ward="W04")
    residential = _statistical_forecast(current_aqi=100.0, hours_ahead=1, ward="W01")
    assert (
        industrial[0]["contributing_factors"]["industrial"]
        > residential[0]["contributing_factors"]["industrial"]
    )




class _FakeModel:
    """Always predicts a fixed AQI, regardless of input features."""

    def __init__(self, prediction: float):
        self.prediction = prediction

    def predict(self, features):
        return np.array([self.prediction])


def test_statistical_forecast_blends_model_prediction_at_h1():
    model = _FakeModel(prediction=250.0)
    forecasts = _statistical_forecast(
        current_aqi=100.0, hours_ahead=1, ward="W02", model=model
    )
    assert forecasts[0]["aqi_forecast"] == 250
    assert forecasts[0]["feature_importance"]["trained_model_weight"] == 1.0


def test_statistical_forecast_model_weight_decays_toward_zero_by_h24():
    model = _FakeModel(prediction=400.0)
    forecasts = _statistical_forecast(
        current_aqi=100.0, hours_ahead=30, ward="W02", model=model
    )
    late_entry = forecasts[-1]
    assert late_entry["feature_importance"]["trained_model_weight"] == 0.0
    assert late_entry["aqi_forecast"] < 200


def test_statistical_forecast_model_prediction_is_clipped_to_valid_aqi_range():
    model = _FakeModel(prediction=99999.0)
    forecasts = _statistical_forecast(
        current_aqi=100.0, hours_ahead=1, ward="W01", model=model
    )
    assert forecasts[0]["aqi_forecast"] <= 500


def test_statistical_forecast_survives_a_model_that_raises():
    class _BrokenModel:
        def predict(self, features):
            raise RuntimeError("corrupt model")

    forecasts = _statistical_forecast(
        current_aqi=100.0, hours_ahead=2, ward="W01", model=_BrokenModel()
    )
    assert len(forecasts) == 2
    assert all(f["aqi_forecast"] >= 10 for f in forecasts)




def test_load_latest_model_returns_none_when_registry_empty(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MODEL_REGISTRY_PATH", str(tmp_path))
    assert _load_latest_model() is None


def test_load_latest_model_returns_none_on_corrupt_file(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MODEL_REGISTRY_PATH", str(tmp_path))
    bad_file = tmp_path / "xgb_forecast_20260101.joblib"
    bad_file.write_bytes(b"not a real joblib file")

    assert _load_latest_model() is None


def test_load_latest_model_loads_most_recent_file_by_sorted_name(tmp_path, monkeypatch):
    import joblib

    from app.core.config import settings

    monkeypatch.setattr(settings, "MODEL_REGISTRY_PATH", str(tmp_path))
    (tmp_path / "xgb_forecast_20260101.joblib").write_text("placeholder")
    joblib.dump(_FakeModel(prediction=42.0), tmp_path / "xgb_forecast_20260201.joblib")

    loaded = _load_latest_model()
    assert loaded is not None
    assert loaded.predict(None)[0] == 42.0
