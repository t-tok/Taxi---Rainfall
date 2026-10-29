import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from requests.exceptions import RequestException

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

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

# def fetch_rainfall_snapshot(timestamp: str = None) -> dict:
#     url = "https://api-open.data.gov.sg/v2/real-time/api/rainfall"
#     params = {}
#     if timestamp:
#         params["date"] = timestamp
#     try:
#         response = requests.get(
#             url,
#             timeout = 10,
#             # headers={
#             # "x-api-key": ""
#             # },
#             params=params
#         )
#         response.raise_for_status()
#         data = response.json() # converts to dict
#         return data
#     except RequestException as req_err:
#         print(f"Failed: {req_err}")
#         raise