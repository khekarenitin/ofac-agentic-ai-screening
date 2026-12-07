
import hashlib
import logging
from time import perf_counter

from langchain_ollama import OllamaEmbeddings
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from app.infrastructure.database.connection import db_manager
from app.infrastructure.config import config

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

ENTITY_NAME_SQL = """
    SELECT
        en.dataset_id,
        en.entity_id,
        en.name_id,
        nt.translation_id,
        nt.formatted_full_name AS name_text,
        en.is_primary,
        en.is_low_quality
    FROM ofac.ofac_entity_name en
    JOIN ofac.ofac_name_translation nt
        ON nt.dataset_id = en.dataset_id
       AND nt.name_id = en.name_id
    WHERE en.dataset_id = %s
      AND nt.is_primary = TRUE
      AND nt.formatted_full_name IS NOT NULL
      AND TRIM(nt.formatted_full_name) <> ''
    ORDER BY en.entity_id, en.name_id
"""

EXISTING_NAMES_SQL = """
    SELECT translation_id, document_hash, embedding_model
    FROM ofac.ofac_entity_name_embedding
    WHERE dataset_id = %s
"""

INSERT_SQL = """
    INSERT INTO ofac.ofac_entity_name_embedding (
        dataset_id,
        entity_id,
        name_id,
        translation_id,
        name_text,
        is_primary,
        is_low_quality,
        embedding,
        embedding_model,
        document_hash
    )
    VALUES (
        %s, %s, %s, %s, %s, %s, %s,
        %s, %s, %s
    )
    ON CONFLICT (dataset_id, translation_id)
    DO UPDATE SET
        entity_id = EXCLUDED.entity_id,
        name_id = EXCLUDED.name_id,
        name_text = EXCLUDED.name_text,
        is_primary = EXCLUDED.is_primary,
        is_low_quality = EXCLUDED.is_low_quality,
        embedding = EXCLUDED.embedding,
        embedding_model = EXCLUDED.embedding_model,
        document_hash = EXCLUDED.document_hash,
        updated_at = CURRENT_TIMESTAMP
    WHERE
        ofac.ofac_entity_name_embedding.document_hash
            <> EXCLUDED.document_hash
        OR ofac.ofac_entity_name_embedding.embedding_model
            <> EXCLUDED.embedding_model
"""


class EntityNameEmbeddingService:

    def __init__(self):
        self.embeddings = OllamaEmbeddings(model=config.EMBEDDING_MODEL)

    @staticmethod
    def calculate_hash(text):
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def fetch_entity_names(self, dataset_id):
        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.fetch_entity_names"
        ) as span:
            span.set_attribute("dataset.id", dataset_id)

            try:
                with db_manager.get_connection() as conn:
                    with conn.cursor() as cursor:
                        cursor.execute(ENTITY_NAME_SQL, (dataset_id,))
                        rows = cursor.fetchall()

                duration = perf_counter() - start_time

                span.set_attribute("db.query.result_count", len(rows))
                span.set_attribute("db.query.duration_seconds", duration)
                span.set_attribute("operation.success", True)

                logger.info(
                    "Entity names fetched | Dataset=%d | Count=%d | Duration=%.4fs",
                    dataset_id,
                    len(rows),
                    duration,
                )

                return rows

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.set_attribute("operation.success", False)

                logger.exception(
                    "Fetching entity names failed | Dataset=%d | Duration=%.4fs",
                    dataset_id,
                    duration,
                )
                raise

    def get_pending_names(self, dataset_id, names):
        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.identify_pending_names"
        ) as span:
            span.set_attribute("dataset.id", dataset_id)
            span.set_attribute("input.name_count", len(names))

            try:
                with db_manager.get_connection() as conn:
                    with conn.cursor() as cursor:
                        cursor.execute(EXISTING_NAMES_SQL, (dataset_id,))
                        existing = cursor.fetchall()

                existing_map = {
                    row[0]: (row[1], row[2])
                    for row in existing
                }

                pending = []

                for row in names:
                    translation_id = row[3]
                    name_text = row[4]

                    document_hash = self.calculate_hash(name_text)

                    existing_record = existing_map.get(translation_id)

                    if existing_record == (
                        document_hash,
                        config.EMBEDDING_MODEL
                    ):
                        continue

                    pending.append((row, document_hash))

                duration = perf_counter() - start_time

                span.set_attribute("existing.embedding_count", len(existing))
                span.set_attribute("embedding.pending_count", len(pending))
                span.set_attribute(
                    "embedding.skipped_count",
                    len(names) - len(pending)
                )
                span.set_attribute("operation.success", True)

                logger.info(
                    "Pending name embeddings identified | Dataset=%d | Source Names=%d | Existing Embeddings=%d | Pending=%d | Skipped=%d | Duration=%.4fs",
                    dataset_id,
                    len(names),
                    len(existing),
                    len(pending),
                    len(names) - len(pending),
                    duration,
                )

                return pending

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.set_attribute("operation.success", False)

                logger.exception(
                    "Identifying pending name embeddings failed | Dataset=%d | Duration=%.4fs",
                    dataset_id,
                    duration,
                )
                raise

    def save_embeddings(self, batch, vectors):
        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.save_name_embeddings"
        ) as span:
            span.set_attribute("embedding.batch_size", len(batch))
            span.set_attribute("embedding.vector_count", len(vectors))
            span.set_attribute("embedding.model", config.EMBEDDING_MODEL)

            try:
                if len(batch) != len(vectors):
                    raise ValueError(
                        "Batch and embedding vector counts do not match"
                    )

                records = []

                for (row, document_hash), vector in zip(batch, vectors):
                    records.append((
                        row[0],  # dataset_id
                        row[1],  # entity_id
                        row[2],  # name_id
                        row[3],  # translation_id
                        row[4],  # name_text
                        row[5],  # is_primary
                        row[6],  # is_low_quality
                        vector,
                        config.EMBEDDING_MODEL,
                        document_hash
                    ))

                db_start = perf_counter()

                with db_manager.get_connection() as conn:
                    with conn.cursor() as cursor:
                        cursor.executemany(INSERT_SQL, records)

                db_duration = perf_counter() - db_start
                total_duration = perf_counter() - start_time

                span.set_attribute("db.write.duration_seconds", db_duration)
                span.set_attribute("db.write.record_count", len(records))
                span.set_attribute("operation.success", True)

                logger.info(
                    "Name embeddings saved | Records=%d | DB Duration=%.4fs | Total Duration=%.4fs",
                    len(records),
                    db_duration,
                    total_duration,
                )

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.set_attribute("operation.success", False)

                logger.exception(
                    "Saving name embeddings failed | Batch Size=%d | Duration=%.4fs",
                    len(batch),
                    duration,
                )
                raise

    def process_dataset(self, dataset_id, batch_size=100):
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        start_time = perf_counter()

        with tracer.start_as_current_span(
            "embedding.process_name_dataset"
        ) as span:
            span.set_attribute("dataset.id", dataset_id)
            span.set_attribute("embedding.batch_size", batch_size)
            span.set_attribute("embedding.model", config.EMBEDDING_MODEL)

            total_processed = 0
            total_batches = 0

            try:
                names = self.fetch_entity_names(dataset_id)

                logger.info(
                    "Fetched %d entity names for dataset %d",
                    len(names),
                    dataset_id,
                )

                pending = self.get_pending_names(dataset_id, names)

                logger.info(
                    "Pending name embeddings: %d out of %d",
                    len(pending),
                    len(names),
                )

                span.set_attribute("source.name_count", len(names))
                span.set_attribute("embedding.pending_count", len(pending))

                for start in range(0, len(pending), batch_size):

                    batch = pending[start:start + batch_size]
                    texts = [item[0][4] for item in batch]

                    batch_start = perf_counter()

                    with tracer.start_as_current_span(
                        "embedding.generate_name_batch"
                    ) as batch_span:
                        batch_span.set_attribute("embedding.batch_size", len(batch))
                        batch_span.set_attribute(
                            "embedding.model",
                            config.EMBEDDING_MODEL
                        )

                        try:
                            generation_start = perf_counter()
                            vectors = self.embeddings.embed_documents(texts)
                            generation_duration = (
                                perf_counter() - generation_start
                            )

                            batch_span.set_attribute(
                                "embedding.generated_count",
                                len(vectors)
                            )
                            batch_span.set_attribute(
                                "embedding.generation_duration_seconds",
                                generation_duration
                            )

                            logger.info(
                                "Name embedding batch generated | Batch=%d | Names=%d | Vectors=%d | Generation Duration=%.4fs",
                                total_batches + 1,
                                len(batch),
                                len(vectors),
                                generation_duration,
                            )

                        except Exception as exc:
                            batch_span.record_exception(exc)
                            batch_span.set_status(
                                Status(StatusCode.ERROR, str(exc))
                            )

                            logger.exception(
                                "Name embedding generation failed | Dataset=%d | Batch=%d | Batch Size=%d",
                                dataset_id,
                                total_batches + 1,
                                len(batch),
                            )
                            raise

                        self.save_embeddings(batch, vectors)

                        batch_duration = perf_counter() - batch_start

                        batch_span.set_attribute(
                            "embedding.batch.duration_seconds",
                            batch_duration
                        )
                        batch_span.set_attribute("operation.success", True)

                    total_processed += len(batch)
                    total_batches += 1

                    logger.info(
                        "Processed name embedding batch | Dataset=%d | Batch=%d | Processed=%d / %d | Batch Duration=%.4fs",
                        dataset_id,
                        total_batches,
                        total_processed,
                        len(pending),
                        batch_duration,
                    )

                total_duration = perf_counter() - start_time

                span.set_attribute("embedding.processed_count", total_processed)
                span.set_attribute("embedding.batch_count", total_batches)
                span.set_attribute("operation.success", True)

                logger.info(
                    "Name embedding processing completed | Dataset=%d | Source Names=%d | Pending=%d | Processed=%d | Batches=%d | Duration=%.4fs",
                    dataset_id,
                    len(names),
                    len(pending),
                    total_processed,
                    total_batches,
                    total_duration,
                )

            except Exception as exc:
                duration = perf_counter() - start_time

                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                span.set_attribute("embedding.processed_count", total_processed)
                span.set_attribute("embedding.batch_count", total_batches)
                span.set_attribute("operation.success", False)

                logger.exception(
                    "Name embedding processing failed | Dataset=%d | Processed=%d | Batches=%d | Duration=%.4fs",
                    dataset_id,
                    total_processed,
                    total_batches,
                    duration,
                )
                raise


if __name__ == "__main__":

    if db_manager.pool is None:
        db_manager.open_pool()

    try:
        service = EntityNameEmbeddingService()
        service.process_dataset(dataset_id=16, batch_size=100)

    finally:
        db_manager.close_pool()
