import logging
from src.extract.client import build_session, fetch, save_raw, START_DATE, END_DATE, build_out_path
from datetime import timedelta, datetime
from dotenv import load_dotenv
import time
import requests

logger = logging.getLogger(__name__)

DATASET = 'rainfall_backfill' #where to store the data
URL = "https://api-open.data.gov.sg/v2/real-time/api/rainfall"
LIMIT = 20

# all dates of interest for backfilling
all_dates = []
curr_date = START_DATE
while curr_date <= END_DATE:
    all_dates.append(str(curr_date))
    curr_date += timedelta(days=1)

def main() -> None:
    session = build_session()
    for day in all_dates:
        slot = datetime.fromisoformat(day + "T00:00:00+08:00")
        check_path = build_out_path(DATASET, slot) # made a new fn build_out_path to sync w save_raw
        if check_path.exists(): # if this day has alr been backfilled, skip it
            logger.info("%s skipping %s", DATASET, day)
            continue
        try:
            first_payload = fetch(URL, session, params={"date": day})
            time.sleep(1) # avoid rate limit
            code = first_payload["code"]
            if code != 0:
                raise RuntimeError(f"Error code {code} returned")
            paginationToken = first_payload["data"].get("paginationToken")
            readings = first_payload["data"]["readings"]
            i = 0
            while paginationToken and i < LIMIT: # get the readings page by page
                payload = fetch(URL, session, params={"date": day, "paginationToken": paginationToken})
                if payload["code"] != 0:
                    raise RuntimeError(f"Error code {payload["code"]} returned")
                paginationToken = payload["data"].get("paginationToken")
                readings.extend(payload["data"]["readings"])
                i += 1
                time.sleep(1)
            if paginationToken:
                raise RuntimeError("Limit exceeded")
            first_payload["data"]["readings"] = readings # replace with merged readings
            first_payload["data"].pop("paginationToken", None)
            reading_count = len(readings)
            path = save_raw(first_payload, DATASET, slot=slot)
            logger.info("saved %s -> %s with %s readings", DATASET, path, reading_count)
            if reading_count != 288: # expected number of readings in a day
                logger.warning("%s %s file length %s different from expected", DATASET, day, reading_count)
        except (RuntimeError, requests.RequestException):
            logger.exception("failed to collect %s for %s", DATASET, day)

if __name__ == "__main__":
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format = "%(asctime)s %(levelname)s %(message)s")
    main()