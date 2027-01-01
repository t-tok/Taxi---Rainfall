SELECT
    a.area_code,
    s.station_id,
    s.valid_from,
    s.valid_to,
    CAST(ST_Distance(a.centre_pt, ST_Point(s.longitude, s.latitude)) * 111000 AS DECIMAL(15, 3)) AS distance_m,
    ST_Contains(a.geom, ST_Point(s.longitude, s.latitude)) AS station_in_area,
    ROW_NUMBER() OVER (PARTITION BY a.area_code, ST_Contains(a.geom, ST_Point(s.longitude, s.latitude)) ORDER BY (ST_Distance(a.centre_pt, ST_Point(s.longitude, s.latitude)) * 111000) ASC) AS distance_rank
FROM {{ ref('dim_planning_areas') }} a, {{ ref('rainfall_stations') }} s
WHERE
    (ST_Distance(a.centre_pt, ST_Point(s.longitude, s.latitude)) * 111000) < 2000
    OR ST_Contains(a.geom, ST_Point(s.longitude, s.latitude))