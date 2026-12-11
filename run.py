"""
Main entry point — runs all daily sync jobs.
Railway cron: 0 9 * * *
Start command: python run.py

Exits non-zero if either job raises or reports failed records, so Railway
marks the run as failed (and ON_FAILURE restarts / notifications can fire).
"""
import logging
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def run_job(name, module_name):
    """Runs <module>.sync(); returns True on a clean run."""
    try:
        module = __import__(module_name)
        failed = module.sync()
    except Exception as e:
        logger.exception("%s failed: %s", name, e)
        return False
    if failed:
        logger.error("%s finished with %d failed records", name, failed)
    return not failed


if __name__ == "__main__":
    logger.info("=== Starting daily sync ===")

    # Both jobs always run; one failing must not block the other.
    # 1. Sync today's Roller bookings to Mailchimp
    ok_bookings = run_job("Booking sync", "app")
    # 2. Send birthday offers to members with a birthday in the next 0-14 days
    ok_birthday = run_job("Birthday sync", "birthday")

    if ok_bookings and ok_birthday:
        logger.info("=== Daily sync complete ===")
    else:
        logger.error("=== Daily sync finished WITH FAILURES ===")
        sys.exit(1)
