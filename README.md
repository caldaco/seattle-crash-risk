# Seattle crash risk: which 5% of streets?

[![Map of Seattle streets colored by predicted crash risk](figures/web_map.png)](https://caldaco.github.io/seattle-crash-risk/)

**[Open the live map](https://caldaco.github.io/seattle-crash-risk/)**

**Treating the 5% of street-miles ranked highest by a model would have covered 39.4% of the next year's injury crashes, compared with 28.5% for last year's worst streets, but a plain five-year crash count already gets 37.2%.**

"Covered" means the crashes happened on those streets. It does not mean they would have been prevented.

## The question

If Seattle could treat only 5% of its street-miles (about 87 of 1,748), how many of next year's injury crashes would fall on the streets we picked? And does a model beat picking last year's worst streets?

I treated it like a backtest. For each year from 2020 to 2025, every method ranks streets using only the crash reports the city had on file on 1 January. The rankings are then scored on the 12,848 injury crashes that happened over those years.

## Results

![Share of injury crashes captured by each method](figures/capture_at_5_percent.png)

| Method | Top 1% | **Top 5%** | 95% interval at 5% | Top 10% | Serious or fatal, top 5% |
|---|---:|---:|---:|---:|---:|
| Random streets | 1.0% | **5.0%** | exact | 10.0% | 5.0% |
| Last year's crash count per mile | 9.6% | **28.5%** | 25.8% to 31.3% | 43.7% | 28.5% |
| Five-year crash count per mile | 13.1% | **37.2%** | 33.6% to 40.6% | 54.0% | 37.9% |
| Empirical Bayes | 12.3% | **36.7%** | 32.9% to 40.3% | 54.3% | 37.9% |
| Gradient boosting (Poisson) | 13.4% | **39.4%** | 35.6% to 42.9% | 57.4% | 39.3% |

- **Using more history matters most.** Five years of crashes instead of one adds 8.7 points (95% interval 7.3 to 9.9).
- **The model adds a small, consistent gain.** It beats the five-year count by 2.3 points (95% interval 1.6 to 2.7) and came out ahead in 6 of 6 test years. Against last year's count, the gain is 11.0 points (95% interval 9.2 to 12.3).
- **Empirical Bayes did not help overall.** It differs from the five-year count by -0.5 points (95% interval -0.9 to 0.1). Pulling short streets toward the average did not improve the ranking at this budget. It does help when only mid-block crashes are counted (40.2% against 37.9%).

A city without a modeling team would lose little by ranking streets on five years of crashes per mile. Model settings were fixed before any test result was seen and were not tuned afterwards.

<details>
<summary>Results by year (top 5% of street-miles)</summary>

| Test year | Last year's count | Five-year count | Empirical Bayes | Gradient boosting |
|---|---:|---:|---:|---:|
| 2020 | 32.1% | 38.8% | 39.2% | 40.4% |
| 2021 | 28.2% | 37.2% | 37.1% | 40.0% |
| 2022 | 29.2% | 37.8% | 36.5% | 40.3% |
| 2023 | 27.1% | 36.2% | 35.7% | 37.7% |
| 2024 | 27.3% | 36.2% | 35.7% | 38.8% |
| 2025 | 27.0% | 36.8% | 35.7% | 39.7% |

</details>

### Compared with the city's High Injury Network

SDOT's 2024 High Injury Network covers 170 in-scope miles (9.7% of the total). This table gives every method that same mileage, with rankings frozen at 1 January 2024, and scores them on 2025 crashes.

| Ranking | 2025 injury crashes captured | Difference from the city network (95% interval) |
|---|---:|---:|
| SDOT 2024 High Injury Network | 47.6% |  |
| Last year's crash count per mile | 41.8% | -5.7 points (-8.8 to -2.1) |
| Five-year crash count per mile | 52.6% | +5.0 points (+2.4 to +8.1) |
| Empirical Bayes | 53.7% | +6.1 points (+3.8 to +8.9) |
| Gradient boosting (Poisson) | 56.5% | +9.0 points (+6.5 to +12.1) |

**Treat this as descriptive, not as a fair contest.** SDOT's [2024 Vision Zero Action Plan](https://www.seattle.gov/documents/Departments/SDOT/VisionZero/VZ_Action_Plan.pdf) (page 52) says the score uses "the past five years" of crashes but does not say which years, and the layer has been re-uploaded since it was first published in April 2024. I tried to infer the window from the scores, but every candidate fits about equally well (rank correlations of 0.74 to 0.78). The network also has a different job: it scores arterial corridors about a mile long, which suits planning a project, while my rankings can pick single blocks.

### Where crashes cluster

![Hot spots of injury crashes](figures/map_hot_spots.png)

- Injury crash rates are clustered: Moran's I is 0.27 (p = 0.001) for mid-block crashes. Including intersection crashes gives 0.53, but that is inflated, because splitting one crash among touching streets makes neighbors look alike.
- Getis-Ord Gi* finds 3,359 hot-spot segments after correcting for multiple testing (4,532 before). They hold 14% of street-miles and 45% of injury crashes.

More maps: [crash rate](figures/map_crash_rate.png), [predicted risk](figures/map_predicted_risk.png), [model against last year's worst](figures/map_model_vs_last_year.png).

## Method

1. **Data.** 264,334 crash records, 23,231 in-scope street segments and the city's High Injury Network, downloaded 2026-12-29 from Seattle's open data. Row counts are checked against the server.
2. **Assign crashes to streets** ([SQL](sql/03_assign_crashes.sql)). Mid-block crashes go to the nearest segment within 50 feet. Intersection crashes are split equally among the streets that meet there, so totals are preserved. 98.4% of 36,449 injury crashes were assigned.
3. **Build features** ([SQL](sql/05_features.sql)). Crash history over the past one and five years, crashes on touching streets, and road attributes, using only reports filed before the test year.
4. **Rank streets** ([code](src/models.py)) five ways: random, last year's count, five-year count, empirical Bayes, and a Poisson gradient boosting model.
5. **Score** ([code](src/metrics.py)). The share of injury crashes on the top 1%, 5% and 10% of street-miles. Intervals come from 2,000 draws of a bootstrap that resamples one-mile blocks, because nearby streets are not independent.

Distances use EPSG:2926 (feet). EPSG:4326 is used only for the web map.

### What the data needed

- **The injury count fields could not be trusted.** They are mostly blank before 2013, so injury crashes are identified from the severity field.
- **Recording changed in 2013.** Injury crashes jump from 1,524 in 2012 to 3,411 in 2013, so the study starts in 2013.
- **Reports arrive late.** 23% of 2025 injury crashes were filed after the year ended, and 1% of 2024 reports took more than 315 days. 2026 is excluded as incomplete, and the backtest hides reports that had not been filed yet.
- **The original collisions address now requires a login.** This project uses the city's current public layer, `Collisions_All_Years_(ACTIVE)`.
- **Left out:** 357 injury crashes with no location, 215 on freeways, trails or other streets the city would not treat, and 120 duplicate records of any severity.

### Do the choices matter?

The snap distance does not. The city has already placed mid-block crashes on its street lines (largest distance less than 0.001 feet), and my nearest-street match agrees with the city's own street ID 100% of the time. The table shows the choices that could matter, at 5% of street-miles.

| Assumption | Last year's count | Five-year count | Empirical Bayes | Gradient boosting |
|---|---:|---:|---:|---:|
| Main analysis | 28.5% | 37.2% | 36.7% | 39.4% |
| Crash date only (ignores filing delays) | 29.8% | 37.4% | 36.9% | 39.7% |
| Intersection crashes go only to the biggest streets | 35.1% | 45.4% | 45.6% | 47.0% |
| Mid-block crashes only | 26.9% | 37.9% | 40.2% | 43.1% |

The levels move, but the order of the last-year count, the five-year count and the model does not.

## Limitations

- **There is no traffic volume.** This shows where crashes concentrate, not the risk to each driver, cyclist or pedestrian. Busy streets rank high partly because they are busy.
- **Crashes are underreported,** and probably not evenly across neighborhoods or types of road user.
- **Nothing here is causal.** Crashes on a street are not crashes a project would prevent. Streets picked after a bad year also tend to improve on their own.
- **Street attributes are a present-day snapshot.** A speed limit changed in 2023 appears in every year, so the model sees some information it would not have had. Without any road attributes, the model captures 39.1% at 5%. The crash-count methods do not use attributes.
- **Severity can be revised after filing.** The backtest knows when a report was added but not what it said at the time.
- **2020 and 2021 include the pandemic,** and crash reports for late 2017 look incomplete.
- **Many picks are single blocks.** A real program would group them into projects.

## Run it

Needs Python 3.12. The download is about a minute.

```bash
git clone https://github.com/caldaco/seattle-crash-risk.git
cd seattle-crash-risk
make all     # environment, download, SQL, analysis, figures, web map, notebook, README
make test
```

The city updates its data daily, so a new download will shift the numbers slightly. [`results/data_manifest.json`](results/data_manifest.json) records what was used here. Every number in this README is filled in from [`results/`](results/) by [`src/report.py`](src/report.py).

| Folder | Contents |
|---|---|
| `sql/` | Staging, spatial joins, crash assignment and features (DuckDB) |
| `src/` | Download, models, backtest, statistics, maps and export |
| `tests/` | Coordinate systems, crash totals, data leakage and the capture metric |
| `notebooks/` | A walk through the analysis |
| `docs/` | The web map |

Data: City of Seattle, Seattle Department of Transportation. The city makes no warranty about its accuracy. Code: [MIT license](LICENSE). The map uses [MapLibre GL JS](https://maplibre.org/) and [OpenFreeMap](https://openfreemap.org/).
