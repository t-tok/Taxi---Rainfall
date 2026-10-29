import logging
from src.extract.client import build_session, fetch, save_raw
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format = "%(asctime)s %(levelname)s %(message)s", handlers=[logging.FileHandler("collector.log", encoding="utf-8")])
logger = logging.getLogger(__name__)

DATASETS = {
    "rainfall": "https://api-open.data.gov.sg/v2/real-time/api/rainfall",
    "taxi": "https://api.data.gov.sg/v1/transport/taxi-availability"
}

def main() -> None:
    session = build_session()
    for name, endpoint in DATASETS.items():
        try:
            payload = fetch(endpoint, session)
            path = save_raw(payload, name)
            logger.info("saved %s -> %s", name, path)
        except Exception:
            logger.exception("failed to collect %s", name)

if __name__ == "__main__":
    main()