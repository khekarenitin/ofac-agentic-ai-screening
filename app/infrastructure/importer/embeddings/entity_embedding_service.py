import hashlib
import logging
import time

from langchain_ollama import OllamaEmbeddings

from app.infrastructure.config import config

logger = logging.getLogger(__name__)

ENTITY_DOCUMENT_SQL = """
WITH entity_names AS (
    SELECT
        en.dataset_id,
        en.entity_id,
        STRING_AGG(
            DISTINCT nt.formatted_full_name,
            ' | ' ORDER BY nt.formatted_full_name
        ) AS all_names
    FROM ofac.ofac_entity_name en
    JOIN ofac.ofac_name_translation nt
        ON nt.dataset_id = en.dataset_id
       AND nt.name_id = en.name_id
    WHERE nt.is_primary = TRUE
      AND NULLIF(nt.formatted_full_name, '') IS NOT NULL
    GROUP BY
        en.dataset_id,
        en.entity_id
),
entity_addresses AS (
    SELECT
        ea.dataset_id,
        ea.entity_id,
        STRING_AGG(
            DISTINCT address_data.address_text,
            ' | ' ORDER BY address_data.address_text
        ) AS all_addresses
    FROM ofac.ofac_entity_address ea
    JOIN ofac.ofac_address_translation at
        ON at.dataset_id = ea.dataset_id
       AND at.address_id = ea.address_id
    LEFT JOIN ofac.ofac_reference_value country
        ON country.dataset_id = at.dataset_id
       AND country.ref_id = at.country_ref_id
    CROSS JOIN LATERAL (
        SELECT CONCAT_WS(
            ', ',
            NULLIF(country.reference_value, ''),
            STRING_AGG(
                NULLIF(ap.part_value, ''),
                ', ' ORDER BY ap.address_part_id
            )
        ) AS address_text
        FROM ofac.ofac_address_part ap
        WHERE ap.dataset_id = at.dataset_id
          AND ap.address_id = at.address_id
          AND ap.address_translation_id = at.address_translation_id
    ) address_data
    GROUP BY
        ea.dataset_id,
        ea.entity_id
),
feature_values AS (
    SELECT DISTINCT
        ef.dataset_id,
        ef.entity_id,
        CONCAT(
            COALESCE(
                NULLIF(ft.publish_description, ''),
                ft.feature_type
            ),
            ': ',
            COALESCE(
                NULLIF(ef.feature_value, ''),
                NULLIF(rv.reference_value, '')
            )
        ) AS feature_text
    FROM ofac.ofac_entity_feature ef
    JOIN ofac.ofac_feature_type ft
        ON ft.dataset_id = ef.dataset_id
       AND ft.feature_type_id = ef.feature_type_id
    LEFT JOIN ofac.ofac_reference_value rv
        ON rv.dataset_id = ef.dataset_id
       AND rv.ref_id = ef.value_ref_id
    WHERE COALESCE(ft.publish_exclude, FALSE) = FALSE
      AND (
          NULLIF(ef.feature_value, '') IS NOT NULL
          OR NULLIF(rv.reference_value, '') IS NOT NULL
      )
),
entity_features AS (
    SELECT
        dataset_id,
        entity_id,
        STRING_AGG(
            feature_text,
            ' | ' ORDER BY feature_text
        ) AS all_features
    FROM feature_values
    GROUP BY
        dataset_id,
        entity_id
)
SELECT
    e.dataset_id,
    e.entity_id,
    et.reference_value AS entity_type,
    en.all_names,
    ea.all_addresses,
    ef.all_features,
    CONCAT_WS(
        E'\\n',
        'Entity type: ' || et.reference_value,
        CASE
            WHEN en.all_names IS NOT NULL
            THEN 'Names: ' || en.all_names
        END,
        CASE
            WHEN ea.all_addresses IS NOT NULL
            THEN 'Addresses: ' || ea.all_addresses
        END,
        CASE
            WHEN ef.all_features IS NOT NULL
            THEN 'Features: ' || ef.all_features
        END
    ) AS document_text
FROM ofac.ofac_entity e
JOIN ofac.ofac_reference_value et
    ON et.dataset_id = e.dataset_id
   AND et.ref_id = e.entity_type_ref_id
LEFT JOIN entity_names en
    ON en.dataset_id = e.dataset_id
   AND en.entity_id = e.entity_id
LEFT JOIN entity_addresses ea
    ON ea.dataset_id = e.dataset_id
   AND ea.entity_id = e.entity_id
LEFT JOIN entity_features ef
    ON ef.dataset_id = e.dataset_id
   AND ef.entity_id = e.entity_id
WHERE e.dataset_id = %s
ORDER BY e.entity_id;
"""


class EntityEmbeddingService:

    def __init__(self, db_pool):
        self.db_pool = db_pool

    def fetch_entity_documents(self, dataset_id: int):
        with self.db_pool.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    ENTITY_DOCUMENT_SQL,
                    (dataset_id,)
                )
                return cursor.fetchall()

    def generate_embeddings(self, texts: list[str]) -> list[list[float]]:
        embeddings = OllamaEmbeddings(
            model=config.EMBEDDING_MODEL
        )
        return embeddings.embed_documents(texts)

    def save_embeddings(self, dataset_id, documents, vectors):

        sql = """
              INSERT INTO ofac.ofac_entity_embedding (dataset_id, \
                                                      entity_id, \
                                                      document_text, \
                                                      embedding, \
                                                      embedding_model, \
                                                      document_hash)
              VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (dataset_id, entity_id)
            DO \
              UPDATE SET
                  document_text = EXCLUDED.document_text, \
                  embedding = EXCLUDED.embedding, \
                  embedding_model = EXCLUDED.embedding_model, \
                  document_hash = EXCLUDED.document_hash, \
                  updated_at = NOW() \

              WHERE ofac.ofac_entity_embedding.document_hash \
                  IS DISTINCT \
              FROM EXCLUDED.document_hash \
                  OR ofac.ofac_entity_embedding.embedding_model \
                  IS DISTINCT \
              FROM EXCLUDED.embedding_model \
              """

        records = []

        for document, vector in zip(documents, vectors):
            document_text = document[6]

            document_hash = hashlib.sha256(
                document_text.encode("utf-8")
            ).hexdigest()

            records.append((
                dataset_id,
                document[1],
                document_text,
                vector,
                config.EMBEDDING_MODEL,
                document_hash
            ))

        with self.db_pool.connection() as conn:
            with conn.cursor() as cursor:
                cursor.executemany(sql, records)


    def get_pending_documents(self, dataset_id: int, documents):

        with self.db_pool.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT entity_id, document_hash, embedding_model
                    FROM ofac.ofac_entity_embedding
                    WHERE dataset_id = %s
                    """,
                    (dataset_id,)
                )
                existing = {
                    row[0]: (row[1], row[2])
                    for row in cursor.fetchall()
                }

        pending = []

        for document in documents:
            entity_id = document[1]
            document_text = document[6]

            document_hash = hashlib.sha256(
                document_text.encode("utf-8")
            ).hexdigest()

            if existing.get(entity_id) == (
                    document_hash,
                    config.EMBEDDING_MODEL
            ):
                continue

            pending.append(document)

        return pending


    def process_dataset(self, dataset_id: int, batch_size: int = 100):
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        documents = self.fetch_entity_documents(dataset_id)

        logger.info("Total entity documents fetched: %d", len(documents))

        pending = self.get_pending_documents(dataset_id, documents)

        total = len(pending)
        total_batches = (total + batch_size - 1) // batch_size

        logger.info("Already embedded: %d", len(documents) - total)
        logger.info("Pending embeddings: %d", total)

        for start in range(0, total, batch_size):
            batch_start = time.perf_counter()

            batch = pending[start:start + batch_size]
            texts = [row[6] for row in batch]

            vectors = self.generate_embeddings(texts)

            self.save_embeddings(
                dataset_id,
                batch,
                vectors
            )

            processed = min(start + batch_size, total)
            batch_number = (start // batch_size) + 1
            elapsed = time.perf_counter() - batch_start

            logger.info(
                "Embedding batch %d/%d completed | Processed: %d/%d | Time: %.2f seconds",
                batch_number,
                total_batches,
                processed,
                total,
                elapsed,
            )

def main():
    from app.infrastructure.database.connection import db_manager

    db_manager.open_pool()

    try:
        service = EntityEmbeddingService(db_manager.pool)

        service.process_dataset(
            dataset_id=16,
            batch_size=100
        )
    finally:
        db_manager.close_pool()


if __name__ == "__main__":
    main()