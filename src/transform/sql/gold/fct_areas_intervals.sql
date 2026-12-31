WITH time_attributes AS (
    SELECT
        interval_start,
        CAST(interval_start AT TIME ZONE 'Asia/Singapore' AS DATE) AS interval_date,
        hour(interval_start AT TIME ZONE 'Asia/Singapore') AS hour_of_day,
        isodow(interval_start AT TIME ZONE 'Asia/Singapore') AS day_of_week,
        isodow(interval_start AT TIME ZONE 'Asia/Singapore') IN (6, 7) AS is_weekend
    FROM generate_series(
        TIMESTAMPTZ '2026-01-01 00:00:00+08:00',
        TIMESTAMPTZ '2026-12-31 23:45:00+08:00',
        INTERVAL 15 MINUTE
    ) AS t(interval_start)
),
all_areas_intervals AS (
    SELECT
        area_code,
        interval_start,
        interval_date,
        hour_of_day,
        day_of_week,
        is_weekend
    FROM read_parquet('data/gold/dim_planning_areas.parquet'), time_attributes
)

SELECT
    a.area_code,
    a.interval_start,
    a.interval_date,
    a.hour_of_day,
    a.day_of_week,
    a.is_weekend,
    r.rainfall_mm,
    COALESCE(r.num_stations, 0) AS num_stations_reported,
    CASE
        WHEN NOT EXISTS (
            SELECT 1
            FROM read_parquet('data/gold/int_areas_stations.parquet') s
            WHERE s.area_code = a.area_code
        ) THEN 'no_stn'
        ELSE COALESCE(r.rainfall_source, 'no_data')
    END AS rainfall_source,
    t.avg_taxi_count,
    COALESCE(t.num_snapshots, 0) AS num_taxi_snapshots
FROM all_areas_intervals a
LEFT JOIN read_parquet('data/gold/int_areas_rainfall_intervals.parquet') r
    ON a.area_code = r.area_code AND a.interval_start = r.interval_start
LEFT JOIN read_parquet('data/gold/int_areas_taxis_intervals.parquet') t
    ON a.area_code = t.area_code AND a.interval_start = t.interval_start