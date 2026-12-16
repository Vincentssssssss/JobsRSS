import logging

from app.scheduler.runner import start_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
# One line per HTTP request drowns the collector summaries.
logging.getLogger("httpx").setLevel(logging.WARNING)

if __name__ == "__main__":
    start_scheduler()
