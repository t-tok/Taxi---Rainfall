import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from requests.exceptions import RequestException
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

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

def fetch(endpoint: str, session: requests.Session, date: str | None = None) -> dict:
    params = {"date": date} if date else {}
    response = session.get(endpoint, params=params, timeout=10)
    response.raise_for_status()
    logger.info("fetched %s (%s bytes)", endpoint, len(response.content))
    return response.json()

# write to disk
def save_raw(payload: dict, dataset: str, root: Path = Path("data/raw")) -> Path:
    # data recording
    fetched_at = datetime.now(timezone.utc)
    out_dir = root / dataset / f"date={fetched_at:%Y-%m-%d}" / f"hour={fetched_at:%H}" # store data w partitioning
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{fetched_at:%Y%m%dT%H%M%S}.json"

    # prepare envelope
    envelope = {
        "fetched_at": fetched_at.isoformat(),
        "dataset": dataset,
        "payload": payload,
    }

    # save
    out_path.write_text(json.dumps(envelope))
    return out_path