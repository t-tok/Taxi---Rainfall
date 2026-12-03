WITH s AS (
   SELECT unnest(payload.data.stations) AS station
    FROM read_json('data/raw/rainfall/**/*.json.gz',
                    columns={'slot': 'TIMESTAMPTZ',
                            'dataset': 'VARCHAR',
                            'payload': 'STRUCT(code BIGINT, "data" STRUCT(stations STRUCT(id VARCHAR, deviceId VARCHAR, "name" VARCHAR, "location" STRUCT(latitude DOUBLE, longitude DOUBLE))[], readings STRUCT("timestamp" TIMESTAMP WITH TIME ZONE, "data" STRUCT(stationId VARCHAR, "value" DOUBLE)[])[], readingType VARCHAR, readingUnit VARCHAR), errorMsg VARCHAR)'})
    WHERE payload.code = 0)

SELECT DISTINCT
    CAST(station.id AS VARCHAR) AS station_id,
    CAST(station.name AS VARCHAR) AS name,
    CAST(station.location.latitude AS DECIMAL(10,5)) AS latitude,
    CAST(station.location.longitude AS DECIMAL(10,5)) AS longitude
FROM s