# SG Taxi and Rainfall Data Pipeline (2026)  
End-to-end data pipeline to investigate the relationship between rainfall and available taxis in Singapore in 2026.  

## Data sources  
**Taxi availability (LTA)**  
* https://data.gov.sg/datasets/d_e25662f1a062dd046453926aa284ba64/view
* Under the Open Data Licence
* Updated every 30 seconds  

**Rainfall across Singapore (NEA)**  
* https://data.gov.sg/datasets/d_6580738cdd7db79374ed3152159fbd69/view  
* Under the Open Data Licence
* Updated every 5 min  
* Data from Dec 2016 to present  

## Architecture
```mermaid
flowchart LR
    subgraph Sources["data.gov.sg APIs"]
        T["Taxi availability (~30 s)"]
        R["Rainfall (5 min)"]
    end

    subgraph Ingestion["Ingestion (Python)"]
        C["fetch_data.py: live, every 5 min"]
        BR["backfill_rainfall.py: one call chain per day"]
        BT["backfill_taxi.py: one call per 5-min slot"]
    end

    subgraph Bronze["Bronze: data/raw (gzipped JSON)"]
        B1["rainfall/"]
        B2["rainfall_backfill/"]
        B3["taxi/"]
    end

    subgraph Silver["Silver: data/silver (Parquet via DuckDB)"]
        S1["rainfall_stations"]
        S2["rainfall_readings (partitioned by SG date)"]
        S3["taxi_totals (partitioned by SG date)"]
        S4["taxi_positions (partitioned by SG date)"]
    end

    G["Gold (planned)"]

    T --> C
    T --> BT
    R --> C
    R --> BR
    C --> B1
    C --> B3
    BR --> B2
    BT --> B3
    B2 --> S1
    B2 --> S2
    B3 --> S3
    B3 --> S4
    S1 -.-> G
    S2 -.-> G
    S3 -.-> G
    S4 -.-> G
```

## Data model  
### Bronze  
- Raw API data. Files are unchanged once written and new data only adds new files.
- Gzip compression is used to save disk space.
- Envelopes are written to a temporary path that is only renamed to the actual path when the file is fully written to ensure no half-written files.

**Folder tree**
```
data/raw/
├── rainfall/
│   └── date=2026-10-29/
│       └── hour=13/
│           └── 20261029T131423.json.gz
├── rainfall_backfill/
│   └── date=2026-12-04/
│       └── hour=00/
│           └── 20261204T000000.json.gz
└── taxi/
    └── date=2026-10-29/
        └── hour=13/
            └── 20261029T131423.json.gz
```  

| Folder | Written by | One file = | Partitioned by | Timezone |
|---|---|---|---|---|
| `rainfall` | `fetch_data.py` | Single API response | Date and hour | UTC |
| `rainfall_backfill` | `backfill_rainfall.py` | All 288 5-min interval readings of a single day, merged from API's paginated responses | Date and hour | SGT |
| `taxi` | `fetch_data.py`, `backfill_taxi.py` | Single API response | Date and hour | UTC |  

**Envelope**  

| Field | Description |
|---|---|
| `fetched_at` | Time that API response was received. |
| `slot` | `fetched_at` if collected live, start time of the interval that the file covers if backfilled. |
| `dataset` | Folder name. |
| `payload` | API response (except `rainfall_backfill`: first page of API response for the day with its readings merged across all pages for that day). |

### Silver   
**1. `rainfall_stations`**  
One row per weather station per period of its operation in a certain location.

| Column | Type | Description |
|---|---|---|
| `station_id` | VARCHAR | Identifier from API (e.g. `S77`) |
| `name` | VARCHAR | Most recent station name at the corresponding coordinates. NULL if API-reported name is equal to station id. |
| `latitude` | DECIMAL(10,5) | Station latitude. |
| `longitude` | DECIMAL(10,5) | Station longitude. |  
| `valid_from` | TIMESTAMPTZ | 00:00SGT on day that station is first recorded at the corresponding coordinates. |
| `valid_to` | TIMESTAMPTZ | 00:00SGT after the station is last recorded at the corresponding coordinates. |

**Primary key:** (`station_id`,`valid_from`)  

Notes:
- Dropped deviceid (from the API) as all stations' stationid == deviceid

**2. `rainfall_readings`**  
One row per station per 5-min interval.  
Partitioned by observed_date (SGT), stored as data/silver/rainfall_readings/observed_date=YYYY-MM-DD/

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | Timestamp of 5-min interval that reading is recorded, given by API. |
| `station_id` | VARCHAR | **Foreign key** references `rainfall_stations.station_id`. |
| `rainfall_mm` | DECIMAL(10,2) | Rainfall recorded in 5-min interval, in mm. |

**Primary key:** (`observed_timestamp`,`station_id`)  

**3. `taxi_totals`**  
One row per snapshot.  
Partitioned by observed_date (SGT), stored as data/silver/taxi_totals/observed_date=YYYY-MM-DD/

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | **Primary key.** Snapshot time, given by API. |
| `taxi_count` | BIGINT | Number of available taxis in snapshot, given by API. |

**4. `taxi_positions`**  
One row per available taxi per snapshot.  
Partitioned by observed_date (SGT), stored as data/silver/taxi_positions/observed_date=YYYY-MM-DD/

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | **Foreign key** references `taxi_totals.observed_timestamp`. |
| `longitude` | DECIMAL(10,5) | Taxi longitude, rounded to 5 d.p.. |
| `latitude` | DECIMAL(10,5) | Taxi latitude, rounded to 5 d.p.. |

Notes:  
- No explicit primary key because considering GPS error, multiple taxis may share the same coordinates at the same timestamp
- Deduplication is done by snapshot using timestamp before unnesting coordinates so duplicate rows refer to different taxis

## Data quality
### Rainfall stations
- **Stations increase:** The number of stations increased from 59 at the start of the year to 96 by the end of the year. 4 stations (S130, S210, S107, S226) stopped being reported by the end of the year.
- **Change in coordinates:** 42 stations reported 2 different coordinates over the year. Most changes were small (under 30 m, likely coordinate corrections) while some were relocations of several hundred metres (e.g. S06 moved about 600 m and was not listed from 7–14 May 2026). 41 stations changed location on the same day, 15 May 2026, suggesting a mass update.
- **Names:** some stations initially reported their station_id as their name (e.g. `S908`) before a real name appeared (e.g. `Fernvale Lane`), and some were renamed at the same location (e.g. S06: "Paya Lebar Airport" to "Paya Lebar Meteorological Station").
- **Handling:** each station's locations are stored as separate versions with validity dates in `rainfall_stations`. Names are the most recent real name for each location while placeholder station_id names are stored as NULL.
- **Planning areas without station**: 12 of 55 planning areas (21.8%) do not have a station. Many of these areas (e.g. Outram, Singapore River) are smaller areas located in the CBD. 9 of the 12 have a rainfall station within 2km of its centre point. Only Changi Bay, Pioneer, and Simpang do not.
- **Stations without planning area**: Only S107 (East Coast Park) is not situated in any planning area.

### Rainfall readings
- **Type inference bug:** DuckDB inferred rainfall values as integers because the files it sampled contained only whole numbers. This truncated values such as 2.6 mm (station S230). Fixed by reading with an explicit schema.
- **Duplicates:** overlapping live fetches produced 6.7% duplicate readings, always with identical values. Deduplicated on (`observed_timestamp`, `station_id`).
- **Timestamp:** the API does not state whether a reading's timestamp marks the start or end of its 5-minute interval. Readings first became available about 5.6 minutes after their timestamp, so the reported timestamp is assumed to be start of interval.
- **Delays:** live collection observed delays of up to about 2.8 hours before new readings appeared.
- **Incompleteness:** 99.92% of 5-minute intervals to current day is present. All days from 1 Jan to current day have readings. 9 days have fewer than 288 readings (expected num in a day), with 82 missing intervals in total. 30 Oct was the worst day with 22 missing.
- **Readings without associated station version:** 840 readings (about 0.01%) from 6 stations
  (S06, S33, S107, S130, S210, S226) do not belong to any valid period of their station.
  All the 'lost' readings are on a station version's final day. The daily station list likely reflects the end of each day, resulting in these 'lost' readings.

### Taxi availability
- **Coverage:** 99.42% of 5-min slots covered. Live collection covered 3.6% while backfill recovered 97,687 snapshots.
- **Missing slots:** 593 5-min slots had no snapshot published within the slot due to API outages or delays (e.g. 11 Jan 2026, 02:05–02:50 SGT, when the API returned the same snapshot for 10 consecutive slots). These are left as missing data.
- **Consistency:** in every snapshot, the number of positions equals the API's reported `taxi_count`.

## Design decisions
- **Taxi backfill request time:** the taxi API returns the latest snapshot at or before the requested time, and updates about every 30 seconds. To receive a snapshot within the slot, each slot is requested at its midpoint (start + 2.5 min) and saved under the slot's start time.
- **Explicit schemas:** all raw data is read with a declared schema rather than inferred types (see type inference bug above in rainfall readings).
- **Deduplication:** rainfall on (`observed_timestamp`, `station_id`) and taxi by snapshot timestamp *before* unnesting coordinates, since taxis are anonymous and positions have no natural key.
- **Versioned stations:** one row per station per location, with half-open validity ranges (`valid_from` inclusive, `valid_to` exclusive), accurate to the day. This mitigates the issue of station location changes or stations going offline.
- **No inferred station locations:** a reading is linked to a station version only if its
  timestamp falls within a period when the station was listed at that location
  (`valid_from <= observed_timestamp < valid_to`). Readings outside every listed period (see Data Quality) are kept in silver but have no inferrable location, so they are excluded from area-level results in gold.
- **Resumable backfills:** each file is written atomically and named predictably so reruns skip data that was already fetched. Rainfall is fetched one day per file (following pagination) while taxi one request per 5-minute slot, both at about 1 request per second to avoid rate limits. Because rainfall backfill is fetched day by day and live collection was done every 5-min, to avoid skipping over live-collection days that only have partial-day data, the backfill only skips backfilled days
- **Silver partitioning:** large tables (all except rainfall_stations) are partitioned by Singapore date to speed up date-filtered queries. Builds are full refreshes (about 5.5 minutes).
- **Nearest station for areas with no weather station**: Since many of the planning areas with no weather station were small but hectic areas downtown, to include them in analysis the nearest weather stations (under 2km -- if nearest station is >2km away, the area is excluded from analysis) are used to approximate rainfall in the area. To account for stations dropping in and out over the year, the table int_areas_stations links each planning area to all stations in it and all stations within 2km of its centre, with 'station_in_area' column flagging if the station is inside the area or nearby, and ranking of nearby stations outside the area by distance.

## Project structure

```
.
├── src/
│   ├── extract/                  # Ingestion (API -> Bronze)
│   │   ├── client.py             # Shared HTTP session, fetch, save_raw, path builder, date range
│   │   ├── fetch_data.py            # Live collection of rainfall and taxi (every 5 min)
│   │   ├── backfill_rainfall.py  # Historical rainfall, one file per SGT day (paginated)
│   │   └── backfill_taxi.py      # Historical taxi, one request per missing 5-min slot
│   └── transform/                # Bronze -> silver
│       ├── build_silver_tables.py  # Runs each .sql file through DuckDB and writes Parquet
│       └── sql/                  # One SELECT per silver table
│           ├── rainfall_readings.sql
│           ├── rainfall_stations.sql
│           ├── taxi_positions.sql
│           └── taxi_totals.sql
├── data/                         # Not committed (inside .gitignore)
│   ├── raw/                      # Bronze: gzipped JSON, date/hour partitions
│   └── silver/                   # Silver: Parquet, partitioned by SGT date
├── run_collector.bat             # Windows launcher for the scheduled live collector
├── run_hidden.vbs                # Runs the launcher without a console window
├── .env.example                  # Environment variables to set (API key)
├── requirements.txt
└── README.md
```

## To be done
- [x] Live collection of rainfall and taxi data (every 5 min)
- [x] Bronze layer (raw gzipped JSON, date/hour partitioned, atomic writes)
- [x] Historical backfill for 2026, resumable and rate-limited
- [x] Silver layer (appropriately typed + deduplicated Parquet tables, partitioned by SGT date)
- [x] Add validity ranges for rainfall stations based on coordinate location
- [ ] Gold layer (rainfall and taxi availability per planning area and time interval)
- [ ] Analysis (taxi availability on rainy vs dry intervals)
- [ ] dbt models and data tests
- [ ] Airflow orchestration (daily pipeline)
- [ ] Dashboard

## Limitations  
- Taxi API likely only covers licensed taxis, but private hire cars are widely used in SG  
- Missing data