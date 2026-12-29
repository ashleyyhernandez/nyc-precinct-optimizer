# NYC Precinct Optimizer

**Where are NYPD complaints concentrated, and what should leaders look at first?** This project ranks every NYC precinct using all 578,202 complaints reported in 2025 with a known borough, groups them into crime themes, forecasts the next month, and presents the results in an interactive map dashboard and a PowerPoint briefing.

**[Open the live dashboard](https://nyc-precinct-optimizer-84fmx9ur4yowycz7lv75nk.streamlit.app/)** (it may take a minute to wake up)

[![Dashboard with Precinct 75 selected on the map](outputs/dashboard.png)](https://nyc-precinct-optimizer-84fmx9ur4yowycz7lv75nk.streamlit.app/)

![Precinct ranking and felony rates](outputs/phase2_precinct_metrics.png)

## Key findings

- **Precincts 75 (Brooklyn), 40 (Bronx) and 14 (Manhattan) have the highest concern scores.** The top 10 precincts received 24% of all complaints.
- **Volume and severity are different questions.** The ranking is stable when I change the weights, but it mostly reflects volume. Ranking by felony rate alone keeps only 2 of the top 10.
- **Counting by area changes the picture.** Precinct 14, in Midtown, had about 21,600 complaints per square mile, more than twice as many as any other precinct. Precinct 75, first by total complaints, is a much larger area and had about 2,800.
- **Shoplifting is concentrated in Manhattan:** 16% of its complaints, compared with 6% in the rest of the city.
- **Staten Island has the lowest felony rate,** 26.6%, compared with 32-34% in the other boroughs.
- **The 4-week forecast missed by 6-9%** when compared with what happened in January 2026.

![Maps of total complaints and complaints per square mile](outputs/phase5_precinct_map.png)

## A mistake I fixed

My first version ranked three Staten Island precincts at the top. That was wrong, and the cause was how I collected the data.

I had taken exactly 20,000 complaints from each borough, oldest first. Staten Island has only four main precincts, so each one looked far busier than it is. Its sample also covered most of a year, while the other boroughs' covered only a few weeks.

I rebuilt the project with every complaint from the same full year. Staten Island's Precinct 120 went from 1st to 20th.

**What I learned:** check how a sample was made before trusting a ranking built from it.

## How it works

| Step | What it does | File |
|---|---|---|
| 1 | Downloads all 2025 complaints, checks none are missing, and cleans them | `notebooks/01_data_acquisition.ipynb` |
| 2 | Ranks precincts, tests the ranking, and groups descriptions into themes | `notebooks/02_text_analysis.ipynb` |
| 3 | Forecasts weekly complaints and compares them with real results | `notebooks/03_forecasting.ipynb` |
| 4 | Builds the PowerPoint briefing | `notebooks/04_executive_report.ipynb` |
| 5 | Maps the results and makes small files for the dashboard | `notebooks/05_maps_and_dashboard_data.ipynb` |
| 6 | Interactive dashboard: click a precinct to see its numbers, times and offenses | `dashboard/app.py` |
| 7 | Loads the data into SQLite and answers ten questions in SQL | `scripts/build_database.py`, `queries.sql` |

**Concern score (OES)** = 40% complaint volume + 40% felony rate + 20% completion rate. Higher means more concern.

![Crime themes by borough](outputs/phase2_heatmap.png)

![Four-week forecast by borough](outputs/phase3_forecast.png)

## Open the dashboard

Use the [live version](https://nyc-precinct-optimizer-84fmx9ur4yowycz7lv75nk.streamlit.app/), or run it on your own computer. It uses small summary files that are included here, so it runs without the full dataset.

```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

## Run the full analysis

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb
python scripts/build_database.py
sqlite3 -header data/nypd.db < queries.sql
```

The full data files are too large for GitHub. Notebook 1 downloads them again.

## Limitations

- **Complaints are not all crime.** They show what was reported to police, which depends on who reports and how areas are policed.
- **Not adjusted for people.** Precinct 14 covers part of Midtown, where many people work and visit. A rate per person could change the ranking. Complaints per square mile adjust for size only.
- **The score weights are my judgment.** They have not been tested against real outcomes. Completion rate is nearly the same everywhere (97-99%), so it adds very little.
- **The themes are rough.** One group holds 41% of complaints and mixes unrelated crimes, so I labeled it "Mixed / other".
- **The forecast is simple.** It assumes next month looks like the last one, so it misses holidays and seasonal change.

## Data

[NYPD Complaint Data Historic](https://data.cityofnewyork.us/Public-Safety/NYPD-Complaint-Data-Historic/qgea-i56i), NYC Open Data. The January 2026 check uses the current-year dataset. Precinct boundaries: [Police Precincts](https://data.cityofnewyork.us/resource/y76i-bdw7), Department of City Planning.

Built by Ashley Hernandez, M.S. Biomedical Data Science, Icahn School of Medicine at Mount Sinai.
