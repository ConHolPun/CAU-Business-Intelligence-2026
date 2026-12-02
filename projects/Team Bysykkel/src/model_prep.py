"""Loading, time split and features for the models.

Rule: everything that is computed from the target (averages per station) uses
training rows only. Otherwise the model would see the future.
"""
import pandas as pd

from config import PROCESSED_DIR

# No "month": the test months (Sep–Oct) are never in the training data, and tree
# models cannot extrapolate to a month they have not seen (they would treat them
# like the last training month).
FEATURES_A = ["hour", "weekday", "is_weekend", "is_holiday",
              "latitude", "longitude", "station_mean", "station_hour_mean"]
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


LAGS = ["lag_week", "recent_station_hour_mean"]


def add_lag_features(df):
    """Adds two features that are fully known the evening before the row's day:

      lag_week: departures for the same station and hour 7 days earlier
      recent_station_hour_mean: mean for the same station and hour over 28 days,
                                from 29 to 2 days before (the day before is left
                                out, because its last hours are not known yet
                                when the plan is made in the evening)

    Because they only look backwards, they can be computed on the whole table before
    the split. Missing values (start of April, or a station not in use) stay NaN here;
    add_station_features fills them with station_hour_mean.
    """
    df = df.copy()
    df["day"] = pd.to_datetime(df["date"])

    # One column per (station, hour), one row per day (empty when the station was not in use)
    daily = df.pivot_table(index="day", columns=["station_id", "hour"], values="departures")
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), freq="D"))

    lag_week = daily.shift(7)                                    # 7 days earlier
    recent = daily.shift(2).rolling(28, min_periods=1).mean()    # days t-29 ... t-2

    for name, wide in [("lag_week", lag_week), ("recent_station_hour_mean", recent)]:
        long = wide.unstack().rename(name)  # index: station_id, hour, day
        df = df.merge(long, left_on=["station_id", "hour", "day"], right_index=True, how="left")
    return df.drop(columns="day")


def add_station_features(train, other):
    """Adds station_mean and station_hour_mean to both tables, computed from train only.

    Stations (or station + hour) not seen in train get the overall train mean.
    Returns (train, other) with the new columns.
    """
    overall = train["departures"].mean()
    station_mean = train.groupby("station_id")["departures"].mean().rename("station_mean")
    station_hour = (train.groupby(["station_id", "hour"])["departures"].mean()
                         .rename("station_hour_mean"))

    out = []
    for df in (train, other):
        df = (df.merge(station_mean, left_on="station_id", right_index=True, how="left")
                .merge(station_hour, left_on=["station_id", "hour"], right_index=True, how="left"))
        df[["station_mean", "station_hour_mean"]] = df[["station_mean", "station_hour_mean"]].fillna(overall)
        # Lag features (if added): missing values get station_hour_mean
        for col in LAGS:
            if col in df:
                df[col] = df[col].fillna(df["station_hour_mean"])
        out.append(df)

    unseen = set(other["station_id"]) - set(train["station_id"])
    print(f"  Stations not in train (use overall mean): {len(unseen)}")
    return out[0], out[1]
