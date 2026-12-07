
import json
import time

from app import config
from app.infrastructure.agent.llm_client import get_client
from app.infrastructure.agent.tools import get_tools, run_tool

def main():
    client, mode = get_client()

    messages = [
        {
            "role": "system",
            "content": (
                "You are a sanctions screening assistant. "
                "You must call search_watchlist for every party."
            )
        },
        {
            "role": "user",
            "content": json.dumps({
                "role": "BENEFICIARY",
                "name": "Severnaya Zvezda Trading",
                "country": "Kazakhstan",
                "type": "entity"
            })
        }
    ]

    tools = get_tools("OLLAMA")

    print("STEP 1: Calling Ollama...", flush=True)

    response = client.chat(
        model=config.MODEL,
        messages=messages,
        tools=tools,
        options={"temperature": 0},
        tool_choice="required"
    )

    assistant_message = response["message"]
    messages.append(assistant_message)

    print("STEP 2: Received assistant response", flush=True)

    tool_calls = assistant_message.get("tool_calls") or []
    if not tool_calls:
        print("Model did not request a tool.")
        print(assistant_message["content"])
        return

    for tool_call in tool_calls:
        function = tool_call["function"]
        arguments = function["arguments"]

        print(f"Executing tool with {arguments}", flush=True)

        output = run_tool(
            function["name"],
            arguments
        )

        messages.append({
            "role": "tool",
            "content": json.dumps(output)
        })

    print("STEP 3: Sending tool result to Ollama...", flush=True)

    start = time.perf_counter()

    response = client.chat(
        model=config.MODEL,
        messages=messages,
        tools=tools,
        options={"temperature": 0}
    )

    elapsed = time.perf_counter() - start

    print(f"STEP 4: Ollama responded in {elapsed:.2f} seconds", flush=True)
    print(response["message"], flush=True)


if __name__ == "__main__":
    main()
