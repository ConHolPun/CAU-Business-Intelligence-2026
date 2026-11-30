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


def add_station_features(train, other):
    """Adds station_mean, station_hour_mean and baseline_pred to both tables,
    computed from train only.

    Stations (or station + hour) not seen in train get the overall train mean.
    Returns (train, other) with the new columns.
    """
    overall = train["departures"].mean()
    lookup = fit_baseline(train)
    station_mean = train.groupby("station_id")["departures"].mean().rename("station_mean")
    station_hour = (train.groupby(["station_id", "hour"])["departures"].mean()
                         .rename("station_hour_mean"))

    out = []
    for df in (train, other):
        df = (df.merge(station_mean, left_on="station_id", right_index=True, how="left")
                .merge(station_hour, left_on=["station_id", "hour"], right_index=True, how="left"))
        df[["station_mean", "station_hour_mean"]] = df[["station_mean", "station_hour_mean"]].fillna(overall)
        df["baseline_pred"] = predict_baseline(lookup, df)
        out.append(df)

    unseen = set(other["station_id"]) - set(train["station_id"])
    print(f"  Stations not in train (use overall mean): {len(unseen)}")
    return out[0], out[1]
