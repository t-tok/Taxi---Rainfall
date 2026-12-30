WITH snapshots_per_interval AS
( --store the num of snapshots per interval bc count snapshots per area wld leave out snapshots w 0 taxi
    SELECT
        time_bucket(INTERVAL 15 MINUTE, observed_timestamp) AS interval_start,
        COUNT(DISTINCT observed_timestamp) AS num_snapshots
    FROM read_parquet('data/gold/int_areas_taxis_snapshots/**/*.parquet', hive_partitioning = true)
    GROUP BY interval_start
),
avg_taxi_per_area_per_interval AS (
    SELECT
        t1.area_code,
        time_bucket(INTERVAL 15 MINUTE, t1.observed_timestamp) AS interval_start,
        CAST(CAST(SUM(t1.taxi_count) AS DOUBLE) / t2.num_snapshots AS DECIMAL(10,2)) AS avg_taxi_count, --use real num of snapshots to divide
        t2.num_snapshots
    FROM
        read_parquet('data/gold/int_areas_taxis_snapshots/**/*.parquet', hive_partitioning = true) t1,
        snapshots_per_interval t2
    WHERE time_bucket(INTERVAL 15 MINUTE, t1.observed_timestamp) = t2.interval_start
    GROUP BY time_bucket(INTERVAL 15 MINUTE, t1.observed_timestamp), t1.area_code, num_snapshots
),
all_areas_snapshots AS ( --to add back the rows with no taxis in certain area at certain interval
    SELECT
        a.area_code,
        t.interval_start,
        t.num_snapshots
    FROM
        read_parquet('data/gold/dim_planning_areas.parquet') a,
        snapshots_per_interval t
)

SELECT
    t1.area_code,
    t1.interval_start,
    COALESCE(t2.avg_taxi_count, 0) AS avg_taxi_count,
    t1.num_snapshots
FROM all_areas_snapshots t1
LEFT JOIN avg_taxi_per_area_per_interval t2
    ON t1.area_code = t2.area_code
        AND t1.interval_start = t2.interval_start