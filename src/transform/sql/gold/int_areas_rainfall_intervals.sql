WITH sum_rainfall_per_stn_per_interval AS (
    SELECT
        time_bucket(INTERVAL 15 MINUTE, observed_timestamp) AS interval_start,
        station_id,
        SUM(rainfall_mm) AS sum_rainfall_mm
    FROM read_parquet('data/silver/rainfall_readings/**/*.parquet', hive_partitioning=true)
    GROUP BY interval_start, station_id
    HAVING COUNT(*) = 3
),
sum_rainfall_per_stn_per_area_per_interval AS (
    SELECT
        a.area_code,
        a.station_id,
        a.station_in_area,
        a.distance_rank,
        r.interval_start,
        r.sum_rainfall_mm
    FROM read_parquet('data/gold/int_areas_stations.parquet') a
    INNER JOIN sum_rainfall_per_stn_per_interval r
        ON r.station_id = a.station_id
            AND r.interval_start >= a.valid_from
            AND r.interval_start < a.valid_to
)

SELECT
    interval_start,
    area_code,
    COUNT(station_id) FILTER (WHERE station_in_area) AS num_stations,
    CAST(COALESCE(
        AVG(sum_rainfall_mm) FILTER (WHERE station_in_area), 
        arg_min(sum_rainfall_mm, distance_rank) FILTER (WHERE NOT station_in_area)
    ) AS DECIMAL(10, 2)) AS rainfall_mm,
    CASE
        WHEN COUNT(*) FILTER (WHERE station_in_area) > 0 THEN 'stn_in_area'
        ELSE 'nearest_stn'
    END AS rainfall_source
FROM sum_rainfall_per_stn_per_area_per_interval t
GROUP BY area_code, interval_start