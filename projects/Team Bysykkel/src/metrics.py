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


# --- Business numbers for "Tomorrow's refill plan" (Aurora) ---------------------------
# Everything here works on one row per station and hour, with the columns 'date',
# 'station_id', 'departures' (real pickups) and one column per method's predictions.
# A "day" is one date in Oslo time. The plan is made per day, so every function first
# sums the hours of a day.

WEATHER_COLS = ["temperature_c", "precipitation_mm", "wind_speed_ms"]


def add_weather(preds, table):
    """Join the hourly weather and the station position onto the saved predictions.

    preds: results/predictions_test.csv ('datetime' is local time with offset).
    table: data/processed/station_hour_weather.parquet.
    The weather is the same for the whole city, so it is joined on the UTC hour
    (the same key Attal used, safe across the summer time change on 26 Oct).
    """
    out = preds.copy()
    out["station_id"] = out["station_id"].astype(str)
    out["hour_utc"] = pd.to_datetime(out["datetime"], utc=True)
    weather = table.groupby("hour_utc")[WEATHER_COLS].first()
    stations = (table.assign(station_id=table["station_id"].astype(str))
                     .groupby("station_id")[["latitude", "longitude"]].first())
    out = out.join(weather, on="hour_utc").join(stations, on="station_id")
    missing = out[WEATHER_COLS + ["latitude"]].isna().any(axis=1).sum()
    if missing:
        raise ValueError(f"{missing} rows got no weather or position")
    return out


def rain_day(df, rain_mm=1.0):
    """True/False per date: rainy day = at least rain_mm mm of rain summed over the
    open hours. Rain is the same for the whole city, so it is summed over the unique
    hours, not over all station rows. Same rule everywhere in the project."""
    per_day = df.groupby(["date", "hour_utc"])["precipitation_mm"].first().groupby("date").sum()
    return per_day >= rain_mm


def _per_station_day(df, pred_col, actual_col="departures"):
    return df.groupby(["date", "station_id"])[[actual_col, pred_col]].sum()


def right_stops_per_day(df, pred_col, k=20, actual_col="departures"):
    """Per date: of the k stations the plan sends the vans to (top k by predicted
    pickups that day), how many are also in the real top k. Precision@k = this / k.
    (Recall@k is the same number, because both lists have k stations.)"""
    daily = _per_station_day(df, pred_col, actual_col)
    hits = {}
    for day, g in daily.groupby(level="date"):
        real = set(g[actual_col].nlargest(k).index.get_level_values("station_id"))
        plan = set(g[pred_col].nlargest(k).index.get_level_values("station_id"))
        hits[day] = len(real & plan)
    return pd.Series(hits, name="right_stops")


def demand_covered(df, pred_col, k=20, actual_col="departures"):
    """Per date: real pickups at the plan's k stations divided by real pickups at the
    real top k stations (a perfect plan = 1.0)."""
    daily = _per_station_day(df, pred_col, actual_col)
    share = {}
    for day, g in daily.groupby(level="date"):
        plan_real = g.loc[g[pred_col].nlargest(k).index, actual_col].sum()
        best_real = g[actual_col].nlargest(k).sum()
        share[day] = plan_real / best_real if best_real else float("nan")
    return pd.Series(share, name="demand_covered")


def daily_total_error(df, pred_col, actual_col="departures"):
    """Per date: the city's real and predicted total pickups, the error
    (predicted - real, so positive = the plan expected too many) and its size."""
    daily = df.groupby("date")[[actual_col, pred_col]].sum()
    err = daily[pred_col] - daily[actual_col]
    return pd.DataFrame({"actual_total": daily[actual_col], "pred_total": daily[pred_col],
                         "error": err, "abs_error": err.abs()})


def all_rain_dry(per_day, rain):
    """Average of a per-day series over all days, rainy days and dry days."""
    rain = rain.reindex(per_day.index)
    return per_day.mean(), per_day[rain].mean(), per_day[~rain].mean()


def business_numbers(df, pred_cols, k=20):
    """One row per method with the business numbers, for all, rainy and dry days.

    Returns (summary table, per-day table). pred_cols maps a method name to its
    column, e.g. {"Baseline": "pred_baseline"}.
    """
    rain = rain_day(df)
    rows, per_day = [], []
    for name, col in pred_cols.items():
        stops = right_stops_per_day(df, col, k)
        covered = demand_covered(df, col, k)
        total = daily_total_error(df, col)
        row = {"method": name}
        for label, series in [("right_stops", stops),
                              ("precision_at_20", stops / k),
                              ("demand_covered_pct", 100 * covered),
                              ("daily_total_error", total["abs_error"]),
                              ("bias_per_day", total["error"])]:
            a, r, d = all_rain_dry(series, rain)
            row.update({f"{label}_all": a, f"{label}_rain_days": r, f"{label}_dry_days": d})
        rows.append(row)
        per_day.append(total.assign(method=name, right_stops=stops, demand_covered=covered,
                                    rain_day=rain.reindex(total.index)))
    summary = pd.DataFrame(rows).set_index("method").round(4)
    per_day = pd.concat(per_day).rename_axis("date").reset_index().round(4)
    return summary, per_day

