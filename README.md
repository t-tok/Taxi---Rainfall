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

## Architecture
[To be inserted]  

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
| `rainfall` | `collect.py` | Single API response | Date and hour | UTC |
| `rainfall_backfill` | `backfill_rainfall.py` | All 288 5-min interval readings of a single day, merged from API's paginated responses | Date and hour | SGT |
| `taxi` | `collect.py` | Single API response | Date and hour | UTC |  

**Envelope**  

| Field | Description |
|---|---|
| `fetched_at` | Time that API response was received. |
| `slot` | `fetched_at` if collected live, start time of the interval that the file covers if backfilled. |
| `dataset` | Folder name. |
| `payload` | API response (except `rainfall_backfill`: first page of the day with its readings merged across all pages for that day). |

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

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | Timestamp of 5-min interval that reading is recorded, given by API. |
| `station_id` | VARCHAR | **Foreign key** references `rainfall_stations.station_id`. |
| `rainfall_mm` | DECIMAL(10,2) | Rainfall recorded in 5-min interval, in mm. |

**Primary key:** (`observed_timestamp`,`station_id`)  

**3. `taxi_totals`**  
One row per snapshot.

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | **Primary key.** Snapshot time, given by API. |
| `taxi_count` | BIGINT | Number of available taxis in snapshot, given by API. |

**4. `taxi_positions`**  
One row per available taxi per snapshot.

| Column | Type | Description |
|---|---|---|
| `observed_timestamp` | TIMESTAMPTZ | **Foreign key** references `taxi_totals.observed_timestamp`. |
| `longitude` | DECIMAL(10,5) | Taxi longitude, rounded to 5 d.p.. |
| `latitude` | DECIMAL(10,5) | Taxi latitude, rounded to 5 d.p.. |

Notes:  
- No explicit primary key because considering GPS error, multiple taxis may share the same coordinates at the same timestamp
- Deduplication is done by snapshot using timestamp before unnesting coordinates so duplicate rows refer to different taxis

## Data quality
- rainfall stations: the stations moved (some by a small margin, could be a location correction, some by a lot (relocated)). some stations didn't have a name and then had one added. number of stations increased through the year.
- 96 stations in total across the year, 42 of them have 2 locations
- same station id can be relocated and renamed
## Design decisions
- taxi updates every 30s, so to get the snapshot for a 5-min interval i requested the middle of the interval (start of interval + 2.5min)
- 
## Project structure  
## To be done
- Found that number of stations increased through the year. Will add first_seen last_seen columns to track when stations are active in gold layer
- Taxi backfill
- Partition silver
- Gold layer

## Limitations  
- Taxi API likely only covers licensed taxis, but private hire cars are widely used in SG  