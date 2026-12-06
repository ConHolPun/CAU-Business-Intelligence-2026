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

### Evaluation and business numbers

All of this uses the saved test predictions (`results/predictions_test.csv`), so no model is trained again. The business functions are in `src/metrics.py`, so the results table, the figures and the dashboard use the same rules.

**Business numbers for "Tomorrow's refill plan"** (all for all test days, rainy days and dry days)
- **Right stops per day:** of the 20 stations the plan sends the vans to, how many were in that day's real top 20. Precision@20 = right stops / 20.
- **Demand covered:** real pickups at the plan's 20 stations divided by real pickups at the real top 20.
- **Daily total error:** how far the forecast of the city's total pickups is from the real total. **Bias:** positive = the plan expected too many.
- **Rainy day:** at least 1 mm of rain summed over the open hours (19 of the 61 test days).

**Scripts** (run from the `src` folder, after `06_models_final.py` and `08_weather_ablation.py`)

| Script | What it does | Output |
|---|---|---|
| `09_business_numbers.py` | Business numbers for all methods. Checks that they match `test_results.csv` | `results/business_results.csv`, `results/business_per_day.csv` |
| `10_problem_size.py` | Problem size for the service slide: hours with 0 pickups at the 50 busiest stations, training months only | `results/problem_size.csv` |
| `11_figures.py` | The five result figures | `results/figures/fig1`–`fig5` |
| `12_results_table.py` | The results table (prediction, ranking, task success) and the weather ablation table | `reports/results_table.md`, `results/results_table.csv`, `results/ablation_table.csv` |
| `13_error_analysis.py` | Error analysis: the 10 biggest misses, stations with the biggest errors, possibly empty stations, busy vs quiet and centre vs outer stations, and days won | `reports/error_analysis.md`, `results/error_analysis/` |

**Main results** (test months Sep–Oct; full tables in `reports/results_table.md`)

| | Baseline | Model A | Model B |
|---|---:|---:|---:|
| MAE (main measure) | 0.721 | 0.716 | 0.663 |
| MAE, rainy hours | 0.666 | 0.679 | 0.508 |
| Right stops of 20 | 13.3 | 13.6 | 13.4 |
| Daily total error | 970 | 1,026 | 397 |
| Daily total error, rainy days | 1,417 | 1,573 | 559 |

In short: the weather does not change **where** to refill (about 13 of 20 stations are right with or without it, because rain lowers pickups at almost all stations at once). It changes **how much**: the error in tomorrow's city total falls from about 970 to about 400 pickups a day.

**Figures** (`results/figures/`, same color per method everywhere: grey = baseline, blue = model A, red = model B)
- `fig1_mae.png`: MAE per method
- `fig2_mae_rain_dry.png`: MAE in rainy and dry hours
- `fig3_daily_total_error.png`: error in the city's total per day (**how much**)
- `fig4_daily_totals.png`: the city's total pickups per day, real vs baseline vs model B, rainy days shaded
- `fig5_right_stops.png`: right stops of 20 (**where**)

**Dashboard "Tomorrow's refill plan"** (`app/app.py`)

Pick a day in the test period and see the plan the operations team would have got the evening before: the city total (how much), the 20 stations to refill first with the weather effect per station (where), a map, how good the plan turned out to be, and a line on uncertainty. It reads only saved files, so no Frost key is needed. Start it from this folder:

```bash
streamlit run app/app.py
```

Good days to show: Tue 21 Oct and Sat 4 Oct (rainy, model B is much closer than the old plan) and a dry day for comparison.

**Evaluation notes:**
- **Problem size:** about 11,100 hours per month where one of the 50 busiest stations had 0 pickups, about 6,400 of them in daytime (07–21). 0 pickups is not proof of an empty station (it can be a quiet hour), so this is an upper bound. Use the daytime number.
- All methods have a positive bias: they expect too many pickups, because the test months (autumn) are quieter than the training months. Model B has the smallest bias.
- **Error analysis** (`reports/error_analysis.md`): the 10 biggest misses are all weekday hours without rain, mostly at 08 or 16, so probably events or one-off peaks that neither history nor weather can see. 296 daytime hours at the 50 busiest stations had 0 pickups while model B expected 3 or more (possibly empty stations). Stations far from the centre have smaller errors in pickups but larger errors compared with their demand. Model B's city total is closer than the baseline's on 52 of 61 days (17 of 19 rainy days).
- No NDCG: the decision is which 20 stations the vans visit, not the order inside the list. Recall@20 is the same number as Precision@20 here, because both lists have 20 stations.

## Deliverables

- Proposal
- Source code / notebooks
- Presentation
- Final report

## Data and licensing

Only include data and materials that may be shared in this repository. Do not commit credentials or sensitive personal information.
