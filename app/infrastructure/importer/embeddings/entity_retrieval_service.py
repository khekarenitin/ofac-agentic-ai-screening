
import logging
from time import perf_counter

from langchain_ollama import OllamaEmbeddings
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from app.infrastructure.config import config
from app.infrastructure.database.connection import db_manager

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class EntityRetrievalService:

    def __init__(self, db_pool=None):
        self.db_pool = db_pool or db_manager.pool

        if self.db_pool is None:
            raise RuntimeError("Database connection pool is not initialized")

        self.embeddings = OllamaEmbeddings(
            model=config.EMBEDDING_MODEL
        )

    # ---------------------------------------------------------
    # Query embedding generation
    # ---------------------------------------------------------

    def generate_query_embedding(self, text: str):
        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.generate_query"
        ) as span:
            span.set_attribute("embedding.model", config.EMBEDDING_MODEL)

            try:
                vector = self.embeddings.embed_query(text)

                duration = perf_counter() - start_time
                dimensions = len(vector)

                span.set_attribute("embedding.dimensions", dimensions)
                span.set_attribute("embedding.success", True)
                span.set_attribute("embedding.duration_seconds", duration)

                logger.info(
                    "Query embedding generated | Model=%s | Dimensions=%d | Duration=%.4fs",
                    config.EMBEDDING_MODEL,
                    dimensions,
                    duration,
                )

                return vector

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.set_attribute("embedding.success", False)
                span.set_attribute("embedding.duration_seconds", duration)

                logger.exception(
                    "Query embedding generation failed | Model=%s | Duration=%.4fs",
                    config.EMBEDDING_MODEL,
                    duration,
                )
                raise

    # ---------------------------------------------------------
    # 1. Full-document retrieval
    # ---------------------------------------------------------

    def search_similar_entities(
            self,
            query: str,
            dataset_id: int,
            limit: int = 10
    ):
        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.search_similar_entities"
        ) as span:
            span.set_attribute("dataset.id", dataset_id)
            span.set_attribute("search.limit", limit)

            try:
                query_vector = self.generate_query_embedding(query)

                sql = """
                    SELECT
                        entity_id,
                        document_text,
                        1 - (
                            embedding OPERATOR(ofac.<=>)
                            %s::ofac.vector
                        ) AS similarity
                    FROM ofac.ofac_entity_embedding
                    WHERE dataset_id = %s
                    ORDER BY embedding OPERATOR(ofac.<=>)
                        %s::ofac.vector
                    LIMIT %s
                """

                db_start = perf_counter()

                with self.db_pool.connection() as conn:
                    with conn.cursor() as cursor:
                        cursor.execute(
                            sql,
                            (
                                query_vector,
                                dataset_id,
                                query_vector,
                                limit
                            )
                        )
                        rows = cursor.fetchall()

                db_duration = perf_counter() - db_start
                total_duration = perf_counter() - start_time

                results = [
                    {
                        "entity_id": row[0],
                        "document_text": row[1],
                        "similarity": float(row[2])
                    }
                    for row in rows
                ]

                span.set_attribute("db.query.duration_seconds", db_duration)
                span.set_attribute("search.result_count", len(results))
                span.set_attribute("search.success", True)

                logger.info(
                    "Document embedding search completed | Dataset=%d | Results=%d | DB Duration=%.4fs | Total Duration=%.4fs",
                    dataset_id,
                    len(results),
                    db_duration,
                    total_duration,
                )

                return results

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.set_attribute("search.success", False)

                logger.exception(
                    "Document embedding search failed | Dataset=%d | Duration=%.4fs",
                    dataset_id,
                    duration,
                )
                raise

    def get_entity_similarity(
            self,
            query: str,
            dataset_id: int,
            entity_id: int
    ):
        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.get_entity_similarity"
        ) as span:
            span.set_attribute("dataset.id", dataset_id)
            span.set_attribute("entity.id", entity_id)

            try:
                query_vector = self.generate_query_embedding(query)

                sql = """
                    SELECT
                        entity_id,
                        1 - (
                            embedding OPERATOR(ofac.<=>)
                            %s::ofac.vector
                        ) AS similarity
                    FROM ofac.ofac_entity_embedding
                    WHERE dataset_id = %s
                      AND entity_id = %s
                """

                db_start = perf_counter()

                with self.db_pool.connection() as conn:
                    with conn.cursor() as cursor:
                        cursor.execute(
                            sql,
                            (query_vector, dataset_id, entity_id)
                        )
                        row = cursor.fetchone()

                db_duration = perf_counter() - db_start
                total_duration = perf_counter() - start_time

                span.set_attribute("db.query.duration_seconds", db_duration)
                span.set_attribute("search.result_found", row is not None)
                span.set_attribute("search.success", True)

                logger.info(
                    "Entity similarity lookup completed | Dataset=%d | Entity=%d | Found=%s | DB Duration=%.4fs | Total Duration=%.4fs",
                    dataset_id,
                    entity_id,
                    row is not None,
                    db_duration,
                    total_duration,
                )

                return row

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))

                logger.exception(
                    "Entity similarity lookup failed | Dataset=%d | Entity=%d | Duration=%.4fs",
                    dataset_id,
                    entity_id,
                    duration,
                )
                raise

    # ---------------------------------------------------------
    # 2. Name and alias retrieval
    # ---------------------------------------------------------

    def search_similar_names(
            self,
            query: str,
            dataset_id: int,
            limit: int = 10,
            include_low_quality: bool = True
    ):
        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.search_similar_names"
        ) as span:
            span.set_attribute("dataset.id", dataset_id)
            span.set_attribute("search.limit", limit)
            span.set_attribute(
                "search.include_low_quality",
                include_low_quality
            )

            try:
                query_vector = self.generate_query_embedding(query)

                sql = """
                    SELECT
                        entity_id,
                        name_id,
                        translation_id,
                        name_text,
                        is_primary,
                        is_low_quality,
                        1 - (
                            embedding OPERATOR(ofac.<=>)
                            %s::ofac.vector
                        ) AS similarity
                    FROM ofac.ofac_entity_name_embedding
                    WHERE dataset_id = %s
                      AND (%s = TRUE OR is_low_quality = FALSE)
                    ORDER BY embedding OPERATOR(ofac.<=>)
                        %s::ofac.vector
                    LIMIT %s
                """

                db_start = perf_counter()

                with self.db_pool.connection() as conn:
                    with conn.cursor() as cursor:
                        cursor.execute(
                            sql,
                            (
                                query_vector,
                                dataset_id,
                                include_low_quality,
                                query_vector,
                                limit
                            )
                        )
                        rows = cursor.fetchall()

                db_duration = perf_counter() - db_start
                total_duration = perf_counter() - start_time

                results = [
                    {
                        "entity_id": row[0],
                        "name_id": row[1],
                        "translation_id": row[2],
                        "name_text": row[3],
                        "is_primary": row[4],
                        "is_low_quality": row[5],
                        "similarity": float(row[6])
                    }
                    for row in rows
                ]

                span.set_attribute("db.query.duration_seconds", db_duration)
                span.set_attribute("search.result_count", len(results))
                span.set_attribute("search.success", True)

                logger.info(
                    "Name embedding search completed | Dataset=%d | Results=%d | DB Duration=%.4fs | Total Duration=%.4fs",
                    dataset_id,
                    len(results),
                    db_duration,
                    total_duration,
                )

                return results

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.set_attribute("search.success", False)

                logger.exception(
                    "Name embedding search failed | Dataset=%d | Duration=%.4fs",
                    dataset_id,
                    duration,
                )
                raise

    def get_entity_name_similarity(
            self,
            query: str,
            dataset_id: int,
            entity_id: int
    ):
        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.get_entity_name_similarity"
        ) as span:
            span.set_attribute("dataset.id", dataset_id)
            span.set_attribute("entity.id", entity_id)

            try:
                query_vector = self.generate_query_embedding(query)

                sql = """
                    SELECT
                        entity_id,
                        name_id,
                        translation_id,
                        name_text,
                        is_primary,
                        is_low_quality,
                        1 - (
                            embedding OPERATOR(ofac.<=>)
                            %s::ofac.vector
                        ) AS similarity
                    FROM ofac.ofac_entity_name_embedding
                    WHERE dataset_id = %s
                      AND entity_id = %s
                    ORDER BY embedding OPERATOR(ofac.<=>)
                        %s::ofac.vector
                    LIMIT 1
                """

                db_start = perf_counter()

                with self.db_pool.connection() as conn:
                    with conn.cursor() as cursor:
                        cursor.execute(
                            sql,
                            (
                                query_vector,
                                dataset_id,
                                entity_id,
                                query_vector
                            )
                        )
                        row = cursor.fetchone()

                db_duration = perf_counter() - db_start
                total_duration = perf_counter() - start_time

                span.set_attribute("db.query.duration_seconds", db_duration)
                span.set_attribute("search.result_found", row is not None)
                span.set_attribute("search.success", True)

                logger.info(
                    "Entity name similarity lookup completed | Dataset=%d | Entity=%d | Found=%s | DB Duration=%.4fs | Total Duration=%.4fs",
                    dataset_id,
                    entity_id,
                    row is not None,
                    db_duration,
                    total_duration,
                )

                if row is None:
                    return None

                return {
                    "entity_id": row[0],
                    "name_id": row[1],
                    "translation_id": row[2],
                    "name_text": row[3],
                    "is_primary": row[4],
                    "is_low_quality": row[5],
                    "similarity": float(row[6])
                }

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))

                logger.exception(
                    "Entity name similarity lookup failed | Dataset=%d | Entity=%d | Duration=%.4fs",
                    dataset_id,
                    entity_id,
                    duration,
                )
                raise


if __name__ == "__main__":

    if db_manager.pool is None:
        db_manager.open_pool()

    try:
        service = EntityRetrievalService()

        query = "PARTY OF GOD"
        dataset_id = 16

        # 1. Full-document embedding search
        logger.info("===== FULL-DOCUMENT SEARCH =====")

        document_results = service.search_similar_entities(
            query=query,
            dataset_id=dataset_id,
            limit=10
        )

        for result in document_results:
            logger.info(
                "Document candidate | Entity ID: %s | Similarity: %.4f",
                result["entity_id"],
                result["similarity"],
            )

        # 2. Name and alias embedding search
        logger.info("===== NAME EMBEDDING SEARCH =====")

        name_results = service.search_similar_names(
            query=query,
            dataset_id=dataset_id,
            limit=10
        )

        for result in name_results:
            logger.info(
                "Name candidate | Entity ID: %s | Similarity: %.4f",
                result["entity_id"],
                result["similarity"],
            )

    finally:
        db_manager.close_pool()
