import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from requests.exceptions import RequestException
import json
import logging
import os
from datetime import datetime, timezone, date, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import gzip

logger = logging.getLogger(__name__)
# for backfill
START_DATE = date(2026, 1, 1)
END_DATE = datetime.now(ZoneInfo("Asia/Singapore")).date() - timedelta(days=1)

def build_session() -> requests.Session:
    session = requests.Session() # keep connection alive
    # set rules
    retry = Retry(
        total=5, # 5 retries max
        backoff_factor=1, # wait btwn retries
        status_forcelist=[429, 500, 502, 503, 504], # retry if rate-limited / server issue
        allowed_methods=["GET"], # only retry GET
    )
    # attach rules
    session.mount("https://", HTTPAdapter(max_retries=retry))
    # get api key
    api_key = os.getenv("DATA_GOV_SG_API_KEY")
    if api_key:
        session.headers["x-api-key"] = api_key
    return session

def fetch(endpoint: str, session: requests.Session, params: dict | None = None) -> dict:
    response = session.get(endpoint, params=params, timeout=10)
    response.raise_for_status()
    logger.info("fetched %s (%s bytes)", endpoint, len(response.content))
    return response.json()

# write to disk
def save_raw(payload: dict, dataset: str, root: Path = Path("data/raw"), slot: datetime | None = None) -> Path:
    # data recording
    fetched_at = datetime.now(timezone.utc)
    partition_time = slot or fetched_at
    out_path = build_out_path(dataset, partition_time)
    tmp_path = out_path.with_name(out_path.name + ".tmp")

    # prepare envelope
    envelope = {
        "fetched_at": fetched_at.isoformat(),
        "slot": partition_time.isoformat(),
        "dataset": dataset,
        "payload": payload,
    }

    # save (write to temp path first to guard against half written files)
    with gzip.open(tmp_path, "wt", encoding="utf-8") as f:
        json.dump(envelope, f)
    tmp_path.replace(out_path)
    return out_path

def build_out_path(dataset: str, partition_time: datetime, root: Path = Path("data/raw")) -> Path:
    out_dir = root / dataset / f"date={partition_time:%Y-%m-%d}" / f"hour={partition_time:%H}" # store data w partitioning
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{partition_time:%Y%m%dT%H%M%S}.json.gz"
    return out_path