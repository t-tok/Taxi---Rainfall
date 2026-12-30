SELECT
    observed_date,
    a.area_code,
    t.observed_timestamp,
    COUNT(*) AS taxi_count
FROM read_parquet('data/gold/dim_planning_areas.parquet') a
INNER JOIN read_parquet('data/silver/taxi_positions/**/*.parquet', hive_partitioning = true) t
    ON ST_Contains(a.geom, ST_Point(t.longitude, t.latitude)) -- areas w no taxi in an interval do not get a row
GROUP BY a.area_code, t.observed_timestamp, observed_date