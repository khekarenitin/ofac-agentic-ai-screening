
import logging
from threading import Lock

from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool
from pgvector.psycopg import register_vector

from app.infrastructure.config import config

logger = logging.getLogger(__name__)

def configure_connection(conn):
    # Temporarily expose the schema containing the pgvector extension
    conn.execute("SET search_path TO ofac, public")

    # Register pgvector adapter with psycopg 3
    register_vector(conn)

    # Restore the default search path
    conn.execute("RESET search_path")

    # Leave connection idle for the pool
    conn.commit()

class DatabaseConnectionManager:

    def __init__(self):
        self.pool = None
        self._lock = Lock()

    def open_pool(self):

        with self._lock:

            if self.pool is not None:
                logger.warning("Database connection pool is already initialized")
                return

            conninfo = make_conninfo(
                host=config.DB_HOST,
                port=config.DB_PORT,
                dbname=config.DB_NAME,
                user=config.DB_USER,
                password=config.DB_PASSWORD
            )

            pool = ConnectionPool(
                conninfo=conninfo,
                min_size=config.DB_POOL_MIN_SIZE,
                max_size=config.DB_POOL_MAX_SIZE,
                timeout=config.DB_POOL_TIMEOUT,
                configure=configure_connection,
                open=False
            )

            try:
                pool.open(wait=True)
                self.pool = pool

                logger.info("Database connection pool initialized")

            except Exception:
                pool.close()
                logger.exception("Failed to initialize database connection pool")
                raise

    def get_connection(self):

        with self._lock:
            pool = self.pool

        if pool is None:
            raise RuntimeError(
                "Database connection pool is not initialized"
            )

        return pool.connection()

    def close_pool(self):

        with self._lock:
            pool = self.pool
            self.pool = None

        if pool is not None:
            pool.close()
            logger.info("Database connection pool closed")


db_manager = DatabaseConnectionManager()
