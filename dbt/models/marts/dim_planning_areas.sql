SELECT
    CAST(PLN_AREA_C AS VARCHAR) AS area_code,
    CAST(PLN_AREA_N AS VARCHAR) AS area_name,
    CAST(REGION_N AS VARCHAR) AS region,
    CAST("SHAPE.AREA" / 1000000 AS DECIMAL(6, 3)) AS size_km2,
    geom,
    CASE WHEN ST_Contains(geom, ST_Centroid(geom))
     THEN ST_Centroid(geom)
     ELSE ST_PointOnSurface(geom)
    END AS centre_pt
FROM ST_Read('../data/reference/planning_areas.geojson')