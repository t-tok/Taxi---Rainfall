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

## How to run

### 1. Set up the environment
Requires Python 3.12.

```powershell
git clone <repo-url>
cd <repo-folder>
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

### 2. Add your API key
Create a free account on [data.gov.sg](https://data.gov.sg) and generate an API key and add it in your .env file.

### 3. Add the reference data
Download the **URA Master Plan 2025 Planning Area Boundary (No Sea)** GeoJSON from data.gov.sg and save it as:

```
data/reference/planning_areas.geojson
```

### 4. Backfill historical data (bronze)
Set the date range (`START_DATE`, `END_DATE`) in `src/extract/client.py` and edit LIMIT in `src/extract/backfill_taxi.py` to adjust the number of missing historical taxi snapshots you want to recover in one go.

Run both backfills from the repo root.

```powershell
python -m src.extract.backfill_rainfall >> backfill_rainfall.log 2>&1
python -m src.extract.backfill_taxi >> backfill_taxi.log 2>&1
```

### 5. Build silver and gold (dbt)
Create `profiles.yml` in the `dbt/` folder:

```yaml
taxi_rainfall:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: dev.duckdb
      threads: 2
      extensions:
        - spatial
```

Then install dbt's packages and build everything (models and tests):

```powershell
cd dbt
dbt deps
dbt build
```

Results are tables in `dbt/dev.duckdb`.
```

## Architecture
```mermaid
flowchart LR
    subgraph Sources["Sources"]
        T["Taxi availability API (~30 s)"]
        R["Rainfall API (5 min)"]
        U["URA planning area boundaries (GeoJSON)"]
    end

    subgraph Ingestion["Ingestion (Python)"]
        C["fetch_data.py: live, every 5 min (retired)"]
        BR["backfill_rainfall.py: one file per SGT day"]
        BT["backfill_taxi.py: one call per 5-min slot"]
    end

    subgraph Bronze["Bronze: data/ (files)"]
        B1["raw/rainfall/"]
        B2["raw/rainfall_backfill/"]
        B3["raw/taxi/"]
        B4["reference/planning_areas.geojson"]
    end

    subgraph DuckDB["dbt + DuckDB (dev.duckdb)"]
        subgraph Silver["Silver: staging models"]
            S1["rainfall_stations"]
            S2["rainfall_readings"]
            S3["taxi_totals"]
            S4["taxi_positions"]
        end

        subgraph Gold["Gold: intermediate + marts models"]
            G1["dim_planning_areas"]
            G2["int_areas_stations"]
            G3["int_areas_rainfall_intervals"]
            G4["int_areas_taxis_snapshots"]
            G5["int_areas_taxis_intervals"]
            G6["fct_areas_intervals"]
        end
    end

    T -.-> C
    R -.-> C
    C -.-> B1
    C -.-> B3
    R --> BR
    T --> BT
    BR --> B2
    BT --> B3
    U --> B4

    B2 --> S1
    B2 --> S2
    B3 --> S3
    B3 --> S4
    B4 --> G1

    S1 --> G2
    G1 --> G2
    S2 --> G3
    G2 --> G3
    S4 --> G4
    G1 --> G4
    G4 --> G5
    G1 --> G6
    G2 --> G6
    G3 --> G6
    G5 --> G6
```

- dotted arrows: live collector no longer in use. 
- taxi_totals not read by any gold table but is used for tests.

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
Built by dbt as a table in DuckDB. `observed_date` (SGT) is kept as a column for filtering by date.

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | Timestamp of 5-min interval that reading is recorded, given by API. |
| `station_id` | VARCHAR | **Foreign key** references `rainfall_stations.station_id`. |
| `rainfall_mm` | DECIMAL(10,2) | Rainfall recorded in 5-min interval, in mm. |
| `observed_date` | DATE | Date of `observed_timestamp` in SGT. |

**Primary key:** (`observed_timestamp`,`station_id`)  

**3. `taxi_totals`**  
One row per snapshot.  
Built by dbt as a table in DuckDB. `observed_date` (SGT) is kept as a column for filtering by date.

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | **Primary key.** Snapshot time, given by API. |
| `taxi_count` | BIGINT | Number of available taxis in snapshot, given by API. |
| `observed_date` | DATE | Date of `observed_timestamp` in SGT. |

**4. `taxi_positions`**  
One row per available taxi per snapshot.  
Built by dbt as a table in DuckDB. `observed_date` (SGT) is kept as a column for filtering by date.

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | **Foreign key** references `taxi_totals.observed_timestamp`. |
| `longitude` | DECIMAL(10,5) | Taxi longitude, rounded to 5 d.p.. |
| `latitude` | DECIMAL(10,5) | Taxi latitude, rounded to 5 d.p.. |
| `observed_date` | DATE | Date of `observed_timestamp` in SGT. |

Notes:  
- No explicit primary key because considering GPS error, multiple taxis may share the same coordinates at the same timestamp
- Deduplication is done by snapshot using timestamp before unnesting coordinates so duplicate rows refer to different taxis

### Gold
**1. `dim_planning_areas`**  
One row per planning area, taken from URA Master Plan 2025 Planning Area Boundary (No Sea).

| Column | Type | Description |
|---|---|---|
| `area_code` | VARCHAR | Area code provided by URA. Primary key. |
| `area_name` | VARCHAR | Name of the area. |
| `region` | VARCHAR | Region area is situated in, classified by URA. |
| `size_km2` | DECIMAL(6,3) | Size of the planning area in km^2. |
| `geom` | GEOMETRY | Outline of the planning area. |
| `centre_pt` | GEOMETRY | The geometric centre if it is in the planning area (ST_Centroid). Else, a point within the area (ST_PointOnSurface). |

**Primary key:** (`area_code`)  

**2. `int_areas_stations`**  
One row per planning area per weather station version in the planning area or within 2km from its centre.

| Column | Type | Description |
|---|---|---|
| `area_code` | VARCHAR | References dim_planning_areas.area_code |
| `station_id` | VARCHAR | Weather station identifier from API (e.g. S77). |
| `valid_from` | TIMESTAMPTZ | 00:00SGT on day that station is first recorded at the corresponding coordinates (inclusive). |
| `valid_to` | TIMESTAMPTZ | 00:00SGT on day after the station is last recorded at the corresponding coordinates (exclusive). |
| `distance_m` | DOUBLE | Distance of the station from centre of planning area in metres. |
| `station_in_area` | BOOLEAN | True if station is in planning area, False if station is outside planning area. |
| `distance_rank` | BIGINT | Rank of station version by distance to centre of planning area (1 = nearest), ranked separately for stations in the area and stations within 2km of area's centre. Used to choose nearest reporting station when no eligible stations in area. Ranks of stations in area are not used. |

**Primary key:** (`area_code`,`station_id`,`valid_from`)  

**3. `int_areas_rainfall_intervals`**  
One row per area per 15-minute interval.

| Column | Type | Description |
|---|---|---|
| `area_code` | VARCHAR | References dim_planning_areas.area_code. |
| `interval_start` | TIMESTAMPTZ | Start of the 15-minute interval (timestamp with time zone). |
| `num_stations` | BIGINT | Number of stations used to calculate average rainfall in planning area for the interval. 0 if nearest station was used. |
| `rainfall_mm` | DECIMAL(10,2) | Total rainfall value in mm over the 15-minute interval. For 'stn_in_area' rows, the average of each in-area station's 15-minute total. For 'nearest_stn', the 15-minute total of the nearest station within 2 km. Only stations with all three 5-minute readings in the interval are used. |
| `rainfall_source` | VARCHAR | The source of rainfall data. 'stn_in_area' if rainfall value is averaged from readings of station(s) in planning area. 'nearest_stn' if rainfall value is taken from reading of nearest station to centre of planning area. |

**Primary key:** (`area_code`,`interval_start`)  

**4. `int_areas_taxis_snapshots`**  
One row per area per taxi snapshot. Areas with no taxis for that snapshot are excluded.

| Column | Type | Description |
|---|---|---|
| `area_code` | VARCHAR | References dim_planning_areas.area_code. |
| `observed_timestamp` | TIMESTAMPTZ | References taxi_totals.observed_timestamp. |
| `taxi_count` | BIGINT | Number of taxis in the area at the observed timestamp. |

**Primary key:** (`area_code`,`observed_timestamp`)  

**5. `int_areas_taxis_intervals`**  
One row per area per 15-minute interval. Excludes intervals with no API snapshot.

| Column | Type | Description |
|---|---|---|
| `area_code` | VARCHAR | References dim_planning_areas.area_code. |
| `interval_start` | TIMESTAMPTZ | Start of the 15-minute interval (timestamp with time zone). |
| `avg_taxi_count` | DECIMAL(10,2) | Average number of taxis in an area over snapshots taken within the 15-minute interval. |
| `num_snapshots` | BIGINT | Number of snapshots used to calculate average number of taxis in planning area for the interval. |

**Primary key:** (`area_code`,`interval_start`)  

**6. `fct_areas_intervals`**  
One row per area per 15-minute interval.

| Column | Type | Description |
|---|---|---|
| `area_code` | VARCHAR | References dim_planning_areas.area_code. |
| `interval_start` | TIMESTAMPTZ | Start of the 15-minute interval (timestamp with time zone). |
| `interval_date` | DATE | Date of the start of the 15-minute interval in SGT. |
| `hour_of_day` | BIGINT | Hour of day of the start of the 15-minute interval in SGT. |
| `day_of_week` | BIGINT | Day of week of the start of the 15-minute interval in SGT. |
| `is_weekend` | BOOLEAN | True if day of week of the start of the 15-minute interval is Saturday/Sunday, false otherwise. |
| `rainfall_mm` | DECIMAL(10,2) | Total rainfall value in mm over the 15-minute interval. For 'stn_in_area' rows, the average of each in-area station's 15-minute total. For 'nearest_stn', the 15-minute total of the nearest station within 2 km. Only stations with all three 5-minute readings in the interval are used. NULL when no eligible station reported (see rainfall_source). |
| `num_stations_reported` | BIGINT | Number of stations used to calculate average rainfall in planning area for the interval. 0 if nearest station was used. |
| `rainfall_source` | VARCHAR | The source of rainfall data. 'no_stn' when rainfall data is missing because there are no eligible stations. 'no_data' when rainfall data is missing because no linked station (in area / nearest station within 2km) had a complete reading for this interval. 'stn_in_area' if rainfall value is averaged from readings of station(s) in planning area. 'nearest_stn' if rainfall value is taken from reading of nearest station to centre of planning area. |
| `avg_taxi_count` | DECIMAL(10,2) | Average number of taxis in planning area for that interval. NULL if no API snapshot existed for the interval. |
| `num_taxi_snapshots` | BIGINT | Number of 5-minute taxi snapshots used to calculate average number of taxis in planning area for the interval. |

**Primary key:** (`area_code`,`interval_start`)

## Data quality
### Rainfall stations
- **Stations change:** The number of stations increased from 59 at the start of the year to 91 by the end of the year. There were 96 stations in total. 5 stations (S130, S210, S107, S226, S33) stopped being reported by the end of the year. S33 in particular stopped being listed on 26 Dec but continued reporting partial-day readings until 31 Dec.
- **Change in coordinates:** 42 stations reported 2 different coordinates over the year. Most changes were small (under 30 m, likely coordinate corrections) while some were relocations of several hundred metres (e.g. S06 moved about 600 m and was not listed from 7–14 May 2026). 42 stations changed location on the same day, 15 May 2026, suggesting a mass update.
- **Names:** some stations initially reported their station_id as their name (e.g. `S908`) before a real name appeared (e.g. `Fernvale Lane`), and some were renamed at the same location (e.g. S06: "Paya Lebar Airport" to "Paya Lebar Meteorological Station").
- **Handling:** each station's locations are stored as separate versions with validity dates in `rainfall_stations`. Names are the most recent real name for each location while placeholder station_id names are stored as NULL.
- **Planning areas without station**: 12 of 55 planning areas (21.8%) do not have a station. Many of these areas (e.g. Outram, Singapore River) are smaller areas located in the CBD. 9 of the 12 have a rainfall station within 2km of its centre point. Only Changi Bay, Pioneer, and Simpang do not. These 3 areas contain 0.44% of available taxis.
- **Stations without planning area**: Only S107 (East Coast Park) is not situated in any planning area.

### Rainfall readings
- **Type inference bug:** DuckDB inferred rainfall values as integers because the files it sampled contained only whole numbers. This truncated values such as 2.6 mm (station S230). Fixed by reading with an explicit schema.
- **Duplicates:** overlapping live fetches produced 6.7% duplicate readings, always with identical values. Deduplicated on (`observed_timestamp`, `station_id`).
- **Timestamp:** the API does not state whether a reading's timestamp marks the start or end of its 5-minute interval. Readings first became available about 5.6 minutes after their timestamp, so the reported timestamp is assumed to be start of interval.
- **Delays:** live collection observed delays of up to about 2.8 hours before new readings appeared.
- **General incompleteness:** 99.92% of 5-minute intervals in 2026 are present. All 365 days have readings. 9 days have fewer than 288 readings (expected num in a day), with 82 missing intervals in total. 30 Oct was the worst day with 22 missing. 
- **Incompleteness of 15-minute intervals**: 6952 (0.26%) station-intervals have fewer than 3 of their 5-minute readings and are thus excluded when calculating 15-min interval rainfall totals. 
- **Readings without associated station version:** 1,166 readings (about 0.01%) from 6 stations
  (S06, S33, S107, S130, S210, S226) do not belong to any valid period of their station. 840 are on the day after a station version's last listed day. The daily station list likely reflects the end of each day, resulting in these 'lost' readings. 326 are from S33 on 28–31 Dec, after it was no longer listed but while it continued to report readings. Because these readings do not have a known location, they are excluded from area-level results in gold.

### Taxi availability
- **Coverage:** 99.38% (104470/105120) of 5-min slots covered. Live collection covered 3.6% before the backfill.
- **Missing slots:** 675 5-min slots had no snapshot published within the slot due to API outages or delays (e.g. 11 Jan 2026, 02:05–02:50 SGT, when the API returned the same snapshot for 10 consecutive slots). These are left as missing data.
- **Consistency:** in every snapshot, the number of positions equals the API's reported `taxi_count`.
- **Taxis outside planning areas**: Almost all taxis are found within a planning area. Medain of 0.001% and maximum of 0.30% of taxis per interval are outside all planning areas. 

### Gold layer
- **Rainfall coverage in fct_areas_intervals**: 72.1% of area-intervals use in-area stations, 18.7% the nearest station within 2 km, 5.5% have no station within 2 km, and 3.8% have no data.

## Design decisions
- **Taxi backfill request time:** the taxi API returns the latest snapshot at or before the requested time, and updates about every 30 seconds. To receive a snapshot within the slot, each slot is requested at its midpoint (start + 2.5 min) and saved under the slot's start time.
- **Explicit schemas:** all raw data is read with a declared schema rather than inferred types (see type inference bug above in rainfall readings).
- **Deduplication:** rainfall on (`observed_timestamp`, `station_id`) and taxi by snapshot timestamp *before* unnesting coordinates, since taxis are anonymous and positions have no natural key.
- **Versioned stations:** one row per station per location, with half-open validity ranges (`valid_from` inclusive, `valid_to` exclusive), accurate to the day. This mitigates the issue of station location changes or stations going offline.
- **No inferred station locations:** a reading is linked to a station version only if its
  timestamp falls within a period when the station was listed at that location
  (`valid_from <= observed_timestamp < valid_to`). Readings outside every listed period (see Data Quality) are kept in silver but have no inferrable location, so they are excluded from area-level results in gold.
- **Resumable backfills:** each file is written atomically and named predictably so reruns skip data that was already fetched. Rainfall is fetched one day per file (following pagination) while taxi one request per 5-minute slot, both at about 1 request per second to avoid rate limits. Because rainfall backfill is fetched day by day and live collection was done every 5-min, to avoid skipping over live-collection days that only have partial-day data, the backfill only skips backfilled days
- **dbt for transformations**: silver and gold are SQL models in dbt (staging -> intermediate -> marts), built as tables in DuckDB. dbt is used as dbt infers the build order from ref() and runs data tests (keys, relationships, accepted values & ranges, custom checks), improving dependency management and enabling data constraints to be enforced.
- **Nearest station for areas with no weather station**: Since many of the planning areas with no weather station were small but hectic areas downtown, to include them in analysis the nearest weather stations (under 2km -- if nearest station is >2km away, the area is excluded from analysis) are used to approximate rainfall in the area. To account for stations dropping in and out over the year, the table int_areas_stations links each planning area to all stations in it and all stations within 2km of its centre, with 'station_in_area' column flagging if the station is inside the area or nearby, and ranking of nearby stations outside the area by distance.
- **Using planning areas**: Planning areas were chosen over subzones because subzones are much smaller and for more stable taxi counts, a larger area is preferred. Moreover there are 330 subzones but only 96 weather stations so many subzones would be unaccounted for. The tradeoff however is that rainfall within an area may differ. 
- **Using 15-minute intervals**: Since the average duration of rain is 30-60min, 15-min intervals can capture different stages of rainfall intensity while not being overly granular. 
- **Rainfall sum over 15-min**: Because it is a sum, stations that had data for less than 3 5-min intervals within the 15-minute interval are excluded and treated as having no data for that 15-minute interval. 
- **Taxis per interval**: Counted per area per snapshot, then averaged over the snapshots taken, dividing by all snapshots including those where the area had no taxis, so empty areas count as 0. Intervals with 1–2 snapshots are kept because the average can still give an idea of the taxi count in that 15 minute interval.

## Project structure

```
.
├── src/
│   └── extract/                      # Ingestion (API -> Bronze)
│       ├── client.py                 # Shared HTTP session, fetch, save_raw, path builder, date range
│       ├── fetch_data.py             # Live collection of rainfall and taxi (every 5 min, no longer in use)
│       ├── backfill_rainfall.py      # Historical rainfall, one file per SGT day (paginated)
│       └── backfill_taxi.py          # Historical taxi, one request per missing 5-min slot
├── dbt/                              # Transformations (Bronze -> Silver -> Gold) with dbt + DuckDB
│   ├── dbt_project.yml               # Project config
│   ├── packages.yml                  # dbt_utils
│   ├── models/
│   │   ├── staging/                  # Silver
│   │   │   ├── rainfall_readings.sql
│   │   │   ├── rainfall_stations.sql
│   │   │   ├── taxi_positions.sql
│   │   │   ├── taxi_totals.sql
│   │   │   └── schema.yml            # Descriptions and tests
│   │   ├── intermediate/             # Gold intermediate tables
│   │   │   ├── int_areas_stations.sql
│   │   │   ├── int_areas_rainfall_intervals.sql
│   │   │   ├── int_areas_taxis_snapshots.sql
│   │   │   ├── int_areas_taxis_intervals.sql
│   │   │   └── schema.yml
│   │   └── marts/                    # Gold: analysis-level dimension and fact tables
│   │       ├── dim_planning_areas.sql
│   │       ├── fct_areas_intervals.sql
│   │       └── schema.yml
│   └── tests/                        # Custom SQL tests
│       └── assert_FK_on_int_areas_stations.sql
├── data/                             # Not committed
│   ├── raw/                          # Bronze: gzipped JSON, date/hour partitions
│   └── reference/                    # URA Master Plan 2025 planning area boundaries (GeoJSON)
├── run_collector.bat                 # Windows launcher for the scheduled live collector (no longer in use)
├── run_hidden.vbs                    # Runs the launcher without a console window (no longer in use)
├── .env.example                      # Environment variables to set (API key)
├── .gitignore
├── requirements.txt
└── README.md
```

## To be done
- [x] Live collection of rainfall and taxi data (every 5 min)
- [x] Bronze layer (raw gzipped JSON, date/hour partitioned, atomic writes)
- [x] Historical backfill for 2026, resumable and rate-limited
- [x] Silver layer (appropriately typed + deduplicated Parquet tables, partitioned by SGT date)
- [x] Add validity ranges for rainfall stations based on coordinate location
- [x] Gold layer (rainfall and taxi availability per planning area and time interval)
- [ ] Analysis (taxi availability on rainy vs dry intervals)
- [x] dbt models and data tests
- [ ] Airflow orchestration (daily pipeline)
- [ ] Dashboard

## Limitations  
- Taxi API likely only covers licensed taxis, but private hire cars are widely used in SG  
- Missing data