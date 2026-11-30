"""Baseline: the average number of departures for the same station, weekday and hour.

Compute it on training rows only (no future data).
Fallbacks for combinations that were not in the training rows:
  1. the station's overall mean
  2. the overall mean of all stations
"""
import pandas as pd

KEYS = ["station_id", "weekday", "hour"]


def fit_baseline(train):
    """Returns a lookup (dict) with the three levels of averages."""
    return {
        "station_weekday_hour": train.groupby(KEYS)["departures"].mean().rename("pred"),
        "station": train.groupby("station_id")["departures"].mean().rename("pred_station"),
        "overall": train["departures"].mean(),
    }


def predict_baseline(lookup, df):
    """Returns one prediction per row in df (a pandas Series with the same index)."""
    merged = df[KEYS].merge(lookup["station_weekday_hour"], left_on=KEYS,
                            right_index=True, how="left")
    pred = pd.Series(merged["pred"].to_numpy(), index=df.index)  # keep df's row order and index
    station = df["station_id"].map(lookup["station"])
    return pred.fillna(station).fillna(lookup["overall"])
