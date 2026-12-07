
import json
import time

from app.infrastructure.config import config
from app.infrastructure.agent.agent import SYSTEM
from app.infrastructure.agent.llm_client import get_client

def main():
    client, mode = get_client()

    party = {
        "role": "BENEFICIARY",
        "name": "Severnaya Zvezda Trading",
        "country": "Kazakhstan",
        "type": "entity"
    }

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": json.dumps(party)}
    ]

    print(f"Mode: {mode}", flush=True)
    print(f"Model: {config.MODEL}", flush=True)
    print("Calling Ollama WITHOUT tools...", flush=True)

    start = time.perf_counter()

    response = client.chat(
        model=config.MODEL,
        messages=messages,
        options={"temperature": 0}
    )

    elapsed = time.perf_counter() - start

    print(f"Response received in {elapsed:.2f} seconds", flush=True)
    print(response["message"]["content"], flush=True)


if __name__ == "__main__":
    main()
