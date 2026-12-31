WITH s AS (
   SELECT unnest(payload.data.stations) AS station,
        slot
    FROM read_json('../data/raw/rainfall_backfill/**/*.json.gz',
                    columns={'slot': 'TIMESTAMPTZ',
                            'payload': 'STRUCT(code BIGINT, "data" STRUCT(stations STRUCT(id VARCHAR, deviceId VARCHAR, "name" VARCHAR, "location" STRUCT(latitude DOUBLE, longitude DOUBLE))[], readings STRUCT("timestamp" TIMESTAMP WITH TIME ZONE, "data" STRUCT(stationId VARCHAR, "value" DOUBLE)[])[], readingType VARCHAR, readingUnit VARCHAR), errorMsg VARCHAR)'})
    WHERE payload.code = 0
)

SELECT DISTINCT
    MIN(slot) AS valid_from,
    MAX(slot) + INTERVAL 1 DAY AS valid_to,
    CAST(station.id AS VARCHAR) AS station_id,
    ARG_MAX(CAST(NULLIF(station.name, station.id) AS VARCHAR), slot) AS name,
    CAST(station.location.latitude AS DECIMAL(10,5)) AS latitude,
    CAST(station.location.longitude AS DECIMAL(10,5)) AS longitude
FROM s
GROUP BY station_id, latitude, longitude