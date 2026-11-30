"""Loading, time split and features for the models.

Rule: everything that is computed from the target (averages per station) uses
training rows only. Otherwise the model would see the future.
"""
import pandas as pd

from baseline import fit_baseline, predict_baseline
from config import PROCESSED_DIR

# baseline_pred = the baseline's forecast (station + weekday + hour average). With it,
# the forest can start from the baseline and adjust it, instead of learning it from scratch.
FEATURES_A = ["hour", "weekday", "month", "is_weekend", "is_holiday",
              "latitude", "longitude", "station_mean", "station_hour_mean", "baseline_pred"]
WEATHER = ["temperature_c", "precipitation_mm", "wind_speed_ms"]
FEATURES_B = FEATURES_A + WEATHER


def load_table():
    return pd.read_parquet(PROCESSED_DIR / "station_hour_weather.parquet")


def split(df):
    """Final split: train = Apr–Aug, test = Sep–Oct."""
    return df[df["month"] <= 8].copy(), df[df["month"] >= 9].copy()


def split_tune(df):
    """Tuning split: train = Apr–Jul, validation = Aug. (Test months are not touched.)"""
    return df[df["month"] <= 7].copy(), df[df["month"] == 8].copy()


def _hour_means(fit_rows, rows):
    """station_hour_mean and baseline_pred for `rows`, computed from `fit_rows` only.

    Combinations not seen in fit_rows get the overall mean of fit_rows
    (the baseline uses its own fallbacks: station mean, then overall mean).
    """
    station_hour = fit_rows.groupby(["station_id", "hour"])["departures"].mean()
    keys = pd.MultiIndex.from_frame(rows[["station_id", "hour"]])
    sh_mean = (pd.Series(station_hour.reindex(keys).to_numpy(), index=rows.index)
                 .fillna(fit_rows["departures"].mean()))
    return sh_mean, predict_baseline(fit_baseline(fit_rows), rows)


def add_station_features(train, other):
    """Adds station_mean, station_hour_mean and baseline_pred to both tables,
    computed from train only.

    For the TRAINING rows, station_hour_mean and baseline_pred are computed
    "out-of-fold" per month: each training month gets the values from the OTHER
    training months. Otherwise a row's own departures would be part of its own
    feature, and the model would learn to trust that feature too much.
    The other rows (validation/test) use all training months.

    Stations not seen in train get the overall train mean.
    Returns (train, other) with the new columns.
    """
    train, other = train.copy(), other.copy()
    station_mean = train.groupby("station_id")["departures"].mean()
    for df in (train, other):
        df["station_mean"] = df["station_id"].map(station_mean).fillna(train["departures"].mean())

    # Training rows: out-of-fold per month
    for m in sorted(train["month"].unique()):
        in_month = train["month"] == m
        sh_mean, base = _hour_means(train[~in_month], train[in_month])
        train.loc[in_month, "station_hour_mean"] = sh_mean
        train.loc[in_month, "baseline_pred"] = base

    # Validation/test rows: all training months
    other["station_hour_mean"], other["baseline_pred"] = _hour_means(train, other)

    unseen = set(other["station_id"]) - set(train["station_id"])
    print(f"  Stations not in train (use overall mean): {len(unseen)}")
    return train, other
