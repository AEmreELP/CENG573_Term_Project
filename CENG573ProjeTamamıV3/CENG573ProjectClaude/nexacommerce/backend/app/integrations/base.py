import logging
import time

log = logging.getLogger("app.integrations")


def with_retry(name: str, fn, *, attempts: int = 3, retry_on: tuple = (ConnectionError, TimeoutError, OSError),
               delay: float = 0.2):
    """Retry transient failures only. Use for idempotent calls."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except retry_on as exc:
            log.warning("%s attempt %s/%s failed: %s", name, attempt, attempts, type(exc).__name__)
            if attempt == attempts:
                raise
            time.sleep(delay * 2 ** (attempt - 1))
