
import logging

from app.infrastructure.database.connection import db_manager

logger = logging.getLogger(__name__)


def check_database_health():

    try:
        with db_manager.get_connection() as connection:

            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                result = cursor.fetchone()

        if result == (1,):
            logger.info("Database health check successful")
            return True

        logger.warning("Database health check returned unexpected result")
        return False

    except Exception:
        logger.exception("Database health check failed")
        return False
