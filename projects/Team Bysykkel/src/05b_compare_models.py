"""Step 5b: Can another model beat the baseline? Comparison on August only.

Train on Apr–Jul, validate on Aug (the test months are NOT used).
Compares the baseline, the Random Forest from 05_models_tune.py (same settings,
read from results/chosen_settings.json) and two HistGradientBoosting variants:
  - loss="absolute_error": aims at the median, which is what MAE rewards
  - loss="poisson": made for counts (departures are counts, often 0)
For each HGB variant the settings are chosen by model A's August MAE, and
model B uses exactly the same settings (same features as before, plus weather).

Saved as:
  results/august_model_comparison.csv
  results/hgb_chosen_settings.json
"""
import json
import time
from itertools import product
from pathlib import Path

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor

from baseline import fit_baseline, predict_baseline
from metrics import mae, mae_rain_dry
from model_prep import FEATURES_A, FEATURES_B, add_station_features, load_table, split_tune

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"

# early_stopping=False: always 300 trees, and no random inner validation split
HGB_BASE = {"max_iter": 300, "random_state": 42, "early_stopping": False}
HGB_GRID = {"max_depth": [6, 10, None], "learning_rate": [0.05, 0.1]}


# --- Temporary helper (Aurora will make the real one in metrics.py) ---------------
def top20_hits(df, pred_col, rain_mm=1.0):
    """For each day: sum predicted and actual departures per station, take the top 20
    of each, and count how many stations are in both. Returns the average number of
    hits per day for all days, rainy days and dry days.

    Rainy day = at least `rain_mm` mm of rain summed over the opening hours (the
    table has no rows for the closed hours 01–04). Rain is the same for the whole
    city, so we sum it over the unique hours, not over all station rows.
    """
    daily = df.groupby(["date", "station_id"])[["departures", pred_col]].sum()
    hits = {}
    for day, g in daily.groupby(level="date"):
        top_actual = set(g["departures"].nlargest(20).index.get_level_values("station_id"))
        top_pred = set(g[pred_col].nlargest(20).index.get_level_values("station_id"))
        hits[day] = len(top_actual & top_pred)
    hits = pd.Series(hits)

    rain_per_day = df.groupby(["date", "hour_utc"])["precipitation_mm"].first().groupby("date").sum()
    is_rain_day = rain_per_day.reindex(hits.index) >= rain_mm
    return hits.mean(), hits[is_rain_day].mean(), hits[~is_rain_day].mean()


def fit_predict(model, train, val, features):
    start = time.time()
    model.fit(train[features], train["departures"])
    return model.predict(val[features]), time.time() - start


def tune_hgb(loss, train, val):
    """Small grid on model A, then B with the same settings. Returns (settings, pred_A, pred_B)."""
    print(f"\nHGB loss={loss} – grid search (model A):")
    results = []
    for depth, lr in product(HGB_GRID["max_depth"], HGB_GRID["learning_rate"]):
        settings = {"max_depth": depth, "learning_rate": lr}
        model = HistGradientBoostingRegressor(loss=loss, **HGB_BASE, **settings)
        pred, secs = fit_predict(model, train, val, FEATURES_A)
        score = mae(val["departures"], pred)
        results.append((score, settings, pred))
        print(f"  max_depth={str(depth):>4}  learning_rate={lr:<4}  MAE={score:.4f}  ({secs:.0f} s)")
    best_score, best, pred_a = min(results, key=lambda r: r[0])
    print(f"  Chosen: {best}  (model A MAE {best_score:.4f})")
    model = HistGradientBoostingRegressor(loss=loss, **HGB_BASE, **best)
    pred_b, secs = fit_predict(model, train, val, FEATURES_B)
    print(f"  Model B fitted ({secs:.0f} s)")
    return best, pred_a, pred_b


def main():
    df = load_table()
    train, val = split_tune(df)
    print(f"Train (Apr–Jul): {len(train):,} rows  |  Validation (Aug): {len(val):,} rows")
    train, val = add_station_features(train, val)

    val["pred_baseline"] = predict_baseline(fit_baseline(train), val)

    # Random Forest: exactly the settings chosen in 05_models_tune.py
    with open(RESULTS_DIR / "chosen_settings.json") as f:
        rf_settings = json.load(f)
    for name, features in [("A", FEATURES_A), ("B", FEATURES_B)]:
        val[f"pred_RF_{name}"], secs = fit_predict(RandomForestRegressor(**rf_settings),
                                                   train, val, features)
        print(f"RF {name} fitted ({secs:.0f} s)")

    chosen = {}
    for loss, short in [("absolute_error", "HGB_abs"), ("poisson", "HGB_poisson")]:
        chosen[loss], val[f"pred_{short}_A"], val[f"pred_{short}_B"] = tune_hgb(loss, train, val)

    methods = {"Baseline": "pred_baseline",
               "RF A": "pred_RF_A", "RF B": "pred_RF_B",
               "HGB-absolute A": "pred_HGB_abs_A", "HGB-absolute B": "pred_HGB_abs_B",
               "HGB-poisson A": "pred_HGB_poisson_A", "HGB-poisson B": "pred_HGB_poisson_B"}
    rows = []
    for name, col in methods.items():
        m_rain, m_dry = mae_rain_dry(val, col)
        t_all, t_rain, t_dry = top20_hits(val, col)
        rows.append({"method": name, "MAE": mae(val["departures"], val[col]),
                     "MAE_rain": m_rain, "MAE_dry": m_dry,
                     "top20_all": t_all, "top20_rain_days": t_rain, "top20_dry_days": t_dry})
    table = pd.DataFrame(rows).set_index("method").round(4)

    rain_per_day = val.groupby(["date", "hour_utc"])["precipitation_mm"].first().groupby("date").sum()
    n_rain = int((rain_per_day >= 1.0).sum())
    print(f"\nAugust days: {len(rain_per_day)}  |  rainy days (≥ 1 mm): {n_rain}  |  "
          f"dry days: {len(rain_per_day) - n_rain}")

    table.to_csv(RESULTS_DIR / "august_model_comparison.csv")
    with open(RESULTS_DIR / "hgb_chosen_settings.json", "w") as f:
        json.dump({loss: {**HGB_BASE, **s} for loss, s in chosen.items()}, f, indent=2)

    print("\nAugust comparison (MAE: lower is better, top 20 hits out of 20: higher is better):")
    print(table.to_string())


if __name__ == "__main__":
    main()
