
import logging
from time import perf_counter
from typing import Sequence

from psycopg import sql

from app.infrastructure.database.connection import db_manager
from app.infrastructure.observability.tracing import get_meter
from app.infrastructure.repository.interfaces.repository import Repository

logger = logging.getLogger(__name__)

meter = get_meter(__name__)

db_query_counter = meter.create_counter(
    name="ofac.db.queries",
    description="Number of successful database operations",
    unit="1",
)

db_query_failure_counter = meter.create_counter(
    name="ofac.db.query.failures",
    description="Number of failed database operations",
    unit="1",
)

db_query_duration = meter.create_histogram(
    name="ofac.db.query.duration",
    description="Duration of database operations",
    unit="s",
)


class BaseRepository(Repository):

    table_name = None
    id_column = "id"

    def __init__(self):
        self.db_manager = db_manager

    def execute_query(self, query, params=()):

        operation = "execute"
        start_time = perf_counter()

        try:
            with self.db_manager.get_connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(query, params)
                    result = cursor.rowcount

            db_query_counter.add(1, {"operation": operation})

            return result

        except Exception:
            db_query_failure_counter.add(1, {"operation": operation})

            logger.exception("Database query execution failed")
            raise

        finally:
            db_query_duration.record(
                perf_counter() - start_time,
                {"operation": operation},
            )

    def fetch_one(self, query, params=()):

        operation = "fetch_one"
        start_time = perf_counter()

        try:
            with self.db_manager.get_connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(query, params)
                    result = cursor.fetchone()

            db_query_counter.add(1, {"operation": operation})

            return result

        except Exception:
            db_query_failure_counter.add(1, {"operation": operation})

            logger.exception("Database fetch failed")
            raise

        finally:
            db_query_duration.record(
                perf_counter() - start_time,
                {"operation": operation},
            )

    def fetch_all(self, query, params=(), connection=None):

        operation = "fetch_all"
        start_time = perf_counter()

        try:
            if connection is not None:
                with connection.cursor() as cursor:
                    cursor.execute(query, params)
                    result = cursor.fetchall()
            else:
                with self.db_manager.get_connection() as db_connection:
                    with db_connection.cursor() as cursor:
                        cursor.execute(query, params)
                        result = cursor.fetchall()

            db_query_counter.add(1, {"operation": operation})

            return result

        except Exception:
            db_query_failure_counter.add(1, {"operation": operation})

            logger.exception("Database fetch failed")
            raise

        finally:
            db_query_duration.record(
                perf_counter() - start_time,
                {"operation": operation},
            )

    def create_batch(self, records: Sequence[dict], connection=None) -> int:

        if not records:
            return 0

        if not self.table_name:
            raise NotImplementedError("Repository table_name is not configured")

        columns = list(records[0].keys())

        if any(list(record.keys()) != columns for record in records):
            raise ValueError("All batch records must have the same columns")

        query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier("ofac", self.table_name),
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns)
        )

        values = [
            tuple(record[column] for column in columns)
            for record in records
        ]

        operation = "batch_insert"
        start_time = perf_counter()

        try:
            if connection is not None:
                with connection.cursor() as cursor:
                    cursor.executemany(query, values)
            else:
                with self.db_manager.get_connection() as connection:
                    with connection.cursor() as cursor:
                        cursor.executemany(query, values)

            db_query_counter.add(1, {"operation": operation})

            logger.info(
                "Inserted batch into %s. Records: %d",
                self.table_name,
                len(records)
            )
            return len(records)

        except Exception:
            db_query_failure_counter.add(1, {"operation": operation})

            logger.exception(
                "Batch insert failed for table %s",
                self.table_name
            )
            raise

        finally:
            db_query_duration.record(
                perf_counter() - start_time,
                {"operation": operation},
            )


    def get_by_id(self, entity_id: int):

        query = sql.SQL("SELECT * FROM {} WHERE {} = %s").format(
            sql.Identifier("ofac", self.table_name),
            sql.Identifier(self.id_column)
        )

        return self.fetch_one(query, (entity_id,))

    def get_by_column(self, column: str, value):

        query = sql.SQL("SELECT * FROM {} WHERE {} = %s").format(
            sql.Identifier("ofac", self.table_name),
            sql.Identifier(column)
        )

        return self.fetch_all(query, (value,))

    def delete_by_id(self, entity_id: int) -> int:

        query = sql.SQL(
            "DELETE FROM {} WHERE {} = %s"
        ).format(
            sql.Identifier("ofac", self.table_name),
            sql.Identifier(self.id_column)
        )

        return self.execute_query(query, (entity_id,))