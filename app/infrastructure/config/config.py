""" config.py Central configuration. Everything tunable lives here."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[3]

DATA_DIR = BASE_DIR / "data"

WATCHLIST_PATH = Path(os.getenv("WATCHLIST_PATH", DATA_DIR / "watchlist.csv"))
CASES_PATH = Path(os.getenv("CASES_PATH", DATA_DIR / "cases.json"))
AUDIT_PATH = Path(os.getenv("AUDIT_PATH", DATA_DIR / "audit_log.jsonl"))

#MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
# Ollama configuration
MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:1b")
#MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
EMBEDDING_MODEL =  "nomic-embed-text:latest";

MAX_STEPS = 5               # cap on the agent loop (guardrail)
TOP_N_CANDIDATES = 3        # candidates returned by the watchlist tool

# Deterministic guardrail: the LLM may NOT return CLEAR if any candidate
# scored at or above this (0-100). Rules outside the model protect the decision.
FORCE_REVIEW_SCORE = 90.0

MIN_REASON_LENGTH = 10      # reviewers must justify every decision

# PostgreSQL configuration
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "ofac_db")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres_dev_2026")

# Connection pool
DB_POOL_MIN_SIZE = int(os.getenv("DB_POOL_MIN_SIZE", "2"))
DB_POOL_MAX_SIZE = int(os.getenv("DB_POOL_MAX_SIZE", "10"))
DB_POOL_TIMEOUT = float(os.getenv("DB_POOL_TIMEOUT", "30"))

# Watchlist provider configuration
WATCHLIST_BACKEND = os.getenv("WATCHLIST_BACKEND", "postgres")
WATCHLIST_FALLBACK_TO_CSV = (
    os.getenv("WATCHLIST_FALLBACK_TO_CSV", "true").lower() == "true"
)

DEMO_SCENARIO = os.getenv("DEMO_SCENARIO", "demo_test")

DEMO_PAYMENT_DIR = DATA_DIR / "test_payments"

DEMO_PAYMENT_FILES = {
    "demo_test": DEMO_PAYMENT_DIR / "demo_test.json",
    "postgres_test": DEMO_PAYMENT_DIR / "postgres_test.json"
}