
import logging
from time import perf_counter

logger = logging.getLogger(__name__)


class CandidateRankingService:

    MIN_RELEVANCE_SCORE = 0.75

    def rank_candidates(
            self,
            candidates: list,
            limit: int | None = None
    ) -> list:

        start_time = perf_counter()

        try:
            if not candidates:
                logger.info("Candidate ranking skipped. No candidates received.")
                return []

            relevant_candidates = []

            for candidate in candidates:
                try:
                    fuzzy_score = (
                            float(candidate.get("name_score") or 0) / 100.0
                    )
                except (TypeError, ValueError):
                    fuzzy_score = 0.0

                try:
                    name_similarity = float(
                        candidate.get("name_similarity") or 0
                    )
                except (TypeError, ValueError):
                    name_similarity = 0.0

                try:
                    document_similarity = float(
                        candidate.get("document_similarity") or 0
                    )
                except (TypeError, ValueError):
                    document_similarity = 0.0

                relevance_score = max(
                    fuzzy_score,
                    name_similarity
                )

                candidate["relevance_score"] = round(
                    relevance_score, 4
                )

                if relevance_score >= self.MIN_RELEVANCE_SCORE:
                    relevant_candidates.append(candidate)

            ranked_candidates = sorted(
                relevant_candidates,
                key=lambda candidate: (
                    -candidate["relevance_score"],
                    -float(candidate.get("document_similarity") or 0),
                    candidate["entry_id"]
                )
            )

            if limit is not None:
                ranked_candidates = ranked_candidates[:limit]

            logger.info(
                "Candidate relevance: received=%d, relevant=%d, "
                "returned=%d, threshold=%.2f",
                len(candidates),
                len(relevant_candidates),
                len(ranked_candidates),
                self.MIN_RELEVANCE_SCORE
            )

            return ranked_candidates

        except Exception:
            logger.exception("Candidate ranking failed")
            raise

        finally:
            logger.info(
                "Candidate ranking execution completed. Duration: %.4fs",
                perf_counter() - start_time
            )