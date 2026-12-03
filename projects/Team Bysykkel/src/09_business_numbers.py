"""Step 9: business numbers for "Tomorrow's refill plan".

Uses the saved test predictions (no model is trained again) and the functions in
metrics.py, so the results table, the figures and the dashboard all use the same rules.

  Right stops per day   of the 20 stations the plan sends the vans to, how many are
                        in that day's real top 20 (Precision@20 = right stops / 20)
  Demand covered        real pickups at the plan's 20 stations / real pickups at the
                        real top 20 stations
  Daily total error     how far the forecast of the city's total pickups is from the
                        real total, and the bias (positive = expected too many)
All for all test days, rainy days (>= 1 mm) and dry days.

Saved as:
  results/business_results.csv   one row per method
  results/business_per_day.csv   one row per method and day (for figures and "days won")
"""
from pathlib import Path

import pandas as pd

from metrics import add_weather, business_numbers, rain_day

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
TABLE = ROOT / "data" / "processed" / "station_hour_weather.parquet"

METHODS = {"Baseline": "pred_baseline",
           "RF A": "pred_A", "RF B": "pred_B",
           "HGB-poisson A": "pred_hgb_A", "HGB-poisson B": "pred_hgb_B"}


def check_against_test_results(summary):
    """Right stops and the daily total error must match Anja's test_results.csv."""
    anja = pd.read_csv(RESULTS_DIR / "test_results.csv", index_col=0)
    pairs = {"right_stops_all": "top20_all", "right_stops_rain_days": "top20_rain_days",
             "daily_total_error_all": "daily_MAE_all", "bias_per_day_all": "bias_per_day_all"}
    print("\nCheck against test_results.csv (ours / Anja's):")
    for method in summary.index:
        parts = [f"{ours} {summary.loc[method, ours]:.2f} / {anja.loc[method, theirs]:.2f}"
                 for ours, theirs in pairs.items()]
        print(f"  {method:14s} " + " | ".join(parts))


def main():
    preds = pd.read_csv(RESULTS_DIR / "predictions_test.csv")
    table = pd.read_parquet(TABLE, columns=["station_id", "hour_utc", "latitude", "longitude",
                                            "temperature_c", "precipitation_mm", "wind_speed_ms"])
    df = add_weather(preds, table).rename(columns={"actual": "departures"})

    rain = rain_day(df)
    print(f"Test: {len(rain)} days, {int(rain.sum())} rainy (>= 1 mm), {int((~rain).sum())} dry")

    summary, per_day = business_numbers(df, METHODS)
    summary.to_csv(RESULTS_DIR / "business_results.csv")
    per_day.to_csv(RESULTS_DIR / "business_per_day.csv", index=False)

    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print("\nBusiness numbers (all days / rainy days / dry days):")
        print(summary.round(2).T.to_string())
    check_against_test_results(summary)


if __name__ == "__main__":
    main()
