import requests
import json
from requests.exceptions import RequestException

def fetch_rainfall_snapshot(timestamp: str = None) -> dict:
    url = "https://api-open.data.gov.sg/v2/real-time/api/rainfall"
    params = {}
    if timestamp:
        params["date"] = timestamp
    try:
        response = requests.get(
            url,
            timeout = 10,
            # headers={
            # "x-api-key": ""
            # },
            params=params
        )
        response.raise_for_status()
        data = response.json() # converts to dict
        return data
    except RequestException as req_err:
        print(f"Failed: {req_err}")
        raise

# # get request
# url = "https://api-open.data.gov.sg/v2/real-time/api/rainfall"
# response = requests.get(url)

# # check response
# if response.status_code == 200:
#     print("Retrieved")
# else:
#     print("Error: ", response.status_code)