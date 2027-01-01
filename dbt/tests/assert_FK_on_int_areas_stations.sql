SELECT c.*
FROM {{ ref('int_areas_stations') }} c
WHERE NOT EXISTS (
    SELECT 1
    FROM {{ ref('rainfall_stations') }} p
    WHERE p.station_id = c.station_id
      AND p.valid_from = c.valid_from
)