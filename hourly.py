"""Refresh public listings, then analyze a bounded batch if enabled."""
import logging
import time
from logging.handlers import RotatingFileHandler

from desk import DEFAULT_DB, Desk
import event_agent


def main():
    DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)
    log = RotatingFileHandler(DEFAULT_DB.parent / "hourly.log", maxBytes=250_000,
                              backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[log], format="%(asctime)s %(message)s")
    try:
        started = time.monotonic()
        db = Desk()
        result = db.refresh(scheduled=True)
        added = result["changes"]
        updated = result["updated"]
        logging.info("신규 %d건 %s / 변경 %d건 %s / 일부 수집 %s / 실패 %s",
                     sum(added.values()), added, sum(updated.values()), updated,
                     result["partial"], result["failed"])
        # The Windows task has an eight-minute limit. Reserve time for shutdown.
        remaining = int(400 - (time.monotonic() - started))
        if remaining > 30 and event_agent.run(db, scheduled=True, budget=min(remaining, 180)):
            state = event_agent.status(db)
            logging.info("AI 분석 %d건 · %s", state["done"], state["message"])
        return int(bool(result["failed"] or result["partial"]))
    except Exception:
        logging.exception("예약 수집 실패")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
