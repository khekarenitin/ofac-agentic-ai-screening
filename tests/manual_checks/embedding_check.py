from langchain_ollama import OllamaEmbeddings


def main():
    embeddings = OllamaEmbeddings(
        model="nomic-embed-text:latest"
    )

    vector = embeddings.embed_query("HIZBALLAH")

    print("Embedding dimensions:", len(vector))
    print("First 5 values:", vector[:5])


if __name__ == "__main__":
    main()