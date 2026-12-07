"""llmclient.py LLM client factory. Live Claude when ANTHROPIC_API_KEY is set, else a scripted stand-in."""
import json
import logging
from types import SimpleNamespace

from langchain_ollama import ChatOllama

from app.infrastructure.config import config

logger = logging.getLogger(__name__)

class FakeClaude:
    """DEMO MODE stand-in. Mimics the API response shape so the whole flow runs.
    Its 'reasoning' is a simple rule, NOT an LLM."""

    def __init__(self):
        self.messages = self

    def create(self, model, max_tokens, system, tools, messages):
        last = messages[-1]
        if isinstance(last["content"], str):  # turn 1 -> request the tool
            party = json.loads(last["content"])
            block = SimpleNamespace(
                type="tool_use", id="demo_tool_1", name="search_watchlist",
                input={"name": party["name"], "country": party.get("country", "")},
            )
            return SimpleNamespace(content=[block], stop_reason="tool_use")

        results = json.loads(last["content"][0]["content"])  # turn 2 -> decide
        top = results[0] if results else None
        if top and top["name_score"] >= 90 and top["country_matches"]:
            decision, why = "LIKELY_MATCH", "High name similarity and country agrees."
        elif top and top["name_score"] >= 75:
            decision, why = "POTENTIAL_MATCH", "Similar name but other attributes differ or are weak."
        else:
            decision, why = "CLEAR", "No candidate is a plausible match."
        text = json.dumps({"decision": decision,
                           "entry_ids": [top["entry_id"]] if top else [],
                           "reason": why})
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)],
                               stop_reason="end_turn")


# def get_client():
#     """Returns (client, mode). mode is 'LIVE' or 'DEMO'."""
#     if os.getenv("ANTHROPIC_API_KEY"):
#         importer anthropic  # imported only when needed
#         return anthropic.Anthropic(), "LIVE"
#     return FakeClaude(), "DEMO"

def log_ollama_metrics(response):
    try:
        if not response.request.url.path.endswith("/api/chat"):
            return

        response.read()

        # Ollama may return newline-delimited JSON.
        lines = response.text.strip().splitlines()

        if not lines:
            return

        data = json.loads(lines[-1])

        prompt_tokens = data.get("prompt_eval_count", 0)
        prompt_duration = data.get("prompt_eval_duration", 0)
        generated_tokens = data.get("eval_count", 0)
        generation_duration = data.get("eval_duration", 0)
        total_duration = data.get("total_duration", 0)
        load_duration = data.get("load_duration", 0)

        prompt_seconds = prompt_duration / 1e9
        generation_seconds = generation_duration / 1e9

        tokens_per_second = (
            generated_tokens / generation_seconds
            if generation_seconds > 0 else 0
        )

        logger.info(
            "Ollama Metrics | Model: %s | "
            "Prompt tokens: %d | Prompt eval: %.2fs | "
            "Generated tokens: %d | Generation: %.2fs | "
            "Tokens/sec: %.2f | Load: %.2fs | Total: %.2fs",
            data.get("model", "unknown"),
            prompt_tokens,
            prompt_seconds,
            generated_tokens,
            generation_seconds,
            tokens_per_second,
            load_duration / 1e9,
            total_duration / 1e9
        )

    except Exception:
        logger.exception("Failed to capture Ollama metrics")

def get_client(provider: str = "OLLAMA"):
    logger.info(
        "Initializing Ollama client. Model: %s",
        config.MODEL,
    )
    if provider.upper() == "OLLAMA":
        # client = Client(host=config.OLLAMA_BASE_URL)
        client = ChatOllama(
            model=config.MODEL,
            base_url=config.OLLAMA_BASE_URL,
            temperature=0
        )
        # client = ChatOllama(
        #     model=config.MODEL,
        #     temperature=0,
        #     client_kwargs={
        #         "event_hooks": {
        #             "response": [log_ollama_metrics]
        #         }
        #     }
        # )
        return client, "OLLAMA"

    elif provider.upper() == "DEMO":
        # We can add a provider-neutral FakeLLM here later.
        #return FakeClaude(), "DEMO"
        raise NotImplementedError("DEMO mode is not implemented yet.")

    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")

def describe_mode(mode: str) -> str:
    if mode == "OLLAMA":
        return f"[OLLAMA MODE] model={config.MODEL}"
    return f"[LIVE MODE] model={config.MODEL}" if mode == "LIVE" else "[DEMO MODE] scripted stand-in, not an LLM"
