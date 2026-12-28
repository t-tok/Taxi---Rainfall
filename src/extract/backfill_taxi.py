import logging
from src.extract.client import build_session, fetch, save_raw, START_DATE, END_DATE, build_out_path
from datetime import timezone, timedelta, datetime
from dotenv import load_dotenv
import time
import requests
import duckdb

logger = logging.getLogger(__name__)

DATASET = 'taxi' #where to store the data
URL = "https://api.data.gov.sg/v1/transport/taxi-availability"
LIMIT = 40000 # limit of missing slots in sql query below

def main() -> None:
    rows = duckdb.sql(f"""
        WITH all_slots AS (
        SELECT unnest(generate_series(
            TIMESTAMPTZ '{START_DATE} 00:00:00+08:00',
            TIMESTAMPTZ '{END_DATE} 23:55:00+08:00',
            INTERVAL 5 MINUTE -- all slots
        )) AS expected_slot
        ),
        existing_slots AS (
            SELECT time_bucket(INTERVAL 5 MINUTE, observed_timestamp) AS existing_slot
            FROM read_parquet('data/silver/taxi_totals/**/*.parquet', hive_partitioning=true) -- existing slots == collected observed ts
        )

        SELECT * FROM all_slots
        EXCEPT
        SELECT * FROM existing_slots
        ORDER BY expected_slot
        LIMIT {LIMIT}
        """).fetchall()

    slots = [row[0] for row in rows]
    session = build_session()
    for slot in slots:
        sgt_slot = slot.astimezone(timezone(timedelta(hours=8)))
        utc_slot = slot.astimezone(timezone.utc)
        check_path = build_out_path(DATASET, utc_slot) # made a new fn build_out_path to sync w save_raw
        if check_path.exists(): # if this slot has alr been backfilled, skip it
            logger.info("%s skipping %s", DATASET, sgt_slot)
            continue
        try:
            req_time = (sgt_slot + timedelta(minutes=2.5)).strftime("%Y-%m-%dT%H:%M:%S") # request in the middle of 5min interval
            payload = fetch(URL, session, params={"date_time": req_time})
            api_status = payload["features"][0]["properties"]["api_info"]["status"]
            returned_ts = datetime.fromisoformat(payload["features"][0]["properties"]["timestamp"])
            if api_status != "healthy":
                logger.warning("%s %s API status %s", DATASET, sgt_slot, api_status)
            if (returned_ts < sgt_slot) or (returned_ts >= sgt_slot + timedelta(minutes=5)):
                logger.warning("%s returned ts %s outside associated slot %s", DATASET, returned_ts, sgt_slot)
            path = save_raw(payload, DATASET, slot=utc_slot)
            logger.info("saved %s -> %s", DATASET, path)
        except (RuntimeError, requests.RequestException):
            logger.exception("failed to collect %s for %s", DATASET, sgt_slot)
        finally:
            time.sleep(1) # avoid rate limit

if __name__ == "__main__":
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format = "%(asctime)s %(levelname)s %(message)s")
    main()