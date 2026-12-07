
import json
import logging

from pathlib import Path

from langsmith import Client
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

load_dotenv()

def main():
    dataset_path = Path(__file__).parent / "dataset.json"

    with dataset_path.open("r", encoding="utf-8") as file:
        source = json.load(file)

    client = Client()
    dataset_name = source["dataset_name"]

    datasets = list(client.list_datasets(dataset_name=dataset_name))

    if datasets:
        dataset = datasets[0]
        logger.info("Using existing dataset: %s", dataset.name)
    else:
        dataset = client.create_dataset(
            dataset_name=dataset_name,
            description=(
                "Synthetic OFAC screening cases with expected "
                "decisions and verified entity IDs."
            ),
        )
        logger.info("Created dataset: %s", dataset.name)

    existing_examples = list(
        client.list_examples(dataset_id=dataset.id)
    )

    examples_by_case_id = {
        example.inputs.get("case_id"): example
        for example in existing_examples
    }

    new_examples = []
    updated_count = 0

    for case in source["cases"]:
        case_id = case["case_id"]

        inputs = {
            "case_id": case_id,
            "party": case["party"],
        }

        outputs = {
            "expected_decision": case["expected_decision"],
            "expected_entry_ids": case["expected_entry_ids"],
        }

        existing = examples_by_case_id.get(case_id)

        if existing is None:
            new_examples.append({
                "inputs": inputs,
                "outputs": outputs,
            })
            continue

        if existing.inputs != inputs or existing.outputs != outputs:
            client.update_example(
                example_id=existing.id,
                inputs=inputs,
                outputs=outputs,
            )
            updated_count += 1
            logger.debug("Updated case: %s", case_id)

    if new_examples:
        client.create_examples(
            dataset_id=dataset.id,
            examples=new_examples,
        )

    logger.info("Dataset: %s", dataset.name)
    logger.info("New examples: %d", len(new_examples))
    logger.info("Updated examples: %d", updated_count)
    logger.info("Existing examples: %d", len(existing_examples))
    logger.info("Total cases in source: %d", len(source["cases"]))

if __name__ == "__main__":
    main()
