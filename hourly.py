"""Run one collection without starting the web server, browser or Ollama."""
import logging
from logging.handlers import RotatingFileHandler

from desk import DEFAULT_DB, Desk


def main():
    DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)
    log = RotatingFileHandler(DEFAULT_DB.parent / "hourly.log", maxBytes=250_000,
                              backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[log], format="%(asctime)s %(message)s")
    try:
        result = Desk().refresh(scheduled=True)
        added = result["changes"]
        logging.info("신규 %d건 %s / 실패 %s", sum(added.values()), added, result["failed"])
        return int(bool(result["failed"]))
    except Exception:
        logging.exception("예약 수집 실패")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
