# Team Bysykkel

Business Intelligence — Fall 2026 · Chung-Ang University

## Project overview

_To be completed by the team._

## Code and reproducibility

### Data pipeline

Builds a table with the number of bike departures per station per hour in Oslo (April–October 2025), with weather added.

**How to run** (from this folder):

1. Get a client ID at https://frost.met.no
2. Copy `.env.example` to `.env` and add your ID: `FROST_CLIENT_ID=...`
3. Run:

```bash
pip install -r requirements.txt
python run_all.py
```

**What it does:**

1. Downloads trip data from Oslo Bysykkel → `data/raw/trips/`
2. Downloads hourly weather from Frost (Oslo Blindern) → `data/raw/weather/`
3. Checks the data → `reports/data_check.md`, `reports/stations.csv`
4. Builds the final table → `data/processed/station_hour_weather.parquet`

**The table:** one row per station per hour, with station id, name and location, time (UTC and Norwegian time), hour, weekday, month, `is_holiday` (Norwegian public holiday), `departures` (trips started), `temperature_c`, `precipitation_mm` and `wind_speed_ms`.

**Notes:**
- All times are converted to Norwegian time.
- Hours 01–04 are removed because the system is closed at night (19 trips in total in the whole period).
- The raw data and `.env` are not pushed to GitHub. The finished table (`station_hour_weather.parquet`) is, so the whole team uses the same table. Run the scripts to get the raw data.
- Sources: Oslo Bysykkel open data (NLOD) and MET Norway Frost API (CC BY 4.0).

### Models

**Final method**
- **Baseline:** the average departures for the same station, weekday and hour (training rows only).
- **Model A:** Random Forest without weather. **Model B:** the same Random Forest plus temperature, precipitation and wind. A and B use the same rows, settings and `random_state`.
- **Robustness check:** the same A/B comparison with HistGradientBoosting (`loss="poisson"`).
- **Features (A):** hour, weekday, weekend, holiday, latitude, longitude, the station's mean, the station's mean for that hour (both from training rows only), `lag_week` (same station and hour 7 days earlier) and `recent_station_hour_mean` (same station and hour, 29 to 2 days earlier). The lag features only use data known the evening before. **No `month`:** the test months are never in the training data, and tree models cannot extrapolate to a month they have not seen.
- **Split by time:** train Apr–Aug, test Sep–Oct (used once for the final numbers). Tuning uses Apr–Jul and validates on Aug.
- **Main measure:** MAE. Shared error measures are in `src/metrics.py`.

**Scripts** (run from the `src` folder, in this order)

| Script | What it does | Output in `results/` |
|---|---|---|
| `05c_lag_features.py` | Tunes RF and HGB-poisson (+ lag) on August | `august_lag_comparison.csv`, `august_daily_total_mae.csv`, `lag_chosen_settings.json` |
| `05d_august_checks.py` | Checks on August: bias, same rows, holidays, plot | `august_bias.csv`, `august_daily_totals.png` |
| `06_models_final.py` | **Final run:** train Apr–Aug, predict Sep–Oct once | `test_results.csv`, `predictions_test.csv`, `feature_importance_B.csv` |
| `07_weather_sensitivity.py` | The 10 most and 10 least weather-sensitive stations | `weather_sensitive_stations.csv` |
| `08_weather_ablation.py` | Weather ablation on Sep–Oct (same setup as 06): A, A + temperature, A + precipitation, A + wind, B | `ablation_results.csv` |

**Outdated results** (made with `month` as a feature, before the final method was chosen; kept for the history, do not use them for the final numbers):
- `results/august_validation.csv` and `results/chosen_settings.json` from `05_models_tune.py`
- `results/august_model_comparison.csv` and `results/hgb_chosen_settings.json` from `05b_compare_models.py`

**Method notes:**
- In the test we use the *observed* weather, not the forecast the operator would have the evening before. The result is therefore an upper bound on what a real weather forecast would give.
- Without `month`, the temperature also works as a signal for the season (cold April and October have fewer trips). Part of what model B gains comes from this, not only from the weather on the day.
- In the weather-sensitivity list, stations with very few trips get extreme ratios (for example Krohgstøtten hospital, 17 trips in the training months). Stations with fewer than 500 trips in the training months are therefore left out.

## Deliverables

- Proposal
- Source code / notebooks
- Presentation
- Final report

## Data and licensing

Only include data and materials that may be shared in this repository. Do not commit credentials or sensitive personal information.
