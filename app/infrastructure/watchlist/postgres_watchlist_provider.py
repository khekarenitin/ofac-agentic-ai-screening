
import logging
from time import perf_counter

from psycopg import OperationalError, InterfaceError
from psycopg.rows import dict_row

from app.infrastructure.database.connection import db_manager
from app.domain.screening.watchlist_provider import WatchlistProvider
from app.domain.screening.candidate_ranking_service import CandidateRankingService
from app.infrastructure.importer.embeddings.entity_retrieval_service import EntityRetrievalService

logger = logging.getLogger(__name__)


class NoLoadedDatasetError(Exception):
    pass


class DatabaseUnavailableError(Exception):
    pass


class PostgresWatchlistProvider(WatchlistProvider):

    ATTRIBUTE_FEATURE_TYPES = {
        "date_of_birth": "Birthdate",
        "place_of_birth": "Place of Birth",
        "nationality": "Nationality Country",
        "citizenship": "Citizenship Country",
    }

    FEATURE_TYPE_TO_ATTRIBUTE = {
        feature_type: attribute
        for attribute, feature_type in ATTRIBUTE_FEATURE_TYPES.items()
    }

    LATEST_DATASET_SQL = """
        SELECT
            dataset_id,
            data_as_of
        FROM ofac.ofac_dataset
        WHERE load_status = 'LOADED'
        ORDER BY data_as_of DESC NULLS LAST, dataset_id DESC
        LIMIT 1
    """

    SEARCH_SQL = """
        SELECT
            e.entity_id AS entry_id,
            nt.formatted_full_name AS listed_name,
            nt.formatted_full_name AS matched_on,
            ofac.similarity(nt.formatted_full_name, %s::text) * 100 AS name_score,
            country_data.countries,
            country_matches.country_match,
            etrv.reference_value AS entity_type
        FROM ofac.ofac_name_translation nt
        JOIN ofac.ofac_entity_name en
            ON en.dataset_id = nt.dataset_id
           AND en.name_id = nt.name_id
        JOIN ofac.ofac_entity e
            ON e.dataset_id = en.dataset_id
           AND e.entity_id = en.entity_id
        LEFT JOIN ofac.ofac_reference_value etrv
            ON etrv.dataset_id = e.dataset_id
           AND etrv.ref_id = e.entity_type_ref_id
        LEFT JOIN LATERAL (
            SELECT
                ARRAY_AGG(DISTINCT ef.feature_value) AS countries
            FROM ofac.ofac_entity_feature ef
            WHERE ef.dataset_id = e.dataset_id
              AND ef.entity_id = e.entity_id
              AND ef.feature_type_id IN (10, 11)
        ) country_data ON TRUE
        LEFT JOIN LATERAL (
            SELECT
                BOOL_OR(
                    LOWER(ef.feature_value) = LOWER(%s::text)
                ) AS country_match
            FROM ofac.ofac_entity_feature ef
            WHERE ef.dataset_id = e.dataset_id
              AND ef.entity_id = e.entity_id
              AND ef.feature_type_id IN (10, 11)
        ) country_matches ON TRUE
        WHERE nt.dataset_id = %s
          AND nt.formatted_full_name OPERATOR(ofac.%%) %s::text
        ORDER BY
            ofac.similarity(nt.formatted_full_name, %s::text) DESC,
            en.is_primary DESC
        LIMIT %s
    """

    CANDIDATE_DETAILS_SQL = """
        SELECT
            e.entity_id AS entry_id,
            nt.formatted_full_name AS listed_name,
            nt.formatted_full_name AS matched_on,
            etrv.reference_value AS entity_type
        FROM ofac.ofac_entity e
        LEFT JOIN ofac.ofac_entity_name en
            ON en.dataset_id = e.dataset_id
           AND en.entity_id = e.entity_id
           AND en.is_primary = TRUE
        LEFT JOIN ofac.ofac_name_translation nt
            ON nt.dataset_id = en.dataset_id
           AND nt.name_id = en.name_id
           AND nt.is_primary = TRUE
        LEFT JOIN ofac.ofac_reference_value etrv
            ON etrv.dataset_id = e.dataset_id
            AND etrv.ref_id = e.entity_type_ref_id
        WHERE e.dataset_id = %s
          AND e.entity_id = ANY(%s)
        ORDER BY
            en.is_primary DESC,
            en.is_low_quality ASC
    """

    ATTRIBUTES_SQL = """
        SELECT ef.entity_id, \
            ft.feature_type, \
            ef.feature_value
        FROM ofac.ofac_entity_feature ef
              JOIN ofac.ofac_feature_type ft
                   ON ft.dataset_id = ef.dataset_id
                       AND ft.feature_type_id = ef.feature_type_id
        WHERE ef.dataset_id = %s
        AND ef.entity_id = ANY (%s)
        AND ft.feature_type = ANY (%s)
        ORDER BY ef.entity_id, ft.feature_type \
    """

    @staticmethod
    def _empty_attributes():
        return {
            "date_of_birth": [],
            "place_of_birth": [],
            "nationality": [],
            "citizenship": []
        }

    def _fetch_candidate_attributes(self, cursor, dataset_id, candidates):
        start_time = perf_counter()

        entity_ids = list({
            candidate["entry_id"]
            for candidate in candidates
        })

        if not entity_ids:
            logger.debug(
                "Candidate attribute retrieval skipped. No entity IDs received."
            )
            return {}

        cursor.execute(
            self.ATTRIBUTES_SQL,
            (
                dataset_id,
                entity_ids,
                list(self.ATTRIBUTE_FEATURE_TYPES.values())
            )
        )

        rows = cursor.fetchall()

        attributes_by_entity = {}

        for row in rows:
            entity_id = row["entity_id"]
            feature_type = row["feature_type"]
            feature_value = row["feature_value"]

            attributes = attributes_by_entity.setdefault(
                entity_id,
                self._empty_attributes()
            )

            attribute_name = self.FEATURE_TYPE_TO_ATTRIBUTE.get(feature_type)

            if attribute_name and feature_value:
                if feature_value not in attributes[attribute_name]:
                    attributes[attribute_name].append(feature_value)

        logger.info(
            "Candidate attribute retrieval completed. "
            "Entities requested: %d | Rows retrieved: %d | Duration: %.4fs",
            len(entity_ids),
            len(rows),
            perf_counter() - start_time,
        )

        return attributes_by_entity

    def search(self, name: str, country: str = "", top_n: int = 3) -> dict:

        search_start = perf_counter()

        logger.info("Starting PostgreSQL hybrid watchlist search")

        try:
            with db_manager.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cursor:

                    # 1. Identify the latest loaded dataset.
                    stage_start = perf_counter()

                    cursor.execute(self.LATEST_DATASET_SQL)
                    dataset = cursor.fetchone()

                    logger.info(
                        "Latest dataset lookup completed. Duration: %.4fs",
                        perf_counter() - stage_start,
                    )

                    if not dataset:
                        raise NoLoadedDatasetError(
                            "No loaded OFAC dataset was found"
                        )

                    dataset_id = dataset["dataset_id"]
                    data_as_of = dataset["data_as_of"]

                    logger.info(
                        "Using dataset_id=%s, data_as_of=%s",
                        dataset_id,
                        data_as_of
                    )

                    # 2. Run the existing fuzzy/trigram search.
                    stage_start = perf_counter()

                    cursor.execute(
                        self.SEARCH_SQL,
                        (
                            name,
                            country,
                            dataset_id,
                            name,
                            name,
                            top_n
                        )
                    )

                    fuzzy_candidates = cursor.fetchall()

                    logger.info(
                        "Fuzzy search completed. Candidates: %d | Duration: %.4fs",
                        len(fuzzy_candidates),
                        perf_counter() - stage_start,
                    )

                    # 3. Run both embedding searches.
                    retrieval_service = EntityRetrievalService()

                    document_search_start = perf_counter()

                    document_candidates = (
                        retrieval_service.search_similar_entities(
                            query=name,
                            dataset_id=dataset_id,
                            limit=top_n
                        )
                    )

                    logger.info(
                        "Document embedding search completed. "
                        "Candidates: %d | Duration: %.4fs",
                        len(document_candidates),
                        perf_counter() - document_search_start,
                    )

                    name_search_start = perf_counter()

                    name_candidates = (
                        retrieval_service.search_similar_names(
                            query=name,
                            dataset_id=dataset_id,
                            limit=top_n
                        )
                    )

                    logger.info(
                        "Name embedding search completed. "
                        "Candidates: %d | Duration: %.4fs",
                        len(name_candidates),
                        perf_counter() - name_search_start,
                    )

                    # 4. Merge all results using entity_id as the unique key.
                    candidates_by_id = {}

                    # 4a. Merge fuzzy results.
                    for result in fuzzy_candidates:

                        entity_id = result["entry_id"]

                        candidate = candidates_by_id.setdefault(
                            entity_id,
                            {
                                "entry_id": entity_id,
                                "name_score": 0.0,
                                "name_similarity": 0.0,
                                "document_similarity": 0.0,
                                "embedding_matched_name": None,
                                "match_sources": []
                            }
                        )

                        result = dict(result)

                        candidate["name_score"] = max(
                            float(candidate.get("name_score") or 0.0),
                            float(result.get("name_score") or 0.0)
                        )

                        # Preserve the best fuzzy match's descriptive fields.
                        if float(result.get("name_score") or 0.0) >= float(
                            candidate.get("_best_fuzzy_score", 0.0)
                        ):
                            candidate.update({
                                key: value
                                for key, value in result.items()
                                if key not in (
                                    "name_score",
                                    "name_similarity",
                                    "document_similarity",
                                    "match_sources"
                                )
                            })
                            candidate["_best_fuzzy_score"] = float(
                                result.get("name_score") or 0.0
                            )

                        if "fuzzy" not in candidate["match_sources"]:
                            candidate["match_sources"].append("fuzzy")

                    # 4b. Merge name/alias embedding results.
                    for result in name_candidates:

                        entity_id = result["entity_id"]

                        candidate = candidates_by_id.setdefault(
                            entity_id,
                            {
                                "entry_id": entity_id,
                                "name_score": 0.0,
                                "name_similarity": 0.0,
                                "document_similarity": 0.0,
                                "embedding_matched_name": None,
                                "match_sources": []
                            }
                        )

                        similarity = float(result["similarity"])

                        if similarity > candidate["name_similarity"]:
                            candidate["name_similarity"] = similarity
                            candidate["embedding_matched_name"] = (
                                result["name_text"]
                            )

                        if "name_embedding" not in candidate["match_sources"]:
                            candidate["match_sources"].append(
                                "name_embedding"
                            )

                    # 4c. Merge full-document embedding results.
                    for result in document_candidates:

                        entity_id = result["entity_id"]

                        candidate = candidates_by_id.setdefault(
                            entity_id,
                            {
                                "entry_id": entity_id,
                                "name_score": 0.0,
                                "name_similarity": 0.0,
                                "document_similarity": 0.0,
                                "embedding_matched_name": None,
                                "match_sources": []
                            }
                        )

                        similarity = float(result["similarity"])

                        candidate["document_similarity"] = max(
                            candidate["document_similarity"],
                            similarity
                        )

                        if (
                            "document_embedding"
                            not in candidate["match_sources"]
                        ):
                            candidate["match_sources"].append(
                                "document_embedding"
                            )

                    # 5. Rank the merged candidates and select the top candidates.
                    candidates = list(candidates_by_id.values())

                    ranking_service = CandidateRankingService()

                    ranking_start = perf_counter()

                    candidates = ranking_service.rank_candidates(
                        candidates=candidates
                    )

                    logger.info(
                        "Hybrid candidate ranking completed. "
                        "Candidates received: %d | Candidates selected: %d | "
                        "Duration: %.4fs",
                        len(candidates_by_id),
                        len(candidates),
                        perf_counter() - ranking_start,
                    )

                    # Rebuild the map using only selected candidates.
                    candidates_by_id = {
                        candidate["entry_id"]: candidate
                        for candidate in candidates
                    }

                    # 6. Fetch metadata for semantic-only candidates.
                    semantic_only_ids = [
                        entity_id
                        for entity_id, candidate
                        in candidates_by_id.items()
                        if "listed_name" not in candidate
                    ]

                    if semantic_only_ids:

                        metadata_start = perf_counter()

                        cursor.execute(
                            self.CANDIDATE_DETAILS_SQL,
                            (dataset_id, semantic_only_ids)
                        )

                        metadata_rows = cursor.fetchall()

                        for metadata in metadata_rows:

                            entity_id = metadata["entry_id"]

                            if entity_id in candidates_by_id:
                                candidates_by_id[entity_id].update(
                                    dict(metadata)
                                )

                        logger.info(
                            "Semantic candidate metadata retrieval completed. "
                            "Candidates requested: %d | Rows retrieved: %d | "
                            "Duration: %.4fs",
                            len(semantic_only_ids),
                            len(metadata_rows),
                            perf_counter() - metadata_start,
                        )

                    # 7. Fetch attributes for the selected candidates.
                    candidates = list(candidates_by_id.values())

                    attributes_by_entity = (
                        self._fetch_candidate_attributes(
                            cursor,
                            dataset_id,
                            candidates
                        )
                    )

                    # 8. Enrich the final candidate records.
                    enriched_candidates = []

                    for candidate in candidates:

                        entity_id = candidate["entry_id"]

                        candidate["name_score"] = round(
                            float(candidate.get("name_score") or 0.0),
                            2
                        )

                        candidate["name_similarity"] = round(
                            float(candidate.get("name_similarity") or 0.0),
                            4
                        )

                        candidate["document_similarity"] = round(
                            float(
                                candidate.get("document_similarity") or 0.0
                            ),
                            4
                        )

                        candidate["attributes"] = (
                            attributes_by_entity.get(
                                entity_id,
                                self._empty_attributes()
                            )
                        )

                        logger.debug(
                            "Candidate ready for assessment: id=%s, type=%s, "
                            "fuzzy=%s, name_similarity=%s, document_similarity=%s",
                            entity_id,
                            candidate.get("entity_type"),
                            candidate.get("name_score"),
                            candidate.get("name_similarity"),
                            candidate.get("document_similarity"),
                        )

                        enriched_candidates.append(candidate)

                    logger.info(
                        "PostgreSQL hybrid watchlist search completed. "
                        "Candidates returned: %d | Total duration: %.4fs",
                        len(enriched_candidates),
                        perf_counter() - search_start,
                    )

                    return {
                        "source": "postgres",
                        "dataset_id": dataset_id,
                        "data_as_of": (
                            data_as_of.isoformat()
                            if data_as_of
                            else None
                        ),
                        "candidates": enriched_candidates
                    }

        except NoLoadedDatasetError:
            logger.warning(
                "PostgreSQL screening skipped: no loaded dataset. "
                "Duration: %.4fs",
                perf_counter() - search_start,
            )
            raise

        except (OperationalError, InterfaceError) as exc:
            logger.exception(
                "PostgreSQL connection error during screening. "
                "Duration: %.4fs",
                perf_counter() - search_start,
            )

            raise DatabaseUnavailableError(
                "PostgreSQL is currently unavailable"
            ) from exc

        except Exception:
            logger.exception(
                "PostgreSQL watchlist search failed. Duration: %.4fs",
                perf_counter() - search_start,
            )
            raise
