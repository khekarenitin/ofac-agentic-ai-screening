# OFAC Screening POC — Architecture Overview

> **Source baseline:** `ofac-agent-service.zip`, uploaded 2026-12-04. This document describes the code in that archive, not an intended future design. The application is an educational POC, not a production sanctions-compliance platform.

## 1. System summary

The POC accepts a payment containing one or more parties. `ScreeningService.submit_payment()` validates the payment, checks for an existing case by `payment_id`, and invokes a compiled LangGraph workflow. LangGraph fans out one screening task per party using `Send`; the tasks run independently and their results are reassembled in input order. The payment decision is the most severe party decision (`CLEAR` < `POTENTIAL_MATCH` < `LIKELY_MATCH`). `CLEAR` becomes case status `CLEARED`; every non-clear decision becomes `PENDING_REVIEW` (the payment is held). Cases and audit events are persisted in JSON files.

## 2. Logical component architecture

```mermaid
flowchart TB
    subgraph EntryPoints[Entry points]
      CLI[demo_cli.py]
      API[FastAPI app.interfaces.api]
      Studio[LangGraph Studio adapter]
      Java[Java sample client]
    end
    subgraph Application[Application layer]
      Service[ScreeningService]
      Graph[LangGraph payment graph]
      Review[Review rules]
      CaseStore[JSON CaseStore]
      Audit[JSONL AuditLog]
    end
    subgraph Domain[Domain layer]
      Decision[Decision and CaseStatus]
      Comparator[Attribute comparator]
      Ranking[Candidate ranking]
      Port[WatchlistProvider port]
      OFACModels[OFAC domain models]
    end
    subgraph Infrastructure[Infrastructure layer]
      Agent[LangChain agent + ChatOllama]
      MCPClient[LangChain MCPAdapter client]
      MCPServer[FastMCP server]
      Factory[Watchlist factory]
      PGProvider[PostgresWatchlistProvider]
      CSVProvider[CsvWatchlistProvider]
      Retrieval[Embedding retrieval service]
      Importer[SDN XML import + embedding generation]
      Repositories[PostgreSQL repositories]
      DB[(PostgreSQL: OFAC schema + pgvector)]
      Ollama[(Ollama chat + embedding models)]
    end
    Java --> API
    CLI --> Service
    API --> Service
    Studio --> Graph
    Service --> Graph
    Graph --> Agent
    Agent --> MCPClient
    MCPClient --> MCPServer
    MCPServer --> Factory
    Factory --> PGProvider
    Factory --> CSVProvider
    PGProvider --> Ranking
    PGProvider --> Retrieval
    Retrieval --> Ollama
    PGProvider --> DB
    MCPServer --> DB
    Importer --> Repositories
    Importer --> Ollama
    Repositories --> DB
    Agent --> Comparator
    Graph --> Decision
    Service --> CaseStore
    Service --> Audit
    Service --> Review
    Review --> Decision
    Port -. implemented by .-> PGProvider
    Port -. implemented by .-> CSVProvider
```

The FastAPI entry point is present, but its current `/screen` handler does not correctly invoke the asynchronous screening service (see **Known implementation gaps**). The working end-to-end CLI explicitly starts an MCP subprocess and passes the discovered `search_watchlist` tool to the service.

## 3. Screening flow

1. Validate `payment_id`, non-empty `parties`, and party names.
2. If a case already exists for the same `payment_id`, return it (idempotency).
3. Build/reuse the LangGraph graph for the supplied MCP tool.
4. Graph dispatches each party with `Send("screen_party", ...)`.
5. For each party, the LangChain agent calls `search_watchlist`; the MCP tool reaches the FastMCP server and watchlist factory.
6. PostgreSQL provider searches the latest `LOADED` dataset using trigram/fuzzy name matching, name/alias embeddings, and full-document embeddings. Candidate sets are merged by entity ID.
7. Candidate ranking uses `max(fuzzy name score, name embedding similarity)` as name relevance; document similarity is a secondary sort key. Candidates below 0.75 name relevance are filtered out.
8. Candidate attributes are loaded and deterministic comparisons are added for type, date of birth, place of birth, nationality and citizenship.
9. The LLM returns a structured recommendation. Deterministic attribute recommendations are then applied, followed by independent fail-safe guardrails.
10. Graph aggregates party decisions using `worst()` and returns results in original party order.
11. Service maps `CLEAR` to `CLEARED`; `POTENTIAL_MATCH` and `LIKELY_MATCH` to `PENDING_REVIEW`. It saves the case and writes a `SCREENING` audit event.
12. Human review is a separate application operation, not a LangGraph interrupt. Approve, reject or escalate changes the case status and appends a `REVIEW` audit event.

## 4. Decision and status vocabulary

| Layer | Values | Meaning |
|---|---|---|
| Party/payment screening decision | `CLEAR`, `POTENTIAL_MATCH`, `LIKELY_MATCH` | Screening result; payment result is the most severe party result. |
| Initial case status | `CLEARED`, `PENDING_REVIEW` | `CLEARED` may proceed; `PENDING_REVIEW` means hold pending human review. |
| Review action | `APPROVE`, `REJECT`, `ESCALATE` | Human action submitted against a pending case. |
| Post-review case status | `RELEASED`, `REJECTED`, `ESCALATED` | Result of the review action. An escalated case requires a different reviewer to decide. |

`LIKELY_MATCH` cannot be approved directly from `PENDING_REVIEW`; it must first be escalated. A second, different reviewer must then decide. Reasons must meet the configured minimum length.

## 5. Hybrid retrieval details

- **Fuzzy/trigram:** SQL uses `ofac.similarity(...)` and the trigram `%` operator against `ofac.ofac_name_translation.formatted_full_name`.
- **Name/alias semantic retrieval:** `EntityRetrievalService.search_similar_names()` searches `ofac.ofac_entity_name_embedding` using vector cosine distance (`<=>`).
- **Full-document semantic retrieval:** `search_similar_entities()` searches `ofac.ofac_entity_embedding` using vector cosine distance.
- **Merge:** all three retrieval outputs are merged by `entity_id`; source labels are retained (`fuzzy`, `name_embedding`, `document_embedding`).
- **Ranking:** relevance is the stronger of fuzzy name score (normalized to 0–1) and name embedding similarity. Document similarity is a tie-breaker, not a component of the relevance threshold. Threshold is `0.75`.
- **Enrichment:** selected candidates receive entity metadata and attributes for DOB, place of birth, nationality and citizenship.

The provider asks each retrieval path for up to `top_n` results (default 3), then merges and filters the combined set. It does not impose a final top-3 cap after merging.

## 6. Deterministic attribute assessment and model boundary

`assess_candidate()` compares:
- entity/party type;
- date of birth, including approximate/ranged-date handling;
- place of birth;
- nationality;
- citizenship.

Missing information is `UNKNOWN`. A candidate is recommended `LIKELY_MATCH` when best name evidence is at least 0.90, at least two attributes match, and none mismatch. Strong name evidence without that confirmation becomes `POTENTIAL_MATCH`; moderate name evidence (at least 0.75) with no mismatch also becomes `POTENTIAL_MATCH`; otherwise it is `CLEAR`. `apply_attribute_recommendation()` takes the strongest recommendation across candidates.

The LLM receives the party and retrieved candidates and returns a structured `ScreeningDecision`. It is not the final payment authority. `_apply_guardrails()` validates the decision and search response, prevents unsupported automatic clearance, reconciles entry IDs against tool output, and forces review for high fuzzy name scores. Any exception in party screening becomes `POTENTIAL_MATCH`.

**Important distinction:** although the retrieval SQL also returns listed-country values and a country comparison flag, the deterministic `assess_candidate()` comparison set does not include country. Do not draw country as one of the five deterministic comparator fields. The model prompt discusses country, but the implementation's deterministic comparator does not compare it.

## 7. OFAC data ingestion and storage

`SdnImportService.import_file()` creates a dataset record, parses/imports reference values and feature types, parses SDN XML records, maps and inserts entities in batches, flushes relationships, generates full-document embeddings, generates name/alias embeddings, and marks the dataset `LOADED`. On failure it attempts to mark the dataset `FAILED`.

PostgreSQL is used for the OFAC relational data, trigram search and vector embeddings. The connection manager uses a psycopg connection pool and registers the pgvector adapter. The source archive contains repository code and SQL query definitions, but no database DDL/migration scripts; therefore the conceptual data-model diagram is not a verified physical ERD and this document does not assert exact physical constraints or indexes beyond those evidenced by the code.

## 8. Human review and persistence

Human review is implemented in `ScreeningService.review()` and `apply_review()`. The case store is a JSON file (`CaseStore`), protected by an in-process reentrant lock and written using a temporary file plus atomic replacement. The audit log is append-only JSON Lines. Screening audit events include payment ID, model, overall decision, status and party results; review events include reviewer, action, reason and new status.

## 9. Interfaces and runtime

- **CLI:** `demo_cli.py` opens the PostgreSQL pool (or configures CSV), creates the LLM client and service, starts an MCP subprocess through `StdioTransport`/`MCPAdapter`, discovers `search_watchlist`, and passes it to `submit_payment()`.
- **FastAPI:** exposes `/health`, `/screen`, `/cases`, `/cases/{case_id}`, `/cases/{case_id}/review`, and `/cases/{case_id}/audit`.
- **MCP:** FastMCP exposes the `search_watchlist(name, country)` tool. Its lifespan opens/closes the PostgreSQL pool.
- **LangGraph Studio:** `studio_graph.py` exports the graph. Its `StudioWatchlistTool` creates an MCP stdio adapter when invoked.
- **Java:** `java/PaymentScreeningClient.java` is a sample HTTP client for the API.
- **LLM/embeddings:** `ChatOllama` is configured with `OLLAMA_MODEL` (default `llama3.2:1b`); embedding generation uses `nomic-embed-text:latest`.

## 10. Known implementation gaps / caveats from this archive

1. **FastAPI `/screen` is not wired to the service contract.** It calls `service.submit_payment(data)` without the required `mcp_tool` argument and does not `await` the async method. The API module also does not create the MCP adapter used by the CLI. Therefore the documented HTTP screening path is not currently end-to-end functional as written.
2. **LangGraph checkpointing is absent.** `builder.compile()` is called without a checkpointer. A `thread_id` is passed in invocation config, but that alone does not persist graph state or enable resume.
3. **Human review is outside LangGraph.** There is no `HumanInTheLoopMiddleware`, graph interrupt, or resume command in the inspected source. Review is a separate synchronous service method operating on a saved case.
4. **Case and audit persistence are local files.** OFAC reference data is in PostgreSQL, but case state and audit events are not stored in PostgreSQL.
5. **No authentication/authorization is visible** on the HTTP endpoints or reviewer identity field. `reviewer` is supplied in the request body.
6. **DEMO mode is inconsistent/inactive in the current path.** `get_client()` supports only `OLLAMA` and raises `NotImplementedError` for `DEMO`; the CLI calls `get_client()` without a provider override. A legacy demo loop remains in `agent.py`, but is not the configured default execution path.
7. **README is stale.** It describes a Claude/FakeClaude mode, says LangGraph is future work, and describes a CSV/fictional-watchlist scope that no longer matches the current PostgreSQL/LangGraph implementation.
8. **No schema DDL is included in the ZIP.** The relational model and queried fields can be described, but exact database constraints and deployment topology cannot be proven from this archive alone.
9. **No production deployment artifacts are included** (for example, Dockerfile/compose or Kubernetes manifests). Deployment diagram is therefore logical, not a verified infrastructure deployment.
10. **Country comparison is not part of deterministic attribute assessment**, despite country fields being present in the retrieval output and prompts.

## 11. Source map

| Concern | Main source files |
|---|---|
| Payment orchestration | `app/application/screening/service.py`, `graph.py` |
| Party agent and guardrails | `app/infrastructure/agent/agent.py`, `prompts.py` |
| Retrieval and candidate ranking | `app/infrastructure/watchlist/postgres_watchlist_provider.py`, `app/infrastructure/importer/embeddings/entity_retrieval_service.py`, `app/domain/screening/candidate_ranking_service.py` |
| Attribute comparison | `app/domain/screening/attribute_comparator.py` |
| Decisions and statuses | `app/domain/screening/models.py` |
| Human review | `app/application/screening/review.py`, `service.py` |
| Case/audit storage | `app/application/screening/case_store.py`, `audit.py` |
| OFAC import | `app/infrastructure/importer/import_service.py`, `app/infrastructure/mapper/sdn_xml_mapper.py`, parser and repositories |
| MCP | `app/interfaces/mcp/server.py`, `app/infrastructure/watchlist/watchlist_factory.py` |
| HTTP API | `app/interfaces/api.py` |
| CLI runtime wiring | `demo_cli.py` |
| Studio export | `app/interfaces/studio_graph.py`, `langgraph.json` |
| Evaluation | `eval/runner.py`, `eval/dataset.json` |

## 12. Diagram index

- [System context](diagrams/01-system-context.mmd)
- [Logical component architecture](diagrams/02-component-architecture.mmd)
- [Payment screening sequence](diagrams/03-payment-screening-sequence.mmd)
- [Party agent and retrieval sequence](diagrams/04-party-agent-retrieval-sequence.mmd)
- [OFAC import and embedding sequence](diagrams/05-ofac-import-sequence.mmd)
- [Human review sequence](diagrams/06-human-review-sequence.mmd)
- [Decision and case lifecycle](diagrams/07-decision-case-state.mmd)
- [Logical deployment view](diagrams/08-logical-deployment.mmd)
- [Conceptual data model](diagrams/09-conceptual-data-model.mmd)

All diagrams are Mermaid source and can be edited in a Mermaid-compatible Markdown viewer or IDE plugin.
