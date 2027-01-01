SELECT
    observed_date,
    a.area_code,
    t.observed_timestamp,
    COUNT(*) AS taxi_count
FROM {{ ref('dim_planning_areas') }} a
INNER JOIN {{ ref('taxi_positions') }} t
    ON ST_Contains(a.geom, ST_Point(t.longitude, t.latitude)) -- areas w no taxi in an interval do not get a row
GROUP BY a.area_code, t.observed_timestamp, observed_date