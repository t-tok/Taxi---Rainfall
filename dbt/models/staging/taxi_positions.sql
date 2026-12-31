WITH ftrs AS (
    SELECT
        unnest(payload.features) AS feature
    FROM read_json('../data/raw/taxi/**/*.json.gz',
                    columns={'payload': 'STRUCT("type" VARCHAR, crs STRUCT("type" VARCHAR, properties STRUCT(href VARCHAR, "type" VARCHAR)), features STRUCT("type" VARCHAR, geometry STRUCT("type" VARCHAR, coordinates DOUBLE[][]), properties STRUCT("timestamp" TIMESTAMP WITH TIME ZONE, taxi_count BIGINT, api_info STRUCT(status VARCHAR)))[])'})
), dedup_ftrs AS (
    SELECT *
    FROM ftrs
    WHERE feature.properties.api_info.status = 'healthy'
    QUALIFY row_number() OVER (PARTITION BY feature.properties.timestamp ORDER BY feature.properties.timestamp) = 1 --dedup on TS before starting (in case of taxis having same coordinates). Don't dedup on the whole feature struct (inefficient)
), coords AS ( --unnest so coordinates are one row
    SELECT
        unnest(feature.geometry.coordinates) AS coord,
        feature.properties.timestamp AS observed_ts
    FROM dedup_ftrs
)
SELECT --no primary key
    CAST(observed_ts AS TIMESTAMPTZ) AS observed_timestamp,
    CAST(observed_timestamp AT TIME ZONE 'Asia/Singapore' AS DATE) AS observed_date,
    CAST(coord[1] AS DECIMAL(10, 5)) AS longitude,
    CAST(coord[2] AS DECIMAL(10,5)) AS latitude
FROM coords