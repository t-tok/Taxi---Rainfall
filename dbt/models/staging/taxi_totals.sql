WITH taxis AS (
    SELECT unnest(payload.features) AS feature
    FROM read_json('../data/raw/taxi/**/*.json.gz',
                    columns={'payload': 'STRUCT("type" VARCHAR, crs STRUCT("type" VARCHAR, properties STRUCT(href VARCHAR, "type" VARCHAR)), features STRUCT("type" VARCHAR, geometry STRUCT("type" VARCHAR, coordinates DOUBLE[][]), properties STRUCT("timestamp" TIMESTAMP WITH TIME ZONE, taxi_count BIGINT, api_info STRUCT(status VARCHAR)))[])'})
)
SELECT DISTINCT 
    CAST(feature.properties.timestamp AS TIMESTAMPTZ) AS observed_timestamp,
    CAST(observed_timestamp AT TIME ZONE 'Asia/Singapore' AS DATE) AS observed_date,
    CAST(feature.properties.taxi_count AS BIGINT) AS taxi_count
FROM taxis
WHERE feature.properties.api_info.status = 'healthy'