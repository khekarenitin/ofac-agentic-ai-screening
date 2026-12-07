# OFAC Agentic AI Screening Platform

An enterprise-oriented **Agentic AI sanctions screening proof of concept (POC)** demonstrating how LLM-powered agents, deterministic business rules, Retrieval-Augmented Generation (RAG), Model Context Protocol (MCP), and human review can work together in a financial transaction screening workflow.

The solution uses **LangGraph for agent orchestration**, **FastAPI for service integration**, and **PostgreSQL with pgvector for persistent storage and semantic retrieval**.

> **Project scope:** Working, validated technical POC for demonstrating enterprise Agentic AI architecture. It is not a production OFAC compliance system, does not provide legal or compliance advice, and must not be used to make real payment screening decisions.

## 1. Architecture Overview

The application follows a modular, layered architecture with a clear separation between agent orchestration, business rules, domain logic, and infrastructure.

### High-level screening workflow

```text
                 Payment System
                       |
                       v
                  FastAPI API
                       |
                       v
                Screening Service
                       |
                       v
                 LangGraph Agent
                       |
             +---------+---------+
             |                   |
             v                   v
       Sender Screening    Beneficiary Screening
             |                   |
             v                   v
        MCP Watchlist       MCP Watchlist
           Search               Search
             |                   |
             +---------+---------+
                       |
                       v
              Candidate Retrieval
                       |
             +---------+---------+
             |                   |
             v                   v
        Fuzzy Matching       RAG Retrieval
             |                   |
             +---------+---------+
                       |
                       v
             Attribute Comparison
                       |
                       v
             LLM Recommendation
                       |
                       v
             Deterministic Guardrails
                       |
                       v
               Final Case Outcome
                       |
             +---------+---------+
             |                   |
             v                   v
          CLEARED           PENDING_REVIEW
             |                   |
             v                   v
       Eligible for          Human Review
         Release                 |
                                 v
                        APPROVE / REJECT /
                            ESCALATE
```

The sender and beneficiary screening branches are independently orchestrated through LangGraph.

**Important architectural principle:** The LLM is a recommendation engine, not the final compliance decision-maker. Deterministic Python business rules and attribute comparison enforce the final screening outcome.

## 2. Technology Stack

| Category | Technology |
|---|---|
| Programming language | Python |
| API framework | FastAPI |
| Agent orchestration | LangGraph |
| LLM integration | LangChain |
| Local model runtime | Ollama |
| Screening model | Llama 3.2 1B |
| Embedding model | nomic-embed-text |
| Agent-to-tool integration | MCP |
| Vector database | PostgreSQL with pgvector |
| Database access | Psycopg / connection pooling |
| Retrieval | Fuzzy matching + semantic retrieval (RAG) |
| Evaluation | LangSmith |
| Testing | pytest |
| Java integration example | Java HTTP client |

## 3. Key Capabilities

### 3.1 Agentic AI orchestration

- LangGraph-based screening workflow.
- Parallel sender and beneficiary screening.
- Agent-driven candidate investigation using MCP tools.
- Controlled agent execution with bounded processing steps.
- Structured screening recommendations.
- Separation of orchestration and deterministic business logic.

### 3.2 Model Context Protocol (MCP)

The application integrates MCP to expose watchlist search functionality to the screening agent.

- MCP-based `search_watchlist` tool.
- Agent-to-tool communication.
- Database-backed candidate retrieval.
- Separation between agent reasoning and watchlist access.
- MCP integration maintained within the existing application.

### 3.3 Hybrid matching and RAG

The solution combines traditional matching techniques with semantic retrieval.

- Fuzzy name matching.
- PostgreSQL trigram-based name retrieval.
- Semantic retrieval using vector embeddings.
- PostgreSQL pgvector for embedding storage and similarity search.
- Attribute comparison using available entity information.
- Candidate ranking and screening recommendations.

RAG complements traditional matching; it does not replace deterministic matching or business rules.

### 3.4 Deterministic compliance guardrails

The LLM does not independently determine whether a payment should be released.

- Python business rules enforce screening constraints.
- Candidate scores and attribute comparisons influence the final outcome.
- Model recommendations are validated before acceptance.
- Invalid model responses and technical failures are handled safely.
- Uncertain screening outcomes remain subject to review.

**Fail-safe principle:** A model or retrieval failure must never automatically result in a payment being cleared.

### 3.5 Persistence and data management

PostgreSQL serves as the authoritative persistence layer.

- OFAC entity and name information.
- Entity addresses and available attributes.
- Screening cases and payment information.
- Audit information.
- Vector embeddings for semantic retrieval.
- Connection pooling and database health management.

The project includes an OFAC SDN data import pipeline.

### 3.6 Human-in-the-loop review

Screening outcomes can enter a review workflow rather than being automatically released.

- Pending review cases.
- Reviewer approval and rejection.
- Escalation workflows.
- Controlled review transitions.
- Auditability of screening and reviewer actions.

### 3.7 API integration

FastAPI exposes the screening functionality to external applications.

The project also contains a Java HTTP client example demonstrating how a Java-based payment application can interact with the screening service.

## 4. Project Structure

```text
ofac-agentic-ai-screening/
│
├── app/
│   ├── interfaces/          # FastAPI and MCP interfaces
│   ├── application/         # Application services and workflows
│   ├── domain/              # Domain models and business rules
│   └── infrastructure/      # Database, agents, importers and adapters
│
├── tests/                   # Automated test suite
├── eval/                    # Model evaluation assets
├── docs/                    # Architecture documentation
│   └── diagrams/            # Mermaid architecture and sequence diagrams
│
├── java/                    # Java integration example
│
├── demo_cli.py              # CLI entry point
├── langgraph.json           # LangGraph configuration
├── pyproject.toml           # Project and dependency configuration
├── requirements.txt         # Python dependencies
├── pytest.ini               # Test configuration
└── README.md
```

## 5. Prerequisites

- Python 3.12
- PostgreSQL with pgvector support
- Ollama
- Llama 3.2 1B model
- nomic-embed-text embedding model

The application requires database configuration and the required models to be available before running the full screening workflow.

## 6. Running the Application

### 6.1 Set up the Python environment

```bash
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 6.2 Configure Ollama

Ensure Ollama is installed and running.

Pull the required models:

```bash
ollama pull llama3.2:1b
ollama pull nomic-embed-text
```

### 6.3 Configure PostgreSQL

Configure the PostgreSQL connection details using the application's environment configuration.

Ensure the required database, schema, pgvector extension and imported OFAC data are available.

Do not commit local credentials or environment files.

### 6.4 Start the API

```bash
uvicorn app.interfaces.api:app --reload
```

Open the interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

The API documentation provides an interface to explore and invoke the available endpoints.

### 6.5 Run the CLI demonstration

```bash
python demo_cli.py
```

The CLI provides a demonstration of the screening workflow and its case-handling behaviour.

### 6.6 Run automated tests

```bash
pytest -v
```

## 7. Java Integration

The `java/` directory contains a Java HTTP client example.

It demonstrates how a Java-based payment application can communicate with the Python screening service.

This illustrates a polyglot enterprise architecture in which:

- Java/Spring Boot handles the existing payment application.
- Python/FastAPI hosts the Agentic AI screening service.
- REST APIs provide the integration boundary.
- PostgreSQL maintains screening and compliance-related data.

## 8. Evaluation and Observability

The project incorporates model evaluation and application testing as part of the development lifecycle.

- LangSmith-based evaluation.
- Automated pytest test suite.
- Screening workflow validation.
- Structured model output validation.
- Agent execution diagnostics.
- Application and database logging.

Model recommendations and final business decisions are treated as separate evaluation concerns.

## 9. Architectural Design Principles

The solution follows several important enterprise architecture principles.

**Separation of concerns**

Agent orchestration, business rules, domain logic and infrastructure are independently organized.

**LLM as a recommender**

The model assists with candidate analysis, while
