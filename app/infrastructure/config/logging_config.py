
import logging
import logging.config
from pathlib import Path
from opentelemetry import trace

from app.infrastructure.observability.context import correlation_id

# logging_config.py -> config -> infrastructure -> app -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]

LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "ofac-agent.log"



class CorrelationIdFilter(logging.Filter):

    def filter(self, record):
        record.correlation_id = correlation_id.get()

        span_context = trace.get_current_span().get_span_context()

        if span_context.is_valid:
            record.trace_id = format(span_context.trace_id, "032x")
            record.span_id = format(span_context.span_id, "016x")
        else:
            record.trace_id = "-"
            record.span_id = "-"

        return True

def configure_logging():
    """Configure console and rotating file logging."""

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,

        "formatters": {
            "standard": {
                "format": (
                    "%(asctime)s | %(levelname)s | %(name)s | "
                    "[correlation_id=%(correlation_id)s] | "
                    "[trace_id=%(trace_id)s] | "
                    "[span_id=%(span_id)s] | %(message)s"
                ),
                "datefmt": "%Y-%m-%d %H:%M:%S"
            }
        },

        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": "INFO",
                "formatter": "standard"
            },

            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "filename": str(LOG_FILE),
                "maxBytes": 10 * 1024 * 1024,
                "backupCount": 5,
                "encoding": "utf-8",
                "level": "DEBUG",
                "formatter": "standard"
            }
        },

        "root": {
            # DEBUG reaches the file handler.
            # The console handler still displays INFO and above.
            "handlers": ["console", "file"],
            "level": "DEBUG"
        }
    })

    for handler in logging.getLogger().handlers:
        handler.addFilter(CorrelationIdFilter())

    for logger_name in (
        "httpcore",
        "httpx",
        "urllib3",
        "langsmith",
        "asyncio",
    ):
        logging.getLogger(logger_name).setLevel(logging.INFO)