"""Error measures shared by the whole team.

MAE (mean absolute error) is the main measure: "on average, how many pickups
is the forecast off by, per station per hour". RMSE is an extra that punishes
large misses more.
"""
import numpy as np
import pandas as pd


def mae(y, pred):
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(pred))))


def rmse(y, pred):
    return float(np.sqrt(np.mean((np.asarray(y) - np.asarray(pred)) ** 2)))


def mae_rain_dry(df, pred_col):
    """MAE in rainy hours (precipitation_mm > 0) and in dry hours (= 0).

    Returns (mae_rain, mae_dry).
    """
    rain = df["precipitation_mm"] > 0
    dry = df["precipitation_mm"] == 0
    return (mae(df.loc[rain, "departures"], df.loc[rain, pred_col]),
            mae(df.loc[dry, "departures"], df.loc[dry, pred_col]))


def busiest_stations(train, n=50):
    """The n stations with the most departures in the TRAINING rows."""
    return set(train.groupby("station_id")["departures"].sum().nlargest(n).index)


def mae_busy_quiet(df, pred_col, busy_ids):
    """MAE for the busiest stations and for the rest. Returns (mae_busy, mae_quiet)."""
    busy = df["station_id"].isin(busy_ids)
    return (mae(df.loc[busy, "departures"], df.loc[busy, pred_col]),
            mae(df.loc[~busy, "departures"], df.loc[~busy, pred_col]))


def evaluate(df, pred_cols, busy_ids):
    """One tidy table: a row per method, a column per measure.

    df must have 'departures', 'precipitation_mm', 'station_id' and the prediction columns.
    pred_cols maps a method name to its column, e.g. {"Baseline": "pred_baseline"}.
    """
    rows = []
    for name, col in pred_cols.items():
        mae_rain, mae_dry = mae_rain_dry(df, col)
        mae_busy, mae_quiet = mae_busy_quiet(df, col, busy_ids)
        rows.append({"method": name,
                     "MAE": mae(df["departures"], df[col]),
                     "RMSE": rmse(df["departures"], df[col]),
                     "MAE_rain": mae_rain, "MAE_dry": mae_dry,
                     "MAE_busy": mae_busy, "MAE_quiet": mae_quiet})
    return pd.DataFrame(rows).set_index("method").round(4)


# --- Aurora: top 20 / business functions go here (right_stops_per_day, demand_covered) ---
