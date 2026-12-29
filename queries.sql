-- ============================================================================
-- NYC Precinct Optimizer — SQL Analysis
-- ============================================================================
-- These queries reproduce the core analyses from the Python notebooks against
-- the same cleaned dataset, loaded into SQLite via scripts/build_database.py.
--
-- The goal isn't to replace the Python work — it's to show that the same
-- analytical questions can be answered fluently in SQL, and to make the
-- dataset queryable by anyone who prefers SQL to pandas.
--
-- Each query is annotated with:
--   • The business question it answers
--   • The SQL concepts it demonstrates
--
-- Run any query directly in SQLite:
--   sqlite3 data/nypd.db < queries.sql
-- or interactively:
--   sqlite3 data/nypd.db
-- ============================================================================


-- ----------------------------------------------------------------------------
-- Q1. Borough summary: volume, felony count, felony rate
-- ----------------------------------------------------------------------------
-- Business question: How does crime volume and severity compare across boroughs?
-- Concepts: GROUP BY, conditional aggregation with CASE, ROUND
-- ----------------------------------------------------------------------------
SELECT
    boro_nm                                                      AS borough,
    COUNT(*)                                                     AS total_complaints,
    SUM(CASE WHEN law_cat_cd = 'FELONY' THEN 1 ELSE 0 END)       AS felony_count,
    ROUND(
        100.0 * SUM(CASE WHEN law_cat_cd = 'FELONY' THEN 1 ELSE 0 END) / COUNT(*),
        2
    )                                                            AS felony_rate_pct
FROM complaints
GROUP BY boro_nm
ORDER BY total_complaints DESC;


-- ----------------------------------------------------------------------------
-- Q2. Top 10 crime types citywide
-- ----------------------------------------------------------------------------
-- Business question: What offenses dominate the complaint volume?
-- Concepts: GROUP BY, ORDER BY with LIMIT, filtering NULLs
-- ----------------------------------------------------------------------------
SELECT
    ofns_desc         AS offense,
    COUNT(*)          AS complaints
FROM complaints
WHERE ofns_desc IS NOT NULL
GROUP BY ofns_desc
ORDER BY complaints DESC
LIMIT 10;


-- ----------------------------------------------------------------------------
-- Q3. Reproduce the Operational Effectiveness Score (OES) per precinct
-- ----------------------------------------------------------------------------
-- Business question: Which precincts should leadership prioritize, based on a
-- weighted combination of volume, felony rate, and completion rate?
-- Concepts: multi-step CTEs, subqueries in SELECT
-- Note: a few complaints list the wrong borough for their precinct, so each
-- precinct is counted once and given its most common borough.
-- ----------------------------------------------------------------------------
WITH precinct_agg AS (
    SELECT
        c.addr_pct_cd                                            AS precinct,
        (SELECT b.boro_nm FROM complaints b
          WHERE b.addr_pct_cd = c.addr_pct_cd
          GROUP BY b.boro_nm ORDER BY COUNT(*) DESC LIMIT 1)     AS borough,
        COUNT(*)                                                 AS total_complaints,
        SUM(CASE WHEN law_cat_cd='FELONY' THEN 1 ELSE 0 END)     AS felony_count,
        SUM(CASE WHEN crm_atpt_cptd_cd='COMPLETED' THEN 1 ELSE 0 END) AS completed_count
    FROM complaints c
    GROUP BY c.addr_pct_cd
),
rates AS (
    SELECT
        precinct,
        borough,
        total_complaints,
        100.0 * felony_count    / total_complaints AS felony_rate,
        100.0 * completed_count / total_complaints AS completion_rate,
        100.0 * total_complaints
              / (SELECT MAX(total_complaints) FROM precinct_agg) AS volume_score
    FROM precinct_agg
)
SELECT
    precinct,
    borough,
    total_complaints,
    ROUND(felony_rate, 2)                                        AS felony_rate,
    ROUND(completion_rate, 2)                                    AS completion_rate,
    ROUND(volume_score * 0.4
        + felony_rate * 0.4
        + completion_rate * 0.2, 2)                              AS oes
FROM rates
ORDER BY oes DESC
LIMIT 15;


-- ----------------------------------------------------------------------------
-- Q4. Top 3 precincts within each borough (by volume)
-- ----------------------------------------------------------------------------
-- Business question: Which precincts are the biggest contributors to each
-- borough's complaint volume?
-- Concepts: ROW_NUMBER() window function with PARTITION BY, CTE filtering
-- ----------------------------------------------------------------------------
WITH precinct_counts AS (
    SELECT
        boro_nm,
        addr_pct_cd,
        COUNT(*) AS complaints
    FROM complaints
    WHERE addr_pct_cd IS NOT NULL
    GROUP BY boro_nm, addr_pct_cd
    HAVING COUNT(*) >= 100
),
ranked AS (
    SELECT
        boro_nm,
        addr_pct_cd,
        complaints,
        ROW_NUMBER() OVER (PARTITION BY boro_nm ORDER BY complaints DESC) AS rank_in_borough
    FROM precinct_counts
)
SELECT boro_nm AS borough, addr_pct_cd AS precinct, complaints, rank_in_borough
FROM ranked
WHERE rank_in_borough <= 3
ORDER BY borough, rank_in_borough;


-- ----------------------------------------------------------------------------
-- Q5. Crime theme distribution by borough (pivot-like output)
-- ----------------------------------------------------------------------------
-- Business question: Which crime themes are disproportionately concentrated
-- in each borough?
-- Concepts: percentage calculation over partitioned totals with window func
-- ----------------------------------------------------------------------------
SELECT
    boro_nm                                                      AS borough,
    crime_theme,
    COUNT(*)                                                     AS complaints,
    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY boro_nm),
        2
    )                                                            AS pct_of_borough
FROM complaints
WHERE crime_theme IS NOT NULL
GROUP BY boro_nm, crime_theme
ORDER BY boro_nm, pct_of_borough DESC;


-- ----------------------------------------------------------------------------
-- Q6. Weekly complaint volume with week-over-week change (Brooklyn example)
-- ----------------------------------------------------------------------------
-- Business question: How is crime volume trending week-over-week? Are there
-- noticeable jumps that warrant attention?
-- Concepts: date bucketing with strftime, LAG() window function,
-- computing deltas within partitions
-- ----------------------------------------------------------------------------
WITH weekly AS (
    SELECT
        boro_nm,
        strftime('%Y-%W', rpt_dt) AS year_week,
        COUNT(*)                        AS complaints
    FROM complaints
    WHERE rpt_dt >= '2025-01-06' AND rpt_dt < '2025-12-29'  -- full weeks only
    GROUP BY boro_nm, year_week
)
SELECT
    boro_nm                                                                  AS borough,
    year_week,
    complaints,
    LAG(complaints) OVER (PARTITION BY boro_nm ORDER BY year_week)           AS prev_week,
    complaints
        - LAG(complaints) OVER (PARTITION BY boro_nm ORDER BY year_week)     AS wow_change,
    ROUND(
        100.0 * (complaints - LAG(complaints) OVER (PARTITION BY boro_nm ORDER BY year_week))
              / NULLIF(LAG(complaints) OVER (PARTITION BY boro_nm ORDER BY year_week), 0),
        1
    )                                                                        AS wow_pct_change
FROM weekly
WHERE boro_nm = 'BROOKLYN'
ORDER BY year_week;


-- ----------------------------------------------------------------------------
-- Q7. 4-week rolling average by borough (mirrors Python forecast model)
-- ----------------------------------------------------------------------------
-- Business question: What does the smoothed weekly trend look like per borough
-- once day-to-day noise is removed?
-- Concepts: AVG() as a windowed aggregate with ROWS BETWEEN frame clause
-- ----------------------------------------------------------------------------
WITH weekly AS (
    SELECT
        boro_nm,
        strftime('%Y-%W', rpt_dt) AS year_week,
        COUNT(*)                        AS complaints
    FROM complaints
    WHERE rpt_dt >= '2025-01-06' AND rpt_dt < '2025-12-29'  -- full weeks only
    GROUP BY boro_nm, year_week
)
SELECT
    boro_nm                                                      AS borough,
    year_week,
    complaints,
    ROUND(
        AVG(complaints) OVER (
            PARTITION BY boro_nm
            ORDER BY year_week
            ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
        ),
        1
    )                                                            AS rolling_4wk_avg
FROM weekly
ORDER BY borough, year_week;


-- ----------------------------------------------------------------------------
-- Q8. Time-of-day patterns by crime theme
-- ----------------------------------------------------------------------------
-- Business question: When during the day do different crime themes peak?
-- Concepts: GROUP BY on derived buckets, conditional aggregation, ORDER BY
-- a computed column
-- ----------------------------------------------------------------------------
SELECT
    crime_theme,
    SUM(CASE WHEN hour BETWEEN 0  AND 5  THEN 1 ELSE 0 END) AS overnight_0_5,
    SUM(CASE WHEN hour BETWEEN 6  AND 11 THEN 1 ELSE 0 END) AS morning_6_11,
    SUM(CASE WHEN hour BETWEEN 12 AND 17 THEN 1 ELSE 0 END) AS afternoon_12_17,
    SUM(CASE WHEN hour BETWEEN 18 AND 23 THEN 1 ELSE 0 END) AS evening_18_23,
    COUNT(*)                                                AS total
FROM complaints
WHERE crime_theme IS NOT NULL AND hour IS NOT NULL
GROUP BY crime_theme
ORDER BY total DESC;


-- ----------------------------------------------------------------------------
-- Q9. Precincts where felony rate exceeds the citywide average
-- ----------------------------------------------------------------------------
-- Business question: Which precincts have a severity profile (not just
-- volume) that stands out compared to the city as a whole?
-- Concepts: comparing a grouped result to a scalar subquery,
-- useful pattern for "above/below average" analysis
-- ----------------------------------------------------------------------------
WITH precinct_felony AS (
    SELECT
        addr_pct_cd                                              AS precinct,
        boro_nm                                                  AS borough,
        COUNT(*)                                                 AS total,
        100.0 * SUM(CASE WHEN law_cat_cd='FELONY' THEN 1 ELSE 0 END) / COUNT(*) AS felony_rate
    FROM complaints
    WHERE addr_pct_cd IS NOT NULL
    GROUP BY addr_pct_cd, boro_nm
    HAVING COUNT(*) >= 100
),
citywide AS (
    SELECT
        100.0 * SUM(CASE WHEN law_cat_cd='FELONY' THEN 1 ELSE 0 END) / COUNT(*) AS avg_felony_rate
    FROM complaints
)
SELECT
    precinct,
    borough,
    total,
    ROUND(felony_rate, 2)                                        AS felony_rate,
    ROUND((SELECT avg_felony_rate FROM citywide), 2)             AS citywide_avg,
    ROUND(felony_rate - (SELECT avg_felony_rate FROM citywide), 2) AS pct_above_avg
FROM precinct_felony
WHERE felony_rate > (SELECT avg_felony_rate FROM citywide)
ORDER BY felony_rate DESC
LIMIT 20;


-- ----------------------------------------------------------------------------
-- Q10. Crime theme prevalence per precinct, ranked within precinct
-- ----------------------------------------------------------------------------
-- Business question: For each high-volume precinct, what are its signature
-- crime themes? (Useful for precinct-level intervention planning.)
-- Concepts: RANK() window function, filtering window output via CTE wrapping,
-- multi-level aggregation
-- ----------------------------------------------------------------------------
WITH precinct_theme_counts AS (
    SELECT
        addr_pct_cd                                              AS precinct,
        boro_nm                                                  AS borough,
        crime_theme,
        COUNT(*)                                                 AS theme_complaints,
        SUM(COUNT(*)) OVER (PARTITION BY addr_pct_cd)            AS precinct_total
    FROM complaints
    WHERE addr_pct_cd IS NOT NULL AND crime_theme IS NOT NULL
    GROUP BY addr_pct_cd, boro_nm, crime_theme
),
ranked_themes AS (
    SELECT
        *,
        RANK() OVER (PARTITION BY precinct ORDER BY theme_complaints DESC) AS theme_rank,
        ROUND(100.0 * theme_complaints / precinct_total, 1)      AS pct_of_precinct
    FROM precinct_theme_counts
    WHERE precinct_total >= 10000  -- only look at the highest-volume precincts
)
SELECT
    precinct,
    borough,
    crime_theme,
    theme_complaints,
    pct_of_precinct,
    theme_rank
FROM ranked_themes
WHERE theme_rank <= 2
ORDER BY precinct, theme_rank;
