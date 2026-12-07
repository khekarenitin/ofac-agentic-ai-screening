# Sanctions Screening Agent Service (Prototype)

A modular demo of an **agentic sanctions-screening workflow** with a **human review step**, exposed as an HTTP API that a payment system (for example Java) can call.

> **Scope:** educational prototype. Name-only matching against a small **fictional** watchlist.
> It is **not** a production OFAC compliance system and does **not** detect fraud.

## The flow

```
Payment system (Java)
   |  POST /screen  (payment + parties)
   v
Screening service
   |-- for each party: agent loop (LLM + search_watchlist tool) + guardrails
   |-- overall result = most severe party result
   |
   +-- CLEAR  --------> status CLEARED          --> payment proceeds
   |
   +-- not CLEAR -----> status PENDING_REVIEW   --> payment is ON HOLD
                              |
                    Review UI shows the queue (GET /cases?status=PENDING_REVIEW)
                              |
              Reviewer clicks Approve / Reject / Escalate
                              |  POST /cases/{id}/review
                              v
                 RELEASED  |  REJECTED  |  ESCALATED (second reviewer)

Every screening and every review is written to the audit trail.
```

The payment is not blocked by a running thread. It is **held as saved state** (`PENDING_REVIEW`) until the reviewer's action arrives.

## Project structure

```text
app/
├── interfaces/             # FastAPI and MCP adapters
├── application/            # Screening use cases and orchestration
│   └── screening/          # ScreeningService, case lifecycle, review, audit
├── domain/                 # Domain models, screening rules and ports
│   ├── models/             # OFAC entities and value models
│   └── screening/          # Decisions, comparator, ranking, provider port
└── infrastructure/        # Frameworks, persistence and external integrations
    ├── agent/              # LangChain/Ollama agent integration
    ├── config/             # Application configuration
    ├── database/           # PostgreSQL connection and health
    ├── importer/           # SDN import and embedding pipelines
    ├── mapper/             # SDN-to-domain mapping
    ├── repository/         # PostgreSQL repositories
    ├── utils/              # Infrastructure utilities
    └── watchlist/          # CSV/PostgreSQL watchlist adapters

demo_cli.py                # CLI entry point
tests/                      # Existing test suite
```

The restructuring changes package locations and imports; screening algorithms, matching thresholds, persistence formats, and agent behaviour are intentionally unchanged. LangGraph integration and extracting MCP into a separate project are later milestones.

## 1. Quickest start: terminal demo (no installs)

Needs only Python 3.9+.

```bash
python demo_cli.py
```

It screens 3 sample payments, shows the review queue, performs reviewer actions (including ones that are **blocked** by the rules), and prints the audit trail. In PyCharm, right-click `demo_cli.py` and choose Run.

Run the tests:

```bash
python -m unittest discover -s tests -v
```

## 2. Run the API

```bash
pip install fastapi uvicorn
uvicorn app.interfaces.api:app --reload
```

Open **http://127.0.0.1:8000/docs**. This is an interactive page where you can try every endpoint without writing any code.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/screen` | Screen a payment. Returns the case and its status |
| GET | `/cases?status=PENDING_REVIEW` | Review queue |
| GET | `/cases/{case_id}` | One case |
| POST | `/cases/{case_id}/review` | Reviewer action: APPROVE, REJECT or ESCALATE |
| GET | `/cases/{case_id}/audit` | Audit trail for the case |
| GET | `/health` | Service status and mode (DEMO or LIVE) |

Example request body for `POST /screen`:

```json
{
  "payment_id": "PAY-2001",
  "amount": 98000,
  "currency": "USD",
  "parties": [
    {"role": "SENDER", "name": "Global Imports Inc", "country": "USA", "type": "entity"},
    {"role": "BENEFICIARY", "name": "Victor Petrenko", "country": "Russia", "type": "individual"}
  ]
}
```

Example body for `POST /cases/{case_id}/review`:

```json
{"action": "ESCALATE", "reviewer": "alice", "reason": "High score and country agrees; second look needed."}
```

## 3. Call it from Java

See `java/PaymentScreeningClient.java` (Java 11+, no libraries). It shows `screen`, `review` and `audit` calls. In real code, parse the JSON with Jackson or Gson and read the `status` field:

- `CLEARED` -> release the payment.
- `PENDING_REVIEW` -> save the payment as on hold; it now shows in the review queue.

## 4. Live mode (real Claude)

Without a key the service runs in **DEMO mode**: a scripted stand-in with simple rules, **not an LLM**. To use real Claude:

```bash
pip install anthropic
```

Then set the key before starting:

- PyCharm: Run -> Edit Configurations -> Environment variables -> `ANTHROPIC_API_KEY=your_key`
- Windows Command Prompt: `set ANTHROPIC_API_KEY=your_key`
- Windows PowerShell: `$env:ANTHROPIC_API_KEY="your_key"`
- Mac/Linux: `export ANTHROPIC_API_KEY=your_key`

The startup line shows `[LIVE MODE]`. Use `CLAUDE_MODEL` to choose a model. The API is billed separately from the Claude chat app. Never commit your key.

## Design decisions

- **Matching is code, reasoning is the LLM.** Matching is repeatable and explainable; the LLM judges ambiguous candidates.
- **Guardrails live outside the model** (`agent.py`). The LLM cannot return CLEAR if any candidate scores 90 or higher, or if it never searched the watchlist. Any API or parsing failure becomes POTENTIAL_MATCH. The system fails safe, never open.
- **Humans decide.** The agent only recommends. A reason is required for every review action.
- **Four-eyes control** (`review.py`). A LIKELY_MATCH cannot be approved directly. It must be escalated, and a different reviewer must decide an escalated case.
- **Idempotent screening.** Resubmitting the same `payment_id` returns the existing case, so retries never create duplicate holds.
- **Audit trail.** Every screening (with tool calls and candidates) and every review (who, what, why, when) is appended to `audit_log.jsonl`.

## Known limitations

- Tiny fictional watchlist, not the real OFAC SDN list.
- Name matching only: no date of birth, ID or address matching, and no transliteration handling.
- Accuracy is not measured (no evaluation set for false positives or negatives).
- In DEMO mode the decision is rule-based, not an LLM.
- JSON-file storage, no authentication or authorization, no concurrency control beyond a lock. Not production ready.
- No fraud detection.

## Next steps

1. Load the real OFAC SDN list (join the SDN, ALT and ADD files from OFAC's Sanctions List Service).
2. Use date of birth and country to rank matches.
3. Build a labelled test set and report accuracy.
4. Replace the JSON store with a database, and add authentication and reviewer roles.
5. Expose `search_watchlist` as an MCP server.
6. Add time limits and alerts for cases pending too long.

## Disclaimer

For learning and demonstration only. Not legal or compliance advice. Do not use it to make real screening decisions.
