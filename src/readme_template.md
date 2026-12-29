# Seattle crash risk: which 5% of streets?

[![Map of Seattle streets colored by predicted crash risk](figures/web_map.png)](https://caldaco.github.io/seattle-crash-risk/)

**[Open the live map](https://caldaco.github.io/seattle-crash-risk/)**

**Treating the 5% of street-miles ranked highest by a model would have covered {{model}} of the next year's injury crashes, compared with {{last}} for last year's worst streets, but a plain five-year crash count already gets {{five}}.**

"Covered" means the crashes happened on those streets. It does not mean they would have been prevented.

## The question

If Seattle could treat only 5% of its street-miles (about {{treated_miles}} of {{miles}}), how many of next year's injury crashes would fall on the streets we picked? And does a model beat picking last year's worst streets?

I treated it like a backtest. For each year from {{first_test}} to {{last_test}}, every method ranks streets using only the crash reports the city had on file on 1 January. The rankings are then scored on the {{tested}} injury crashes that happened over those years.

## Results

![Share of injury crashes captured by each method](figures/capture_at_5_percent.png)

{{results_table}}

- **Using more history matters most.** Five years of crashes instead of one adds {{gap_five_last}}.
- **The model adds a small, consistent gain.** It beats the five-year count by {{gap_model_five}} and came out ahead in {{gbm_wins}} of {{n_years}} test years. Against last year's count, the gain is {{gap_model_last}}.
- **Empirical Bayes did not help overall.** It differs from the five-year count by {{gap_eb_five}}. Pulling short streets toward the average did not improve the ranking at this budget. It does help when only mid-block crashes are counted ({{eb_mid}} against {{five_mid}}).

A city without a modeling team would lose little by ranking streets on five years of crashes per mile. Model settings were fixed before any test result was seen and were not tuned afterwards.

<details>
<summary>Results by year (top 5% of street-miles)</summary>

{{year_table}}

</details>

### Compared with the city's High Injury Network

SDOT's 2024 High Injury Network covers {{hin_miles}} in-scope miles ({{hin_share}} of the total). This table gives every method that same mileage, with rankings frozen at 1 January 2024, and scores them on 2025 crashes.

{{hin_table}}

**Treat this as descriptive, not as a fair contest.** SDOT's [2024 Vision Zero Action Plan](https://www.seattle.gov/documents/Departments/SDOT/VisionZero/VZ_Action_Plan.pdf) (page 52) says the score uses "the past five years" of crashes but does not say which years, and the layer has been re-uploaded since it was first published in April 2024. I tried to infer the window from the scores, but every candidate fits about equally well (rank correlations of {{rho_low}} to {{rho_high}}). The network also has a different job: it scores arterial corridors about a mile long, which suits planning a project, while my rankings can pick single blocks.

### Where crashes cluster

![Hot spots of injury crashes](figures/map_hot_spots.png)

- Injury crash rates are clustered: Moran's I is {{moran_mid}} (p = {{moran_p}}) for mid-block crashes. Including intersection crashes gives {{moran_all}}, but that is inflated, because splitting one crash among touching streets makes neighbors look alike.
- Getis-Ord Gi* finds {{hot}} hot-spot segments after correcting for multiple testing ({{hot_raw}} before). They hold {{hot_miles}} of street-miles and {{hot_crashes}} of injury crashes.

More maps: [crash rate](figures/map_crash_rate.png), [predicted risk](figures/map_predicted_risk.png), [model against last year's worst](figures/map_model_vs_last_year.png).

## Method

1. **Data.** {{crash_rows}} crash records, {{segments}} in-scope street segments and the city's High Injury Network, downloaded {{download_date}} from Seattle's open data. Row counts are checked against the server.
2. **Assign crashes to streets** ([SQL](sql/03_assign_crashes.sql)). Mid-block crashes go to the nearest segment within 50 feet. Intersection crashes are split equally among the streets that meet there, so totals are preserved. {{match_rate}} of {{injury_total}} injury crashes were assigned.
3. **Build features** ([SQL](sql/05_features.sql)). Crash history over the past one and five years, crashes on touching streets, and road attributes, using only reports filed before the test year.
4. **Rank streets** ([code](src/models.py)) five ways: random, last year's count, five-year count, empirical Bayes, and a Poisson gradient boosting model.
5. **Score** ([code](src/metrics.py)). The share of injury crashes on the top 1%, 5% and 10% of street-miles. Intervals come from {{draws}} draws of a bootstrap that resamples one-mile blocks, because nearby streets are not independent.

Distances use EPSG:2926 (feet). EPSG:4326 is used only for the web map.

### What the data needed

- **The injury count fields could not be trusted.** They are mostly blank before 2013, so injury crashes are identified from the severity field.
- **Recording changed in 2013.** Injury crashes jump from {{n2012}} in 2012 to {{n2013}} in 2013, so the study starts in 2013.
- **Reports arrive late.** {{late2025}} of 2025 injury crashes were filed after the year ended, and 1% of 2024 reports took more than {{lag99}} days. 2026 is excluded as incomplete, and the backtest hides reports that had not been filed yet.
- **The original collisions address now requires a login.** This project uses the city's current public layer, `Collisions_All_Years_(ACTIVE)`.
- **Left out:** {{no_location}} injury crashes with no location, {{out_of_scope}} on freeways, trails or other streets the city would not treat, and {{duplicates}} duplicate records of any severity.

### Do the choices matter?

The snap distance does not. The city has already placed mid-block crashes on its street lines (largest distance {{max_snap}} feet), and my nearest-street match agrees with the city's own street ID {{agreement}} of the time. The table shows the choices that could matter, at 5% of street-miles.

{{sensitivity_table}}

The levels move, but the order of the last-year count, the five-year count and the model does not.

## Limitations

- **There is no traffic volume.** This shows where crashes concentrate, not the risk to each driver, cyclist or pedestrian. Busy streets rank high partly because they are busy.
- **Crashes are underreported,** and probably not evenly across neighborhoods or types of road user.
- **Nothing here is causal.** Crashes on a street are not crashes a project would prevent. Streets picked after a bad year also tend to improve on their own.
- **Street attributes are a present-day snapshot.** A speed limit changed in 2023 appears in every year, so the model sees some information it would not have had. Without any road attributes, the model captures {{history_only}} at 5%. The crash-count methods do not use attributes.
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
