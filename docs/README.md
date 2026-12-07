# OFAC POC documentation pack

Start with [Architecture Overview](architecture.md). It is based on a direct inspection of the uploaded `ofac-agent-service.zip` archive.

## Diagrams

The `diagrams/` directory contains editable Mermaid source:

1. `01-system-context.mmd` — actors and external systems.
2. `02-component-architecture.mmd` — code layers and dependencies.
3. `03-payment-screening-sequence.mmd` — payment fan-out, aggregation and case creation.
4. `04-party-agent-retrieval-sequence.mmd` — agent, MCP, hybrid retrieval, comparator and model path.
5. `05-ofac-import-sequence.mmd` — XML import and both embedding pipelines.
6. `06-human-review-sequence.mmd` — review rules, case update and audit.
7. `07-decision-case-state.mmd` — screening decisions and case lifecycle.
8. `08-logical-deployment.mmd` — logical runtime topology; not a deployed infrastructure diagram.
9. `09-conceptual-data-model.mmd` — conceptual runtime and OFAC data relationships, not a verified physical ERD.

## Important reading note

The diagrams describe the implementation in the archive. The technical document explicitly calls out incomplete integrations and does not represent the FastAPI `/screen` endpoint, graph checkpointing, or in-graph human-in-the-loop as implemented functionality.
