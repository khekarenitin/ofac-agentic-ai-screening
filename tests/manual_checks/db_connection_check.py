
import logging

from app.infrastructure.config.logging_config import configure_logging
from app.infrastructure.database.connection import db_manager
from app.infrastructure.database.health import check_database_health


def main():

    configure_logging()

    try:
        db_manager.open_pool()

        if check_database_health():
            logging.getLogger(__name__).info(
                "Database connection test passed"
            )
        else:
            logging.getLogger(__name__).error(
                "Database connection test failed"
            )

    finally:
        db_manager.close_pool()


if __name__ == "__main__":
    main()
