from app.infrastructure.database.connection import db_manager
from app.infrastructure.importer.embeddings.entity_retrieval_service import EntityRetrievalService


def main():
    try:
        # Initialize the existing database connection pool
        db_manager.open_pool()

        retrieval_service = EntityRetrievalService()

        results = retrieval_service.search_similar_entities(
            query="HIZBALLAH",
            dataset_id=16,
            limit=20
        )

        print("\nDocument embedding search results:")
        print("-" * 80)

        for result in results:
            print(f"Entity ID  : {result['entity_id']}")
            print(f"Similarity : {result['similarity']:.4f}")
            print(f"Document   : {result['document_text'][:200]}")
            print("-" * 80)

    except Exception:
        import logging
        logging.exception("Document retrieval test failed")

    finally:
        db_manager.close_pool()


if __name__ == "__main__":
    main()