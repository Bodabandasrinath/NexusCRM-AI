"""Sales Time-Series Forecasting (Exponential Smoothing, ARIMA, optional Prophet) and CLV Prediction."""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, update
from sqlalchemy.orm import Session
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

from app.ml.registry import save_model_artifact
from app.models.crm import Customer
from app.models.ml import SalesForecast

CLV_FEATURES = [
    "frequency",
    "avg_transaction_value",
    "recency_days",
    "account_age_days",
    "total_tickets",
]


def _mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    mask = np.abs(y_true) > 1e-6
    if not mask.any():
        return 0.0
    return float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)


def _month_end(dt: date) -> date:
    last_day = calendar.monthrange(dt.year, dt.month)[1]
    return date(dt.year, dt.month, last_day)


def train_and_generate_sales_forecast(
    db: Session,
    *,
    horizon_months: int = 3,
    created_by_id: Optional[int] = None,
) -> dict[str, Any]:
    """Compare Exponential Smoothing, ARIMA, and optional Prophet on chronological holdout and forecast."""
    rev_df = pd.read_sql("SELECT month, revenue FROM v_monthly_revenue ORDER BY month", db.bind)
    if len(rev_df) < 6:
        raise ValueError("At least 6 months of completed transactions are required for forecasting.")

    rev_df["ds"] = pd.to_datetime(rev_df["month"] + "-01")
    rev_df = rev_df.sort_values("ds").set_index("ds").asfreq("MS")
    series = rev_df["revenue"].ffill().astype(float)

    test_len = min(3, max(1, len(series) // 5))
    train_s = series.iloc[:-test_len]
    test_s = series.iloc[-test_len:]

    candidates: dict[str, dict[str, Any]] = {}

    # 1. Holt-Winters Exponential Smoothing
    try:
        seasonal_mode = "add" if len(train_s) >= 24 else None
        hw_model = ExponentialSmoothing(
            train_s,
            trend="add",
            seasonal=seasonal_mode,
            seasonal_periods=12 if seasonal_mode else None,
        ).fit(optimized=True)
        hw_pred = np.maximum(hw_model.forecast(test_len).to_numpy(dtype=float), 0.0)
        candidates["ExponentialSmoothing"] = {
            "mae": round(float(mean_absolute_error(test_s, hw_pred)), 2),
            "rmse": round(float(np.sqrt(mean_squared_error(test_s, hw_pred))), 2),
            "mape": round(_mape(test_s.to_numpy(dtype=float), hw_pred), 2),
        }
    except Exception:
        pass

    # 2. ARIMA / SARIMAX(1,1,1)
    try:
        arima_model = SARIMAX(train_s, order=(1, 1, 1), enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
        arima_pred = np.maximum(arima_model.forecast(steps=test_len).to_numpy(dtype=float), 0.0)
        candidates["ARIMA"] = {
            "mae": round(float(mean_absolute_error(test_s, arima_pred)), 2),
            "rmse": round(float(np.sqrt(mean_squared_error(test_s, arima_pred))), 2),
            "mape": round(_mape(test_s.to_numpy(dtype=float), arima_pred), 2),
        }
    except Exception:
        pass

    # 3. Optional Prophet if installed
    try:
        from prophet import Prophet  # type: ignore

        p_df = pd.DataFrame({"ds": train_s.index, "y": train_s.values})
        m = Prophet(yearly_seasonality=len(train_s) >= 24, weekly_seasonality=False, daily_seasonality=False)
        m.fit(p_df)
        future = m.make_future_dataframe(periods=test_len, freq="MS")
        fc = m.predict(future).tail(test_len)
        p_pred = np.maximum(fc["yhat"].to_numpy(dtype=float), 0.0)
        candidates["Prophet"] = {
            "mae": round(float(mean_absolute_error(test_s, p_pred)), 2),
            "rmse": round(float(np.sqrt(mean_squared_error(test_s, p_pred))), 2),
            "mape": round(_mape(test_s.to_numpy(dtype=float), p_pred), 2),
        }
    except Exception:
        pass

    if not candidates:
        # Simple linear trend fallback if series is tiny/constant
        x = np.arange(len(train_s))
        slope, intercept = np.polyfit(x, train_s.values, 1)
        lin_pred = np.maximum(intercept + slope * np.arange(len(train_s), len(series)), 0.0)
        candidates["LinearTrend"] = {
            "mae": round(float(mean_absolute_error(test_s, lin_pred)), 2),
            "rmse": round(float(np.sqrt(mean_squared_error(test_s, lin_pred))), 2),
            "mape": round(_mape(test_s.to_numpy(dtype=float), lin_pred), 2),
        }

    best_algo = min(candidates.keys(), key=lambda k: candidates[k]["rmse"])
    best_err = candidates[best_algo]

    # Refit winning algorithm on full series for out-of-sample forecast
    future_dates = pd.date_range(series.index[-1] + pd.offsets.MonthBegin(1), periods=horizon_months, freq="MS")
    if best_algo == "ExponentialSmoothing":
        seasonal_mode = "add" if len(series) >= 24 else None
        full_fit = ExponentialSmoothing(
            series, trend="add", seasonal=seasonal_mode, seasonal_periods=12 if seasonal_mode else None
        ).fit(optimized=True)
        in_sample = np.maximum(full_fit.fittedvalues.to_numpy(dtype=float), 0.0)
        future_mean = np.maximum(full_fit.forecast(horizon_months).to_numpy(dtype=float), 0.0)
        resid_std = float(np.std(series.values - in_sample))
        lower_ci = np.maximum(future_mean - 1.96 * resid_std, 0.0)
        upper_ci = future_mean + 1.96 * resid_std
    elif best_algo == "ARIMA":
        full_fit = SARIMAX(series, order=(1, 1, 1), enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
        in_sample = np.maximum(full_fit.fittedvalues.to_numpy(dtype=float), 0.0)
        fc_res = full_fit.get_forecast(steps=horizon_months)
        future_mean = np.maximum(fc_res.predicted_mean.to_numpy(dtype=float), 0.0)
        ci = fc_res.conf_int(alpha=0.05).to_numpy(dtype=float)
        lower_ci = np.maximum(ci[:, 0], 0.0)
        upper_ci = np.maximum(ci[:, 1], future_mean)
    else:
        x = np.arange(len(series))
        slope, intercept = np.polyfit(x, series.values, 1)
        in_sample = np.maximum(intercept + slope * x, 0.0)
        future_mean = np.maximum(intercept + slope * np.arange(len(series), len(series) + horizon_months), 0.0)
        resid_std = float(np.std(series.values - in_sample))
        lower_ci = np.maximum(future_mean - 1.96 * resid_std, 0.0)
        upper_ci = future_mean + 1.96 * resid_std

    artifact = {
        "algorithm": best_algo,
        "history_months": [d.strftime("%Y-%m") for d in series.index],
        "history_actual": [round(float(v), 2) for v in series.values],
        "metrics": best_err,
        "comparison": candidates,
    }
    reg = save_model_artifact(
        db,
        model_obj=artifact,
        domain_dir="forecasting",
        model_name="sales_forecasting",
        model_type="forecasting",
        algorithm=best_algo,
        metrics={**best_err, "comparison": candidates},
        feature_names=["monthly_revenue"],
        training_rows=len(series),
        activate=True,
        created_by_id=created_by_id,
    )

    db.execute(delete(SalesForecast))
    forecast_rows: list[SalesForecast] = []

    # Historical actual vs fitted
    for idx, dt in enumerate(series.index):
        p_start = dt.date()
        forecast_rows.append(
            SalesForecast(
                model_version_id=reg.id,
                algorithm=best_algo,
                granularity="monthly",
                period_start=p_start,
                period_end=_month_end(p_start),
                actual_revenue=round(float(series.iloc[idx]), 2),
                predicted_revenue=round(float(in_sample[idx]), 2),
                mae=best_err["mae"],
                rmse=best_err["rmse"],
                mape=best_err["mape"],
            )
        )

    # Future horizon
    for idx, dt in enumerate(future_dates):
        p_start = dt.date()
        forecast_rows.append(
            SalesForecast(
                model_version_id=reg.id,
                algorithm=best_algo,
                granularity="monthly",
                period_start=p_start,
                period_end=_month_end(p_start),
                actual_revenue=None,
                predicted_revenue=round(float(future_mean[idx]), 2),
                lower_ci=round(float(lower_ci[idx]), 2),
                upper_ci=round(float(upper_ci[idx]), 2),
                mae=best_err["mae"],
                rmse=best_err["rmse"],
                mape=best_err["mape"],
            )
        )

    db.add_all(forecast_rows)
    db.commit()

    next_month = round(float(future_mean[0]), 2)
    next_quarter = round(float(np.sum(future_mean[:3])), 2)
    return {
        "algorithm": best_algo,
        "version": reg.version,
        "evaluation": best_err,
        "comparison": candidates,
        "next_month_prediction": next_month,
        "next_quarter_prediction": next_quarter,
        "series": [
            {
                "period": r.period_start.strftime("%Y-%m"),
                "actual_revenue": r.actual_revenue,
                "predicted_revenue": r.predicted_revenue,
                "lower_ci": r.lower_ci,
                "upper_ci": r.upper_ci,
            }
            for r in forecast_rows[-18:]
        ],
    }


def _clv_tier(clv: float) -> str:
    if clv >= 15000:
        return "Platinum"
    if clv >= 6000:
        return "Gold"
    if clv >= 2000:
        return "Silver"
    return "Bronze"


def train_and_predict_clv(db: Session, *, created_by_id: Optional[int] = None) -> dict[str, Any]:
    """Train RandomForestRegressor to estimate 24-month Customer Lifetime Value and update customers."""
    df = pd.read_sql(
        """
        SELECT
            customer_id,
            recency_days,
            frequency,
            monetary_value,
            avg_transaction_value,
            total_tickets,
            signup_date,
            status
        FROM v_customer_rfm
        """,
        db.bind,
    )
    if len(df) < 25:
        raise ValueError("Not enough customers to train CLV prediction model.")

    signup_dt = pd.to_datetime(df["signup_date"], errors="coerce")
    df["account_age_days"] = (pd.Timestamp.now() - signup_dt).dt.days.clip(lower=30).fillna(180)
    # Forward-looking expected 24-month value target adjusted for retention & purchase cadence
    retention_factor = np.where(df["status"] == "churned_confirmed", 0.25, np.where(df["status"] == "inactive", 0.65, 1.35))
    annualized = (df["monetary_value"] / np.maximum(df["account_age_days"] / 365.0, 0.25)) * retention_factor
    y = np.maximum(df["monetary_value"] + annualized * 1.5, 0.0).to_numpy(dtype=float)

    X = df[CLV_FEATURES].fillna(0.0)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    pipe = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("regressor", RandomForestRegressor(n_estimators=120, max_depth=8, random_state=42, n_jobs=-1)),
        ]
    )
    pipe.fit(X_train, y_train)
    preds_test = pipe.predict(X_test)
    metrics = {
        "mae": round(float(mean_absolute_error(y_test, preds_test)), 2),
        "rmse": round(float(np.sqrt(mean_squared_error(y_test, preds_test))), 2),
        "r2_score": round(float(r2_score(y_test, preds_test)), 4),
    }

    reg = save_model_artifact(
        db,
        model_obj=pipe,
        domain_dir="clv",
        model_name="clv_prediction",
        model_type="regression",
        algorithm="RandomForestRegressor",
        metrics=metrics,
        feature_names=CLV_FEATURES,
        training_rows=len(X_train),
        activate=True,
        created_by_id=created_by_id,
    )

    all_preds = np.maximum(pipe.predict(X), 0.0)
    tier_counts: dict[str, int] = {"Platinum": 0, "Gold": 0, "Silver": 0, "Bronze": 0}
    updates = []
    for idx, cid in enumerate(df["customer_id"].tolist()):
        val = round(float(all_preds[idx]), 2)
        tier = _clv_tier(val)
        tier_counts[tier] += 1
        updates.append({"id": int(cid), "clv_predicted": val, "clv_tier": tier})

    db.execute(update(Customer), updates)
    db.commit()

    return {
        "model_version": reg.version,
        "metrics": metrics,
        "customers_scored": len(updates),
        "tier_distribution": tier_counts,
        "avg_predicted_clv": round(float(np.mean(all_preds)), 2),
    }
