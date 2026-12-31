WITH rdgs1 AS (
    SELECT unnest(payload.data.readings) AS reading
    FROM read_json('../data/raw/rainfall_backfill/**/*.json.gz',
                    columns={'slot': 'TIMESTAMPTZ',
                            'dataset': 'VARCHAR',
                            'payload': 'STRUCT(code BIGINT, "data" STRUCT(stations STRUCT(id VARCHAR, deviceId VARCHAR, "name" VARCHAR, "location" STRUCT(latitude DOUBLE, longitude DOUBLE))[], readings STRUCT("timestamp" TIMESTAMP WITH TIME ZONE, "data" STRUCT(stationId VARCHAR, "value" DOUBLE)[])[], readingType VARCHAR, readingUnit VARCHAR), errorMsg VARCHAR)'})
    WHERE payload.code = 0
), rdgs2 AS (
    SELECT reading.timestamp AS observed_timestamp, unnest(reading.data) AS data
    FROM rdgs1
)

SELECT DISTINCT
    CAST(observed_timestamp AS TIMESTAMPTZ) AS observed_timestamp,
    CAST(observed_timestamp AT TIME ZONE 'Asia/Singapore' AS DATE) AS observed_date,
    CAST(data.stationId AS VARCHAR) AS station_id,
    CAST(data.value AS DECIMAL(10,2)) AS rainfall_mm
    FROM rdgs2