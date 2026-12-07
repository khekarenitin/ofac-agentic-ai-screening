
from app.infrastructure.agent.llm_client import get_client
from app.application.screening.graph import build_payment_screening_graph
from app.interfaces.watchlist_tool import StudioWatchlistTool


# Initialize the same Ollama client used by the application.
client, _ = get_client()

# Expose the existing payment screening graph to Studio.
graph = build_payment_screening_graph(
    client,
    StudioWatchlistTool(),
)
